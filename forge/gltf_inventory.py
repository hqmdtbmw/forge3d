"""Inventory glTF 2.0 / GLB source resources before semantic reconstruction.

This is a bounded container/resource inventory, not a complete glTF validator
or renderer. It never fetches URLs, opens paths outside the selected root, or
certifies fidelity. Unknown extensions remain unverified.
"""
from __future__ import annotations

import argparse
import base64
import binascii
import hashlib
import json
import math
import os
import posixpath
import re
import struct
from collections import Counter
from pathlib import Path
from urllib.parse import unquote_to_bytes, urlsplit

from .assets import AssetPathError, AssetRoot

JSON_LIMIT = 64 * 1024 * 1024
DATA_URI_LIMIT = 32 * 1024 * 1024
JSON_CHUNK = 0x4E4F534A
BIN_CHUNK = 0x004E4942
_BAD_PERCENT = re.compile(r"%(?![0-9a-fA-F]{2})")


def _pairs(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate glTF JSON field")
    return obj


def _constant(value):
    raise ValueError(f"non-finite glTF JSON value {value}")


def _finite_float(value):
    x = float(value)
    if not math.isfinite(x):
        raise ValueError("non-finite glTF JSON number")
    return x


def _json(data):
    if len(data) > JSON_LIMIT:
        raise ValueError("glTF JSON exceeds inventory budget")
    try:
        obj = json.loads(data.decode("utf-8"), object_pairs_hook=_pairs,
                         parse_constant=_constant, parse_float=_finite_float)
    except (UnicodeError, RecursionError, json.JSONDecodeError) as exc:
        raise ValueError(f"invalid glTF JSON: {exc}") from exc
    if not isinstance(obj, dict) or not isinstance(obj.get("asset"), dict):
        raise ValueError("glTF requires an asset object")
    if obj["asset"].get("version") != "2.0":
        raise ValueError("only glTF 2.0 is supported")
    if obj["asset"].get("minVersion", "2.0") != "2.0":
        raise ValueError("unsupported glTF minimum version")
    return obj


def _hash_range(stream, offset=0, length=None):
    stream.seek(offset)
    h, count = hashlib.sha256(), 0
    while length is None or count < length:
        size = 1024 * 1024 if length is None else min(1024 * 1024, length - count)
        block = stream.read(size)
        if not block:
            break
        h.update(block)
        count += len(block)
    if length is not None and count != length:
        raise ValueError("truncated glTF resource")
    return h.hexdigest(), count


def _container(stream, file_size, suffix):
    stream.seek(0)
    magic = stream.read(4)
    stream.seek(0)
    if magic != b"glTF":
        if suffix.lower() == ".glb":
            raise ValueError("invalid GLB magic")
        if file_size > JSON_LIMIT:
            raise ValueError("glTF JSON exceeds inventory budget")
        return _json(stream.read(JSON_LIMIT + 1)), None, []
    header = stream.read(12)
    if len(header) != 12:
        raise ValueError("truncated GLB header")
    _, version, total = struct.unpack("<4sII", header)
    if version != 2 or total != file_size:
        raise ValueError("GLB version or declared length mismatch")
    offset, index, document, binary, unknown = 12, 0, None, None, []
    while offset < total:
        if index >= 64 or total - offset < 8:
            raise ValueError("invalid GLB chunk table")
        stream.seek(offset)
        size, kind = struct.unpack("<II", stream.read(8))
        start = offset + 8
        if size % 4 or start + size > total:
            raise ValueError("invalid GLB chunk length or alignment")
        if index == 0 and kind != JSON_CHUNK:
            raise ValueError("first GLB chunk must be JSON")
        if kind == JSON_CHUNK:
            if document is not None or index != 0 or size > JSON_LIMIT:
                raise ValueError("invalid or oversized GLB JSON chunk")
            document = _json(stream.read(size))
        elif kind == BIN_CHUNK:
            if binary is not None or index != 1:
                raise ValueError("GLB BIN must be the second chunk")
            binary = {"offset": start, "bytes": size}
        else:
            sha, count = _hash_range(stream, start, size)
            unknown.append({"type": f"0x{kind:08x}", "bytes": count, "sha256": sha})
        offset, index = start + size, index + 1
    if document is None or offset != total:
        raise ValueError("GLB has no valid JSON chunk")
    return document, binary, unknown


def _array(obj, key):
    value = obj.get(key, [])
    if not isinstance(value, list):
        raise ValueError(f"glTF {key} must be an array")
    return value


def _index(value, size, where):
    if type(value) is not int or not 0 <= value < size:
        raise ValueError(f"{where}: invalid index")
    return value


def _integer(value, where, minimum=0):
    if type(value) is not int or value < minimum:
        raise ValueError(f"{where}: invalid integer")
    return value


def _data_uri(uri, role):
    head, sep, payload = uri.partition(",")
    if not sep or _BAD_PERCENT.search(payload):
        raise ValueError("invalid data URI")
    media = head[5:].split(";")
    mime, params = media[0].lower(), media[1:]
    if role == "buffer" and mime not in ("application/octet-stream", "application/gltf-buffer"):
        raise ValueError("invalid glTF buffer data URI media type")
    if role == "image" and not mime.startswith("image/"):
        raise ValueError("invalid glTF image data URI media type")
    if len(payload) > DATA_URI_LIMIT * 4 // 3 + 16:
        raise ValueError("data URI exceeds inventory budget")
    try:
        raw = unquote_to_bytes(payload)
        if params and params[-1].lower() == "base64":
            raw = base64.b64decode(raw, validate=True)
        if len(raw) > DATA_URI_LIMIT:
            raise ValueError("data URI exceeds inventory budget")
    except (binascii.Error, UnicodeError) as exc:
        raise ValueError("invalid data URI encoding") from exc
    return {"storage": "data-uri", "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest(),
            "mime_type": mime, "status": "present"}


def _resource(root, uri, base, role, cache):
    if not isinstance(uri, str) or not uri:
        raise ValueError(f"invalid {role} URI")
    if uri[:5].lower() == "data:":
        return _data_uri(uri, role)
    parsed = urlsplit(uri)
    if (parsed.scheme or parsed.netloc or "?" in uri or "#" in uri
            or _BAD_PERCENT.search(uri)):
        raise AssetPathError("network, query, fragment and malformed resource URIs are not allowed")
    try:
        name = unquote_to_bytes(parsed.path).decode("utf-8")
    except UnicodeError as exc:
        raise AssetPathError("resource URI is not UTF-8") from exc
    relative = root.reference(name, base)
    if relative in cache:
        return dict(cache[relative])
    try:
        with root.open(relative) as f:
            before = os.fstat(f.fileno())
            sha, count = _hash_range(f)
            after = os.fstat(f.fileno())
            if (before.st_size, before.st_mtime_ns, before.st_ino) != (after.st_size, after.st_mtime_ns, after.st_ino):
                raise ValueError("resource changed while hashing")
    except FileNotFoundError:
        record = {"storage": "external", "path": relative, "status": "missing"}
    else:
        record = {"storage": "external", "path": relative, "bytes": count,
                  "sha256": sha, "status": "present"}
    cache[relative] = record
    return dict(record)


def _features(doc):
    features = Counter()
    for key in ("scenes", "nodes", "meshes", "materials", "textures", "images", "skins",
                "animations", "cameras", "buffers", "bufferViews", "accessors", "samplers"):
        n = len(_array(doc, key))
        if n:
            features["gltf." + re.sub(r"[A-Z]", lambda m: "_" + m.group().lower(), key)] = n
    for mesh in _array(doc, "meshes"):
        if not isinstance(mesh, dict):
            raise ValueError("invalid mesh")
        for primitive in _array(mesh, "primitives"):
            if not isinstance(primitive, dict):
                raise ValueError("invalid primitive")
            features["geometry.primitives"] += 1
            attrs = primitive.get("attributes", {})
            if not isinstance(attrs, dict):
                raise ValueError("invalid primitive attributes")
            for attr in attrs:
                if attr == "POSITION":
                    features["geometry.position"] += 1
                elif attr == "NORMAL":
                    features["geometry.normal"] += 1
                elif attr == "TANGENT":
                    features["geometry.tangent"] += 1
                elif re.fullmatch(r"TEXCOORD_\d+", attr):
                    features["geometry.uv"] += 1
                elif re.fullmatch(r"COLOR_\d+", attr):
                    features["geometry.vertex_color"] += 1
                elif re.fullmatch(r"(JOINTS|WEIGHTS)_\d+", attr):
                    features["rig.skin_attributes"] += 1
                else:
                    features["geometry.custom_attribute"] += 1
            targets = _array(primitive, "targets")
            if targets:
                features["animation.morph_targets"] += len(targets)
            if primitive.get("mode", 4) != 4:
                features["geometry.non_triangles"] += 1
            if "material" in primitive:
                features["material.assignment"] += 1
    for material in _array(doc, "materials"):
        if not isinstance(material, dict):
            raise ValueError("invalid material")
        pbr = material.get("pbrMetallicRoughness", {})
        if not isinstance(pbr, dict):
            raise ValueError("invalid PBR material")
        for key, feature in (("baseColorTexture", "material.base_color_texture"),
                             ("metallicRoughnessTexture", "material.metal_rough_texture"),
                             ("baseColorFactor", "material.base_color_factor"),
                             ("metallicFactor", "material.metallic_factor"),
                             ("roughnessFactor", "material.roughness_factor")):
            if key in pbr:
                features[feature] += 1
        for key, feature in (("normalTexture", "material.normal_texture"),
                             ("occlusionTexture", "material.occlusion_texture"),
                             ("emissiveTexture", "material.emissive_texture"),
                             ("emissiveFactor", "material.emissive_factor"),
                             ("alphaMode", "material.alpha_mode"), ("doubleSided", "material.double_sided")):
            if key in material:
                features[feature] += 1
    for skin in _array(doc, "skins"):
        if not isinstance(skin, dict):
            raise ValueError("invalid skin")
        features["rig.joints"] += len(_array(skin, "joints"))
        if "inverseBindMatrices" in skin:
            features["rig.inverse_bind_matrices"] += 1
    for animation in _array(doc, "animations"):
        if not isinstance(animation, dict):
            raise ValueError("invalid animation")
        features["animation.channels"] += len(_array(animation, "channels"))
        features["animation.samplers"] += len(_array(animation, "samplers"))
    return dict(sorted((k, v) for k, v in features.items() if v))


def _extension_names(doc):
    """Collect extension object keys without interpreting arbitrary extras."""
    names, stack, count = set(), [doc], 0
    while stack:
        count += 1
        if count > 2_000_000:
            raise ValueError("glTF object traversal exceeds inventory budget")
        value = stack.pop()
        if isinstance(value, dict):
            ext = value.get("extensions")
            if ext is not None:
                if not isinstance(ext, dict) or any(not isinstance(k, str) or not k for k in ext):
                    raise ValueError("invalid glTF extensions object")
                names.update(ext)
            stack.extend(v for k, v in value.items() if k != "extras")
        elif isinstance(value, list):
            stack.extend(value)
    return names


def inventory(path, asset_root=None):
    path = Path(path)
    root = AssetRoot(asset_root if asset_root is not None else path.parent)
    source_name = root.source_name(path)
    base = posixpath.dirname(source_name)
    with root.open(source_name) as f:
        before = os.fstat(f.fileno())
        source_sha, source_size = _hash_range(f)
        doc, binary, unknown = _container(f, source_size, path.suffix)
        f.seek(0)
        is_glb = f.read(4) == b"glTF"
        buffers = _array(doc, "buffers")
        if binary is not None and (not buffers or not isinstance(buffers[0], dict) or "uri" in buffers[0]):
            raise ValueError("GLB BIN must be the first buffer without a URI")
        views = _array(doc, "bufferViews")
        images = _array(doc, "images")
        resources, external, resource_cache = [], {}, {}
        declared = []
        for i, buffer in enumerate(buffers):
            if not isinstance(buffer, dict):
                raise ValueError("invalid buffer")
            size = _integer(buffer.get("byteLength"), "buffer.byteLength", 1)
            declared.append(size)
            if "uri" in buffer:
                record = _resource(root, buffer["uri"], base, "buffer", resource_cache)
            elif i == 0 and binary is not None:
                if not size <= binary["bytes"] <= size + 3:
                    raise ValueError("GLB BIN length differs from declared buffer length")
                sha, count = _hash_range(f, binary["offset"], size)
                f.seek(binary["offset"] + size)
                if any(f.read(binary["bytes"] - size)):
                    raise ValueError("nonzero GLB BIN padding")
                record = {"storage": "glb-bin", "bytes": count, "sha256": sha, "status": "present"}
            else:
                raise ValueError("buffer without URI requires the first GLB BIN buffer")
            if record["status"] == "present" and record["bytes"] < size:
                raise ValueError("buffer resource is shorter than its declared length")
            resources.append(dict(role="buffer", index=i, declared_bytes=size, **record))
        for view in views:
            if not isinstance(view, dict):
                raise ValueError("invalid bufferView")
            bi = _index(view.get("buffer"), len(buffers), "bufferView.buffer")
            offset = _integer(view.get("byteOffset", 0), "bufferView.byteOffset")
            size = _integer(view.get("byteLength"), "bufferView.byteLength", 1)
            if offset + size > declared[bi]:
                raise ValueError("bufferView exceeds declared buffer")
        for i, image in enumerate(images):
            if not isinstance(image, dict) or (("uri" in image) == ("bufferView" in image)):
                raise ValueError("image requires exactly one of uri or bufferView")
            if "uri" in image:
                record = _resource(root, image["uri"], base, "image", resource_cache)
            else:
                vi = _index(image["bufferView"], len(views), "image.bufferView")
                if not isinstance(image.get("mimeType"), str) or not image["mimeType"].startswith("image/"):
                    raise ValueError("bufferView image requires an image MIME type")
                view = views[vi]
                record = {"storage": "buffer-view", "buffer_view": vi, "buffer": view["buffer"],
                          "offset": view.get("byteOffset", 0), "bytes": view["byteLength"],
                          "mime_type": image["mimeType"], "status": "present"}
                if resources[view["buffer"]]["status"] != "present":
                    record["status"] = "missing"
            resources.append(dict(role="image", index=i, **record))
        for record in resources:
            if record["storage"] == "external" and record["status"] == "present":
                identity = (record["sha256"], record["bytes"])
                if record["path"] in external and external[record["path"]] != identity:
                    raise ValueError("external resource changed during inventory")
                external[record["path"]] = identity
        used, required = _array(doc, "extensionsUsed"), _array(doc, "extensionsRequired")
        if (any(not isinstance(x, str) or not x for x in used + required)
                or len(set(used)) != len(used) or len(set(required)) != len(required)
                or not set(required) <= set(used) or not _extension_names(doc) <= set(used)):
            raise ValueError("invalid glTF extension declarations")
        features = _features(doc)
        if used:
            features["gltf.extensions"] = len(set(used))
        after = os.fstat(f.fileno())
        if (before.st_size, before.st_mtime_ns, before.st_ino) != (after.st_size, after.st_mtime_ns, after.st_ino):
            raise ValueError("source changed during inventory")
    complete = all(r["status"] == "present" for r in resources)
    manifest = {"protocol": "forge.gltf-inventory/0",
                "source": {"sha256": source_sha, "bytes": source_size,
                           "container": "glb" if is_glb else "gltf"},
                "resources": resources, "features": features,
                "extensions_used": sorted(set(used)), "extensions_required": sorted(set(required)),
                "unknown_glb_chunks": unknown,
                "core_resources_complete": complete,
                "external_bytes": sum(size for _, size in external.values()),
                "unique_delivery_bytes": source_size + sum(size for _, size in external.values()),
                "extension_resources_verified": not used and not unknown,
                "full_asset_fidelity_verified": False,
                "validation": "container and core-resource references only; not full glTF validation"}
    encoded = json.dumps(manifest, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    manifest["inventory_sha256"] = hashlib.sha256(encoded).hexdigest()
    return manifest


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("asset", type=Path)
    p.add_argument("--asset-root", type=Path)
    p.add_argument("--out", type=Path)
    a = p.parse_args(argv)
    try:
        result = inventory(a.asset, a.asset_root)
        text = json.dumps(result, indent=2, allow_nan=False) + "\n"
        if a.out:
            # Do not overwrite the source or any inventoried external resource.
            root = AssetRoot(a.asset_root if a.asset_root is not None else a.asset.parent)
            inputs = [a.asset] + [root.root / r["path"] for r in result["resources"] if r["storage"] == "external"]
            if any(a.out.resolve() == p.resolve() or
                   (a.out.exists() and p.exists() and os.path.samefile(a.out, p)) for p in inputs):
                raise AssetPathError("inventory output would overwrite a source resource")
            a.out.write_text(text, encoding="utf-8")
        print(text, end="")
        return 0 if result["core_resources_complete"] else 1
    except (ValueError, OSError, UnicodeError, struct.error) as exc:
        p.exit(2, f"glTF inventory: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
