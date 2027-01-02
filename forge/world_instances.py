"""Copy-on-write instance edits on the canonical kernel, never a second scene.

A baseline package fixes each layer's row identities. A selector refers to
those identities even after scale edits. Only scales may vary in v1; a
reordered/replaced population must be explicitly re-imported as a new baseline.
New arrays are immutable CAS objects. The only editable head is the kernel
graph, and its normal transaction receipt binds the new payload descriptor.
"""
from __future__ import annotations

import math
import os
from pathlib import Path
import tempfile

import numpy as np

from .kernel_transactions import commit
from .world_kernel_bridge import _api, _load_legacy, _safe

LAYERS = {
    "world/trees": "trees", "world/grass": "grass", "world/ferns": "ferns",
    "world/young": "young", "world/broadleaf": "broadleaf", "world/rocks": "rocks",
}


def _identity(desc, layer, row):
    return f"{layer}/instance/{desc['object']}/{row}"


def _valid_number(value):
    try:
        return type(value) in (int, float) and math.isfinite(value)
    except OverflowError:
        return False


def _store_array(root, array):
    """Write a deterministic NPY object once; verify an existing CAS entry."""
    root = Path(root).resolve()
    objects = root / "objects"
    objects.mkdir(parents=True, exist_ok=True)
    if not objects.resolve().is_relative_to(root):
        raise ValueError("object store escapes root")
    with tempfile.NamedTemporaryFile(dir=objects, suffix=".tmp", delete=False) as f:
        temp = Path(f.name)
        try:
            np.save(f, np.ascontiguousarray(array), allow_pickle=False)
            f.flush()
            os.fsync(f.fileno())
        except BaseException:
            temp.unlink(missing_ok=True)
            raise
    try:
        api = _api()
        sha, size = api.file_hash(temp)
        dest = objects / (sha + ".npy")
        try:
            os.link(temp, dest)
        except FileExistsError:
            if dest.is_symlink() or not dest.is_file() or api.file_hash(dest) != (sha, size):
                raise ValueError("existing content-addressed object is corrupt")
        return {"object": sha, "bytes": size, "dtype": array.dtype.str, "shape": list(array.shape)}
    finally:
        temp.unlink(missing_ok=True)


def _array(root, desc):
    api = _api()
    path = _safe(Path(root), "objects/" + desc["object"] + ".npy")
    if api.file_hash(path) != (desc["object"], desc["bytes"]):
        raise ValueError("instance object hash mismatch")
    a = np.load(path, allow_pickle=False)
    if a.dtype.str != desc["dtype"] or list(a.shape) != desc["shape"]:
        raise ValueError("instance object type mismatch")
    if a.ndim != 2 or a.shape[1] != 7 or a.dtype.kind != "f" or not np.isfinite(a).all():
        raise ValueError("invalid instance array")
    if (a[:, 4] <= 0).any():
        raise ValueError("invalid instance scale")
    return a


def _population(graph, baseline_package, object_store, layer):
    if layer not in LAYERS:
        raise ValueError("unsupported instance layer")
    key = LAYERS[layer]
    base_nodes = _load_legacy(_api(), baseline_package)["nodes"]
    source_attrs = graph.nodes["world/source"].spec()["params"]["attributes"]
    root_attrs = graph.nodes["world/root"].spec()["params"].get("legacy_attributes")
    if source_attrs != base_nodes["world/source"]["attributes"] or root_attrs != base_nodes["world/root"]["attributes"]:
        raise ValueError("kernel and baseline belong to different source worlds")
    baseline = base_nodes[layer]["payload"][key]
    original = _array(baseline_package, baseline)
    spec = graph.nodes[layer].spec()
    if spec["kind"] != "layer" or set(spec["params"]["payload"]) != {key}:
        raise ValueError("unexpected canonical instance layer")
    current = spec["params"]["payload"][key]
    if "storage" in current:
        raise ValueError("use the sparse instance reader for this storage")
    rel = "objects/" + current["object"] + ".npy"
    source = Path(baseline_package)
    if (source / rel).exists() or (source / rel).is_symlink():
        current_array = _array(source, current)
    else:
        if object_store is None:
            raise ValueError("missing instance object store")
        current_array = _array(object_store, current)
    # Scaling is the only v1 operation. Refuse ambiguous identity if any
    # position, rotation, variant, distance, dtype or row order changed.
    cols = [0, 1, 2, 3, 5, 6]
    if (current_array.shape != original.shape or current_array.dtype != original.dtype
            or not np.array_equal(current_array[:, cols], original[:, cols])):
        raise ValueError("instance topology changed; baseline identities are ambiguous")
    return key, baseline, original, current, current_array


