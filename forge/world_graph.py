"""Versioned semantic world compiler and dependency-verified edit packages.

A package is editable scene data, not a rendered image. Objects are immutable
content-addressed NPY files. This module does not implement a renderer.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import tempfile

import numpy as np

from .world_assets import MANIFEST, file_hash

PROTOCOL = "forge.world-graph/1"
# IDs are stable across rebuilds and edits; hashes identify revisions.
SPECS = {
    "world/source": ("source-closure", (), ()),
    "world/materials": ("pbr-material-bindings", (), ("world/source",)),
    "world/light": ("physical-sky", (), ("world/source",)),
    "world/terrain": ("heightfield", ("height", "original_height"), ("world/source",)),
    "world/water": ("indexed-water-surface", ("water", "water_vertices", "water_faces"), ("world/terrain",)),
    "world/cover": ("land-cover", ("forest",), ("world/terrain", "world/water")),
    "world/trees": ("vegetation-instances", ("trees",), ("world/cover",)),
    "world/grass": ("vegetation-instances", ("grass",), ("world/cover",)),
    "world/ferns": ("vegetation-instances", ("ferns",), ("world/cover",)),
    "world/young": ("vegetation-instances", ("young",), ("world/cover",)),
    "world/broadleaf": ("vegetation-instances", ("broadleaf",), ("world/cover",)),
    "world/rocks": ("rock-instances", ("rocks",), ("world/terrain",)),
    "world/camera": ("camera", (), ("world/terrain",)),
    "world/root": ("scene", (), ("world/source", "world/materials", "world/light",
                                 "world/terrain", "world/water",
                                 "world/cover", "world/trees", "world/grass",
                                 "world/ferns", "world/young", "world/broadleaf",
                                 "world/rocks", "world/camera")),
}
# Instance rows: x, y, z in metres relative to scene origin; yaw radians;
# uniform scale; variant index; distance from original sampling camera.
INSTANCE_IDS = ("world/trees", "world/grass", "world/ferns", "world/young",
                "world/broadleaf", "world/rocks")
ATTRIBUTE_FIELDS = {
    "world/camera": {"position", "look_at", "lens_mm"},
    "world/light": {"sun_elevation_deg", "sun_rotation_deg", "sun_angular_diameter_deg",
                    "sun_strength", "sky_strength", "air_density", "dust_density", "ozone_density"},
    "world/materials": {"terrain.roughness", "water.roughness", "water.ior"},
}
LOSSES = [
    {"feature": "terrain", "status": "sampled-2.5d",
     "detail": "USGS raster cannot represent caves or overhangs."},
    {"feature": "vegetation", "status": "inferred",
     "detail": "Placement and species are inferred, not surveyed identities."},
    {"feature": "water", "status": "approximated",
     "detail": "NHD surface and estimated elevation; no validated fluid dynamics."},
    {"feature": "materials", "status": "approximate",
     "detail": "CC0 material assets are assigned; not recovered measured reflectance."},
]
NATIVE_REQUIREMENTS = ("heightfield", "indexed-water-surface", "land-cover",
                       "pbr-material-bindings", "physical-sky",
                       "vegetation-instances", "rock-instances", "camera", "scene")

def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=True, allow_nan=False).encode("utf-8")

def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()

def _write_json(path, value):
    Path(path).write_bytes(canonical(value) + b"\n")

def _safe_new_directory(dest, fn):
    dest = Path(dest).absolute()
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        raise FileExistsError(dest)
    temp = Path(tempfile.mkdtemp(prefix=".world-", dir=dest.parent))
    try:
        fn(temp)
        # The caller must use a unique destination; never replace an existing package.
        if dest.exists():
            raise FileExistsError(dest)
        temp.rename(dest)
    except BaseException:
        shutil.rmtree(temp, ignore_errors=True)
        raise
    return dest

def _put_array(root, name, array):
    a = np.asarray(array)
    if a.dtype.kind not in "fiu b".replace(" ", "") or a.dtype.hasobject:
        raise ValueError(f"unsupported array {name}")
    if a.dtype.kind == "f" and not np.isfinite(a).all():
        raise ValueError(f"non-finite array {name}")
    a = np.ascontiguousarray(a.astype(a.dtype.newbyteorder("<"), copy=False))
    objects = root / "objects"
    objects.mkdir(exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=objects, suffix=".tmp", delete=False) as f:
        tmp = Path(f.name)
        try:
            np.save(f, a, allow_pickle=False)
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise
    try:
        sha, size = file_hash(tmp)
        target = objects / (sha + ".npy")
        if target.exists():
            tmp.unlink()
        else:
            tmp.rename(target)
        return {"object": sha, "bytes": size, "dtype": a.dtype.str,
                "shape": list(a.shape)}
    finally:
        tmp.unlink(missing_ok=True)

def _node(node_id, kind, payload, dependencies, attributes):
    body = {"id": node_id, "kind": kind, "payload": payload,
            "dependencies": dependencies, "attributes": attributes}
    return dict(body, revision=digest(body))

def _rebuild_nodes(payloads, attrs):
    nodes = {}
    for ident, (kind, arrays, deps) in SPECS.items():
        nodes[ident] = _node(ident, kind, {a: payloads[a] for a in arrays},
                             {d: nodes[d]["revision"] for d in deps},
                             attrs.get(ident, {}))
    return nodes

def _graph(nodes):
    return {"protocol": PROTOCOL, "root": nodes["world/root"]["revision"],
            "nodes": nodes, "source_to_target_losses": LOSSES,
            "native_requirements": list(NATIVE_REQUIREMENTS)}

def pack_world(source, destination, source_manifest=MANIFEST, tree_edit=None, attribute_edit=None):
    """Compile world.npz + scene.json into a content-addressed editable graph."""
    source, source_manifest = Path(source), Path(source_manifest)
    meta = json.loads((source / "scene.json").read_text())
    if meta.get("protocol") != "forge.world-recipe/1":
        raise ValueError("unsupported source protocol")
    manifest_sha, _ = file_hash(source_manifest)
    if manifest_sha != meta["source_manifest_sha256"]:
        raise ValueError("source manifest identity mismatch")
    if file_hash(source / "world.npz")[0] != meta["world_npz_sha256"]:
        raise ValueError("source world identity mismatch")
    def write(root):
        shutil.copyfile(source_manifest, root / "assets.json")
        with np.load(source / "world.npz", allow_pickle=False) as data:
            required = {a for _, arrays, _ in SPECS.values() for a in arrays}
            if set(data.files) != required:
                raise ValueError(f"array inventory mismatch: {set(data.files) ^ required}")
            arrays = {name: data[name] for name in sorted(required)}
            _check_arrays(arrays)
            if tree_edit is not None:
                factor, center, radius = tree_edit
                if not all(math.isfinite(x) for x in (factor, radius, *center)) or factor <= 0 or radius <= 0:
                    raise ValueError("invalid clean-rebuild edit")
                # Deliberately derive the complete output from original source
                # arrays, rather than reusing the incremental graph's objects.
                trees = arrays["trees"].copy()
                for i, row in enumerate(trees):
                    if (float(row[0])-center[0])**2 + (float(row[1])-center[1])**2 <= radius**2:
                        trees[i, 4] = float(row[4]) * factor
                arrays["trees"] = trees
                _check_arrays(arrays)
            payloads = {name: _put_array(root, name, a) for name, a in arrays.items()}
        attrs = {
            "world/source": {"manifest_sha256": manifest_sha, "units": "metres",
                             "extent": meta["extent"], "height_origin_m": meta["height_origin_m"]},
            "world/terrain": {"width_m": meta["width_m"], "height_m": meta["height_m"]},
            "world/materials": {"bindings": {
                "terrain": {"model": "principled", "roughness": .83,
                            "ground": "forest_ground_04/textures/forest_ground_04_diff_1k.jpg",
                            "grass": "aerial_grass_rock/textures/aerial_grass_rock_diff_1k.jpg",
                            "rock": "rock_face_03/textures/rock_face_03_diff_1k.jpg"},
                "water": {"model": "dielectric", "ior": 1.333, "roughness": .065},
                "trees": {"model": "asset-materials", "asset": "fir_full/fir_tree_01_1k.blend"},
                "broadleaf": {"model": "asset-materials", "asset": "tree_small_full/tree_small_02_1k.blend"},
                "grass": {"model": "asset-materials", "asset": "grass_medium_01/grass_medium_01.gltf"},
                "ferns": {"model": "asset-materials", "asset": "fern_02/fern_02.gltf"},
                "rocks": {"model": "asset-materials", "asset": "rock_moss_set_01/rock_moss_set_01.gltf"},
            }},
            "world/light": {"model": "nishita", "altitude_m": 1200, "sun_elevation_deg": 30,
                            "sun_rotation_deg": 225, "sun_angular_diameter_deg": .65,
                            "sun_strength": 3.4, "sky_strength": .6,
                            "air_density": 1, "dust_density": 1.1, "ozone_density": 1},
            "world/camera": meta["camera"],
            "world/root": {"name": meta["name"], "seed": meta["seed"],
                           "coordinate_system": "local XY metres, Z up",
                           "instance_columns": ["x", "y", "z", "yaw_rad", "scale",
                                                "variant", "distance_m"]},
        }
        if "detail_recipe" in meta:
            attrs["world/source"]["detail_recipe"] = meta["detail_recipe"]
        if attribute_edit is not None:
            target, changes = attribute_edit
            if target not in ATTRIBUTE_FIELDS:
                raise ValueError("unsupported clean-rebuild attribute target")
            attrs[target] = _edited_attributes(target, attrs[target], changes)
        _write_json(root / "graph.json", _graph(_rebuild_nodes(payloads, attrs)))
    return _safe_new_directory(destination, write)

def _check_arrays(a):
    """Validate geometry and transform domains before exposing them to a backend."""
    h = a["height"]
    if h.ndim != 2 or min(h.shape) < 2 or h.dtype.kind != "f":
        raise ValueError("height must be a floating 2D grid")
    for k in ("original_height", "forest", "water"):
        if a[k].shape != h.shape:
            raise ValueError("grid shape mismatch: " + k)
    v, f = a["water_vertices"], a["water_faces"]
    if v.ndim != 2 or v.shape[1] != 3 or f.ndim != 2 or f.shape[1] != 3:
        raise ValueError("invalid water mesh")
    if f.dtype.kind not in "iu" or (f.size and (f.min() < 0 or f.max() >= len(v))):
        raise ValueError("invalid water triangle indices")
    for k in ("trees", "grass", "ferns", "young", "broadleaf", "rocks"):
        p = a[k]
        if p.ndim != 2 or p.shape[1] != 7 or p.dtype.kind != "f":
            raise ValueError("invalid instance layout: " + k)
        if p.size and (p[:, 4] <= 0).any():
            raise ValueError("non-positive instance scale: " + k)
    for k, p in a.items():
        if p.dtype.kind == "f" and not np.isfinite(p).all():
            raise ValueError("non-finite source array: " + k)

def load_graph(root, verify_objects=True):
    root = Path(root)
    g = json.loads((root / "graph.json").read_text())
    if g.get("protocol") != PROTOCOL or set(g.get("nodes", {})) != set(SPECS):
        raise ValueError("unsupported protocol or node inventory")
    nodes = g["nodes"]
    if file_hash(root / "assets.json")[0] != nodes["world/source"]["attributes"]["manifest_sha256"]:
        raise ValueError("source manifest changed")
    seen_objects = set()
    for ident, (kind, arrays, deps) in SPECS.items():
        n = nodes[ident]
        body = {k: v for k, v in n.items() if k != "revision"}
        if n.get("id") != ident or n.get("kind") != kind or digest(body) != n.get("revision"):
            raise ValueError("node integrity: " + ident)
        if set(n["payload"]) != set(arrays) or n["dependencies"] != {
                d: nodes[d]["revision"] for d in deps}:
            raise ValueError("invalid dependency or inventory: " + ident)
        for name, desc in n["payload"].items():
            sha = desc["object"]
            if len(sha) != 64 or any(c not in "0123456789abcdef" for c in sha):
                raise ValueError("invalid object identity")
            if verify_objects:
                path = root / "objects" / (sha + ".npy")
                if sha not in seen_objects and file_hash(path) != (sha, desc["bytes"]):
                    raise ValueError("object integrity: " + name)
                a = np.load(path, mmap_mode="r", allow_pickle=False)
                if list(a.shape) != desc["shape"] or a.dtype.str != desc["dtype"]:
                    raise ValueError("object type mismatch: " + name)
                seen_objects.add(sha)
    if g != _graph(nodes):
        raise ValueError("root or manifest integrity")
    return g

def _link_or_copy(src, dst):
    try:
        os.link(src, dst)
    except OSError:
        shutil.copyfile(src, dst)

def _edited_attributes(target, attributes, changes):
    """Typed operations only: no arbitrary code or undeclared property paths."""
    if target not in ATTRIBUTE_FIELDS or not isinstance(changes, dict) or not changes:
        raise ValueError("unsupported attribute edit")
    if set(changes) - ATTRIBUTE_FIELDS[target]:
        raise ValueError("unsupported attribute fields: " + repr(set(changes)-ATTRIBUTE_FIELDS[target]))
    result = copy.deepcopy(attributes)
    for key, value in changes.items():
        if key in ("position", "look_at"):
            if (not isinstance(value, (tuple, list)) or len(value) != 3
                    or not all(type(x) in (int, float) and math.isfinite(x) for x in value)):
                raise ValueError("camera vector must contain three finite numbers")
            value = list(map(float, value))
        else:
            if type(value) not in (int, float) or not math.isfinite(value):
                raise ValueError("attribute must be finite: " + key)
            value = float(value)
            if key.endswith("roughness") and not 0 <= value <= 1:
                raise ValueError("roughness outside [0,1]")
            if key == "water.ior" and not 1 <= value <= 3:
                raise ValueError("IOR outside [1,3]")
            if key == "lens_mm" and not 1 <= value <= 2000:
                raise ValueError("lens out of range")
            if key == "sun_elevation_deg" and not -90 <= value <= 90:
                raise ValueError("sun elevation out of range")
            if key in ("sun_strength", "sky_strength", "air_density", "dust_density",
                       "ozone_density", "sun_angular_diameter_deg") and value < 0:
                raise ValueError("negative lighting parameter")
        if target == "world/materials":
            part, prop = key.split(".")
            result["bindings"][part][prop] = value
        else:
            result[key] = value
    if target == "world/camera" and result["position"] == result["look_at"]:
        raise ValueError("camera position and target must differ")
    return result

def edit_attributes(source, destination, target, changes):
    """Edit a typed scene property without rebuilding geometry or other nodes."""
    source = Path(source)
    before = load_graph(source)
    old = before["nodes"]
    if target not in ATTRIBUTE_FIELDS:
        raise ValueError("unsupported target")
    attrs = {k: n["attributes"] for k, n in old.items()}
    attrs[target] = _edited_attributes(target, attrs[target], changes)
    if attrs[target] == old[target]["attributes"]:
        raise ValueError("edit has no effect")
    def write(root):
        (root / "objects").mkdir()
        shutil.copyfile(source / "assets.json", root / "assets.json")
        for p in (source / "objects").glob("*.npy"):
            _link_or_copy(p, root / "objects" / p.name)
        payloads = {k:v for n in old.values() for k,v in n["payload"].items()}
        _write_json(root / "graph.json", _graph(_rebuild_nodes(payloads, attrs)))
    dest = _safe_new_directory(destination, write)
    after = load_graph(dest)
    changed = {k for k in SPECS if old[k]["revision"] != after["nodes"][k]["revision"]}
    if changed != {target, "world/root"}:
        raise ValueError("unexpected attribute invalidation: " + repr(changed))
    return {"path": str(dest), "before": before["root"], "after": after["root"],
            "changed_ids": sorted(changed), "unchanged_ids": sorted(set(SPECS)-changed)}

def verify_attribute_edit(source, edited, target, changes, source_world=None):
    before, after = load_graph(source), load_graph(edited)
    if target not in ATTRIBUTE_FIELDS:
        raise ValueError("unsupported target")
    old, new = before["nodes"], after["nodes"]
    changed = {k for k in old if old[k]["revision"] != new[k]["revision"]}
    if changed != {target, "world/root"}:
        raise ValueError("unexpected attribute dependencies")
    if new[target]["attributes"] != _edited_attributes(target, old[target]["attributes"], changes):
        raise ValueError("attribute value mismatch")
    if any(old[k]["payload"] != new[k]["payload"] for k in old):
        raise ValueError("attribute edit changed geometry")
    if any(old[k]["attributes"] != new[k]["attributes"] for k in old if k != target):
        raise ValueError("attribute edit changed another component")
    if source_world is not None:
        with tempfile.TemporaryDirectory(prefix="forge-clean-") as td:
            clean = pack_world(source_world, Path(td) / "clean", attribute_edit=(target, changes))
            if load_graph(clean) != after:
                raise ValueError("attribute edit differs from full source rebuild")
    return {"passed": True, "changed_ids": sorted(changed),
            "full_source_rebuild_checked": source_world is not None, "clean_root": after["root"]}

def edit_tree_scale(source, destination, factor, center=(0.0, 0.0), radius=100.0):
    """Scale trees inside a radius, invalidate descendants, preserve other parts."""
    if not all(math.isfinite(x) for x in [factor, radius, *center]) or factor <= 0 or radius <= 0:
        raise ValueError("invalid edit parameters")
    source = Path(source)
    graph = load_graph(source)
    old = graph["nodes"]
    def write(root):
        (root / "objects").mkdir()
        shutil.copyfile(source / "assets.json", root / "assets.json")
        for p in (source / "objects").glob("*.npy"):
            _link_or_copy(p, root / "objects" / p.name)
        payloads = {k: v for n in old.values() for k, v in n["payload"].items()}
        attrs = {k: n["attributes"] for k, n in old.items()}
        desc = payloads["trees"]
        trees = np.load(source / "objects" / (desc["object"] + ".npy"), allow_pickle=False).copy()
        if trees.ndim != 2 or trees.shape[1] != 7:
            raise ValueError("invalid tree instance layout")
        xy = trees[:, :2].astype(np.float64) - np.asarray(center, dtype=np.float64)
        selected = np.sum(xy * xy, axis=1) <= radius ** 2
        if not selected.any():
            raise ValueError("edit selected no trees")
        trees[selected, 4] = (trees[selected, 4].astype(np.float64) * factor).astype(trees.dtype)
        payloads["trees"] = _put_array(root, "trees", trees)
        _write_json(root / "graph.json", _graph(_rebuild_nodes(payloads, attrs)))
    dest = _safe_new_directory(destination, write)
    new = load_graph(dest)
    changed = [k for k in SPECS if old[k]["revision"] != new["nodes"][k]["revision"]]
    if set(changed) != {"world/trees", "world/root"}:
        raise ValueError(f"unexpected invalidation: {changed}")
    return {"path": str(dest), "before": graph["root"], "after": new["root"],
            "changed_ids": changed, "unchanged_ids": [k for k in SPECS if k not in changed]}

def target_manifest(graph, capabilities):
    """Never silently discard features when a backend lacks a scene type."""
    required = set(graph["native_requirements"])
    missing = sorted(required - set(capabilities))
    return {"protocol": "forge.target-loss/1", "root": graph["root"],
            "supported": not missing, "unsupported_features": missing,
            "source_losses": graph["source_to_target_losses"],
            "conversion_policy": "reject-unsupported"}

def verify_tree_edit(source, edited, factor, center=(0., 0.), radius=100., source_world=None):
    """Check changed pixels are not a substitute for verifying the actual edit.

    The expected transform is independently derived from the original object;
    all other graph nodes must be byte-identical. This does not validate a render.
    """
    if not all(math.isfinite(x) for x in [factor, radius, *center]) or factor <= 0 or radius <= 0:
        raise ValueError("invalid edit parameters")
    a, b = load_graph(source), load_graph(edited)
    old, new = a["nodes"], b["nodes"]
    changes = {k for k in old if old[k]["revision"] != new[k]["revision"]}
    if changes != {"world/trees", "world/root"}:
        raise ValueError("unexpected dependency changes: " + repr(changes))
    def array(root, desc):
        return np.load(Path(root) / "objects" / (desc["object"] + ".npy"), allow_pickle=False)
    orig = array(source, old["world/trees"]["payload"]["trees"])
    actual = array(edited, new["world/trees"]["payload"]["trees"])
    distance2 = (orig[:, 0].astype(np.float64) - center[0]) ** 2 + (orig[:, 1].astype(np.float64) - center[1]) ** 2
    selected = distance2 <= radius ** 2
    if not selected.any():
        raise ValueError("empty edit")
    expected = orig.copy()
    expected[selected, 4] = (orig[selected, 4].astype(np.float64) * factor).astype(orig.dtype)
    if not np.array_equal(actual, expected):
        raise ValueError("edited instance data differs from clean reconstruction")
    # Recompute the entire dependency graph from the independently reconstructed
    # object identity, not from the edited graph's stored revisions.
    payloads = {k: v for n in old.values() for k, v in n["payload"].items()}
    payloads["trees"] = new["world/trees"]["payload"]["trees"]
    attrs = {k: n["attributes"] for k, n in old.items()}
    expected_nodes = _rebuild_nodes(payloads, attrs)
    if _graph(expected_nodes) != b:
        raise ValueError("incremental graph differs from clean rebuild")
    if source_world is not None:
        with tempfile.TemporaryDirectory(prefix="forge-clean-") as td:
            clean = pack_world(source_world, Path(td) / "clean",
                               tree_edit=(factor, center, radius))
            if load_graph(clean) != b:
                raise ValueError("incremental graph differs from source-to-graph rebuild")
    return {"passed": True, "selected_instances": int(selected.sum()),
            "changed_ids": sorted(changes), "clean_root": expected_nodes["world/root"]["revision"],
            "full_source_rebuild_checked": source_world is not None}

def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="op", required=True)
    pack = sub.add_parser("pack")
    pack.add_argument("--source", type=Path, required=True)
    pack.add_argument("--out", type=Path, required=True)
    edit = sub.add_parser("edit")
    edit.add_argument("--source", type=Path, required=True)
    edit.add_argument("--out", type=Path, required=True)
    edit.add_argument("--factor", type=float, required=True)
    edit.add_argument("--radius", type=float, default=100.)
    edit.add_argument("--center", type=float, nargs=2, default=(0., 0.))
    attr = sub.add_parser("edit-attribute")
    attr.add_argument("--source", type=Path, required=True)
    attr.add_argument("--out", type=Path, required=True)
    attr.add_argument("--target", choices=sorted(ATTRIBUTE_FIELDS), required=True)
    attr.add_argument("--set", dest="changes", type=json.loads, required=True)
    verify = sub.add_parser("verify")
    verify.add_argument("--source", type=Path, required=True)
    compare = sub.add_parser("verify-edit")
    compare.add_argument("--source", type=Path, required=True)
    compare.add_argument("--edited", type=Path, required=True)
    compare.add_argument("--factor", type=float, required=True)
    compare.add_argument("--radius", type=float, default=100.)
    compare.add_argument("--center", type=float, nargs=2, default=(0., 0.))
    compare.add_argument("--source-world", type=Path)
    a = p.parse_args()
    if a.op == "pack":
        path = pack_world(a.source, a.out)
        result = {"path": str(path), "root": load_graph(path)["root"]}
    elif a.op == "edit":
        result = edit_tree_scale(a.source, a.out, a.factor, a.center, a.radius)
    elif a.op == "edit-attribute":
        result = edit_attributes(a.source, a.out, a.target, a.changes)
    elif a.op == "verify-edit":
        result = verify_tree_edit(a.source, a.edited, a.factor, a.center, a.radius, a.source_world)
    else:
        result = {"root": load_graph(a.source)["root"], "valid": True}
    print(json.dumps(result, sort_keys=True))

if __name__ == "__main__":
    main()
