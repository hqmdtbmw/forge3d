"""Sparse, exact scale overlays for canonical world-instance layers.

The base NPY remains immutable. A content-addressed manifest stores only the
changed scale scalars as exact dtype bytes; it is referenced by the kernel's
normal layer descriptor and transaction. No second scene or mutable head.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import tempfile

import numpy as np

from .kernel_transactions import commit
from .world_kernel_bridge import _api, _load_legacy, _safe
from .world_instances import LAYERS, _identity, _valid_number

STORAGE = "instance-scale-overlay/1"
MAX_MANIFEST_BYTES = 64 * 1024 * 1024
MAX_CHANGES = 1_000_000


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                      allow_nan=False).encode("utf-8")


def _base(graph, package, layer):
    if layer not in LAYERS:
        raise ValueError("unsupported instance layer")
    api = _api()
    nodes = _load_legacy(api, package)["nodes"]
    source = graph.nodes["world/source"].spec()["params"]["attributes"]
    root = graph.nodes["world/root"].spec()["params"].get("legacy_attributes")
    if source != nodes["world/source"]["attributes"] or root != nodes["world/root"]["attributes"]:
        raise ValueError("kernel and baseline belong to different source worlds")
    key = LAYERS[layer]
    node = graph.nodes[layer].spec()
    if node["kind"] != "layer" or set(node["params"]["payload"]) != {key}:
        raise ValueError("unexpected canonical instance layer")
    desc = nodes[layer]["payload"][key]
    current = node["params"]["payload"][key]
    path = _safe(Path(package), "objects/" + desc["object"] + ".npy")
    if api.file_hash(path) != (desc["object"], desc["bytes"]):
        raise ValueError("baseline instance hash mismatch")
    a = np.load(path, mmap_mode="r", allow_pickle=False)
    if (a.dtype.str != desc["dtype"] or list(a.shape) != desc["shape"] or a.ndim != 2
            or a.shape[1] != 7 or a.dtype.kind != "f" or not np.isfinite(a).all()
            or (a[:, 4] <= 0).any()):
        raise ValueError("invalid baseline instance array")
    return desc, current, a


def _decode(hex_value, dtype):
    if (not isinstance(hex_value, str) or len(hex_value) != dtype.itemsize * 2
            or any(c not in "0123456789abcdef" for c in hex_value)):
        raise ValueError("invalid scale bytes")
    value = np.frombuffer(bytes.fromhex(hex_value), dtype=dtype, count=1)[0]
    if not np.isfinite(value) or value <= 0:
        raise ValueError("invalid scale value")
    return value


def _encode(value, dtype):
    return np.asarray([value], dtype=dtype).tobytes().hex()


def _read_manifest(desc, store, baseline, original):
    if (desc.get("storage") != STORAGE or desc["dtype"] != baseline["dtype"]
            or desc["shape"] != baseline["shape"] or not 0 < desc["bytes"] <= MAX_MANIFEST_BYTES):
        raise ValueError("invalid overlay descriptor")
    if store is None:
        raise ValueError("missing overlay object store")
    path = _safe(Path(store), "objects/" + desc["object"] + ".json")
    if path.stat().st_size != desc["bytes"] or _api().file_hash(path) != (desc["object"], desc["bytes"]):
        raise ValueError("overlay manifest hash mismatch")
    raw = path.read_bytes()
    obj = json.loads(raw)
    if (_canonical(obj) != raw or not isinstance(obj, dict)
            or set(obj) != {"protocol", "base", "changes"} or obj["protocol"] != STORAGE
            or obj["base"] != baseline or not isinstance(obj["changes"], list)
            or len(obj["changes"]) > MAX_CHANGES):
        raise ValueError("invalid overlay manifest or baseline")
    changes = {}
    last = -1
    for entry in obj["changes"]:
        if (not isinstance(entry, list) or len(entry) != 2 or type(entry[0]) is not int
                or not last < entry[0] < len(original)):
            raise ValueError("overlay indices must be unique, sorted and in range")
        row, encoded = entry
        _decode(encoded, original.dtype)
        if encoded == _encode(original[row, 4], original.dtype):
            raise ValueError("overlay contains a redundant scale")
        changes[row] = encoded
        last = row
    return changes


def _put_manifest(store, base, changes):
    if len(changes) > MAX_CHANGES:
        raise ValueError("overlay exceeds change budget")
    data = _canonical({"protocol": STORAGE, "base": base,
                       "changes": [[i, changes[i]] for i in sorted(changes)]})
    if len(data) > MAX_MANIFEST_BYTES:
        raise ValueError("overlay exceeds byte budget")
    root = Path(store).resolve()
    objects = root / "objects"
    objects.mkdir(parents=True, exist_ok=True)
    if not objects.resolve().is_relative_to(root):
        raise ValueError("object store escapes root")
    sha = hashlib.sha256(data).hexdigest()
    dest = objects / (sha + ".json")
    with tempfile.NamedTemporaryFile(dir=objects, suffix=".tmp", delete=False) as f:
        temp = Path(f.name)
        try:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        except BaseException:
            temp.unlink(missing_ok=True)
            raise
    try:
        try:
            os.link(temp, dest)
        except FileExistsError:
            if dest.is_symlink() or not dest.is_file() or dest.read_bytes() != data:
                raise ValueError("existing overlay manifest is corrupt")
    finally:
        temp.unlink(missing_ok=True)
    return {"storage": STORAGE, "object": sha, "bytes": len(data),
            "dtype": base["dtype"], "shape": base["shape"]}


def overlay_population(graph, package, store, layer):
    """Return the immutable base and exact sparse scale values, not a full copy."""
    base, current, original = _base(graph, package, layer)
    if current == base:
        changes = {}
    elif current.get("storage") == STORAGE:
        changes = _read_manifest(current, store, base, original)
    else:
        raise ValueError("flat edited layer needs explicit migration to sparse storage")
    return base, original, changes


def read_instance_rows(graph, baseline_package, object_store, layer, rows):
    """Read selected rows for a backend without flattening the full overlay."""
    _, original, changes = overlay_population(graph, baseline_package, object_store, layer)
    if not isinstance(rows, (tuple, list)) or any(
            type(i) is not int or not 0 <= i < len(original) for i in rows):
        raise ValueError("instance row outside baseline")
    result = np.array(original[rows], copy=True)
    for out_index, row in enumerate(rows):
        if row in changes:
            result[out_index, 4] = _decode(changes[row], original.dtype)
    return result


def materialize_overlay(desc, package, store, base):
    """Explicit full copy for legacy export; verify every overlay byte."""
    path = _safe(Path(package), "objects/" + base["object"] + ".npy")
    if _api().file_hash(path) != (base["object"], base["bytes"]):
        raise ValueError("baseline instance hash mismatch")
    original = np.load(path, mmap_mode="r", allow_pickle=False)
    if (original.dtype.str != base["dtype"] or list(original.shape) != base["shape"]
            or original.ndim != 2 or original.shape[1] != 7 or original.dtype.kind != "f"
            or not np.isfinite(original).all() or (original[:, 4] <= 0).any()):
        raise ValueError("invalid baseline instance array")
    changes = _read_manifest(desc, store, base, original)
    out = original.copy()
    for row, encoded in changes.items():
        out[row, 4] = _decode(encoded, original.dtype)
    return out


def scale_instances_sparse(graph, baseline_package, object_store, layer, addresses, factor, *,
                           expected_source_hash, parent_receipt=None):
    """Commit sparse scale edits without copying the whole instance array."""
    if expected_source_hash != graph.source_hash:
        raise ValueError("stale graph patch: source hash changed")
    if not _valid_number(factor) or factor <= 0 or factor == 1:
        raise ValueError("scale factor must be positive, finite and not one")
    source = Path(baseline_package).resolve(strict=True)
    store = Path(object_store).resolve()
    if store.is_relative_to(source):
        raise ValueError("object store must be outside the immutable source package")
    base, original, changes = overlay_population(graph, source, store, layer)
    if not isinstance(addresses, (tuple, list)) or not addresses:
        raise ValueError("nonempty instance addresses required")
    prefix = f"{layer}/instance/{base['object']}/"
    rows = []
    for address in addresses:
        if not isinstance(address, str) or not address.startswith(prefix):
            raise ValueError("instance address belongs to a different baseline or layer")
        tail = address[len(prefix):]
        if not tail.isascii() or not tail.isdecimal() or str(int(tail)) != tail:
            raise ValueError("invalid instance row address")
        i = int(tail)
        if i >= len(original):
            raise ValueError("instance row outside baseline")
        rows.append(i)
    if len(set(rows)) != len(rows):
        raise ValueError("duplicate instance address")
    rows.sort()
    updated = dict(changes)
    effective = False
    for i in rows:
        old = _decode(changes[i], original.dtype) if i in changes else original[i, 4]
        with np.errstate(over="ignore", invalid="ignore", under="ignore"):
            value = np.asarray(float(old) * float(factor), dtype=original.dtype)[()]
        if not np.isfinite(value) or value <= 0:
            raise ValueError("scaled instances exceed representable range")
        encoded = _encode(value, original.dtype)
        effective |= encoded != _encode(old, original.dtype)
        if encoded == _encode(original[i, 4], original.dtype):
            updated.pop(i, None)
        else:
            updated[i] = encoded
    if not effective:
        raise ValueError("scale edit has no representable effect")
    current = graph.nodes[layer].spec()["params"]["payload"][LAYERS[layer]]
    if updated:
        desc = _put_manifest(store, base, updated)
    else:
        desc = base
    payload = graph.nodes[layer].spec()["params"]["payload"]
    payload[LAYERS[layer]] = desc
    result = commit(graph, [{"op": "set", "node": layer, "path": ["params", "payload"],
                             "value": payload}], expected_source_hash=expected_source_hash,
                    parent_receipt=parent_receipt)
    return result, {"protocol": STORAGE, "layer": layer, "baseline_object": base["object"],
                    "before_object": current["object"], "after_object": desc["object"],
                    "storage_bytes": desc["bytes"], "changed_scales": len(updated),
                    "addresses": [_identity(base, layer, i) for i in rows], "factor": factor,
                    "kernel_receipt": result.receipt["receipt_hash"]}