def select_region(graph, baseline_package, layer, center, radius, *, object_store=None):
    """Return stable, baseline-bound addresses inside a metric XY circle."""
    if (not isinstance(center, (tuple, list)) or len(center) != 2
            or not all(_valid_number(x) for x in (*center, radius)) or radius <= 0):
        raise ValueError("invalid region")
    if layer not in LAYERS:
        raise ValueError("unsupported instance layer")
    key = LAYERS[layer]
    desc = graph.nodes[layer].spec()["params"]["payload"][key]
    if desc.get("storage") == "instance-scale-overlay/1":
        from .world_overlay import overlay_population
        baseline, original, _ = overlay_population(graph, baseline_package, object_store, layer)
    else:
        _, baseline, original, _, _ = _population(graph, baseline_package, object_store, layer)
    # Use hypot to avoid overflow for large finite coordinates.
    xy = original[:, :2].astype(np.float64) - np.asarray(center, dtype=np.float64)
    selected = np.flatnonzero(np.hypot(xy[:, 0], xy[:, 1]) <= float(radius))
    return [_identity(baseline, layer, int(i)) for i in selected]


def scale_instances(graph, baseline_package, object_store, layer, addresses, factor, *,
                    expected_source_hash, parent_receipt=None, sparse=False):
    """Atomically commit a typed scale edit; unchanged source bytes are shared."""
    if type(sparse) is not bool:
        raise ValueError("sparse must be a boolean")
    if layer not in LAYERS:
        raise ValueError("unsupported instance layer")
    current_desc=graph.nodes[layer].spec()["params"]["payload"][LAYERS[layer]]
    if sparse or current_desc.get("storage")=="instance-scale-overlay/1":
        from .world_overlay import scale_instances_sparse
        return scale_instances_sparse(graph, baseline_package, object_store, layer, addresses, factor,
            expected_source_hash=expected_source_hash, parent_receipt=parent_receipt)
    if expected_source_hash != graph.source_hash:
        raise ValueError("stale graph patch: source hash changed")
    if not _valid_number(factor) or factor <= 0 or factor == 1:
        raise ValueError("scale factor must be positive, finite and not one")
    key, baseline, original, current, a = _population(graph, baseline_package, object_store, layer)
    prefix = f"{layer}/instance/{baseline['object']}/"
    if not isinstance(addresses, (tuple, list)) or not addresses:
        raise ValueError("nonempty instance addresses required")
    rows = []
    for address in addresses:
        if not isinstance(address, str) or not address.startswith(prefix):
            raise ValueError("instance address belongs to a different baseline or layer")
        tail = address[len(prefix):]
        if not tail.isascii() or not tail.isdecimal() or str(int(tail)) != tail:
            raise ValueError("invalid instance row address")
        row = int(tail)
        if row >= len(original):
            raise ValueError("instance row outside baseline")
        rows.append(row)
    if len(set(rows)) != len(rows):
        raise ValueError("duplicate instance address")
    rows.sort()
    changed = a.copy()
    with np.errstate(over="ignore", invalid="ignore", under="ignore"):
        changed[rows, 4] = (a[rows, 4].astype(np.float64) * float(factor)).astype(a.dtype)
    if not np.isfinite(changed).all() or (changed[:, 4] <= 0).any():
        raise ValueError("scaled instances exceed representable range")
    if np.array_equal(changed, a):
        raise ValueError("scale edit has no representable effect")
    new_desc = _store_array(object_store, changed)
    payload = graph.nodes[layer].spec()["params"]["payload"]
    payload[key] = new_desc
    result = commit(graph, [{"op": "set", "node": layer, "path": ["params", "payload"],
                             "value": payload}], expected_source_hash=expected_source_hash,
                    parent_receipt=parent_receipt)
    # The kernel receipt is the replayable authority. This additional
    # explanation binds the selection to the baseline; it is not a signature.
    return result, {"protocol": "forge.instance-edit/1", "layer": layer,
                    "baseline_object": baseline["object"], "before_object": current["object"],
                    "after_object": new_desc["object"], "addresses": [
                        _identity(baseline, layer, i) for i in rows],
                    "factor": factor, "kernel_receipt": result.receipt["receipt_hash"]}
