"""Persistent, non-destructive dissection of the canonical FORGE scene.

Wireframes are revision-bound projections, not a second scene. Operations edit
the canonical graph through kernel_transactions. The journal stores immutable
specs in a structurally shared, content-addressed radix tree. A locked HEAD
compare-and-swap publishes a revision only after its objects are durable.

This is not a renderer or a proof of physical realism. The existing compiler
still bounds checkout/commit size; the index is not a billion-node benchmark.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
import copy
import hashlib
import itertools
import json
import math
import os
from pathlib import Path
import re
import platform
import sys
import tempfile
import time

from .scenegraph import canonical, compile_graph, digest
from .scenegraph_edits import graph_document
from .kernel_transactions import commit, replay
from .dissection_assets import Blobs, archive_graph, verify_catalog, restore_files

HEX = re.compile(r"[0-9a-f]{64}\Z")
LEAF_SIZE = 32
MAX_OBJECT = 32 * 1024 * 1024
AXES = "xyz"
ENGINE_MODULES = (
    "__init__.py", "crr.py", "scenegraph.py", "scenegraph_edits.py",
    "semantic_domains.py", "multiscale.py", "kernel_transactions.py",
    "world_runtime.py", "physics/__init__.py", "physics/contact.py", "dissection.py",
    "dissection_assets.py", "dissection_grid.py", "height_tiles.py",
    "merkle_arrays.py", "dissection_arrays.py", "closure_delta.py", "mesh_solid.py",
    "dissection_mesh.py", "skin_kernel.py", "garment_pattern.py", "rig_fit.py", "mesh_pages.py", "pbr_kernel.py", "mesh_streams.py",
)
OPTIONAL_ENGINE_MODULES = ("world_kernel_bridge.py", "world_instances.py", "world_overlay.py",
                           "world_graph.py", "world_assets.py", "world.py", "world_detail.py",
                           "rgbd_assets.py", "rgbd_fusion.py", "image_seed.py")


def engine_archive(objects=None):
    """Pin the executable source and relevant runtime versions, never execute archives."""
    import numpy as np
    package = Path(__file__).resolve().parent
    modules = {}
    names = ENGINE_MODULES + tuple(n for n in OPTIONAL_ENGINE_MODULES if (package / n).is_file())
    for name in names:
        text = (package / name).read_text(encoding="utf-8")
        # read_text normalizes CRLF so a checkout's line endings do not alter identity.
        obj = {"t": "source-code/1", "path": name, "text": text}
        modules[name] = objects.put(obj) if objects else digest(obj)
    return {"t": "engine/1", "modules": modules, "runtime": {
        "python": list(sys.version_info[:3]), "implementation": platform.python_implementation(),
        "numpy": np.__version__, "platform": sys.platform, "machine": platform.machine(),
        "byteorder": sys.byteorder}}


def _hash(value):
    if not isinstance(value, str) or not HEX.fullmatch(value):
        raise ValueError("invalid content hash")
    return value


def _number(x):
    try:
        return type(x) in (int, float) and math.isfinite(x)
    except OverflowError:
        return False


def _route(key):
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def _sync_dir(path):
    if os.name != "nt":
        fd = os.open(path, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


class Objects:
    """Immutable, hash-verified JSON objects, sharded by hash prefix."""
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def path(self, h):
        h = _hash(h)
        p = self.root / h[:2] / (h[2:] + ".json")
        if not p.resolve().is_relative_to(self.root):
            raise ValueError("object path escapes store")
        return p

    def get(self, h):
        path = self.path(h)
        if not path.is_file() or path.stat().st_size > MAX_OBJECT:
            raise ValueError("missing or oversized dissection object: " + h)
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != h:
            raise ValueError("dissection object hash mismatch: " + h)
        value = json.loads(raw)
        if canonical(value) != raw:
            raise ValueError("noncanonical dissection object")
        return value

    def put(self, value):
        raw = canonical(value)
        if len(raw) > MAX_OBJECT:
            raise ValueError("dissection object exceeds size budget")
        h = hashlib.sha256(raw).hexdigest()
        dest = self.path(h)
        new_shard = not dest.parent.exists()
        dest.parent.mkdir(parents=True, exist_ok=True)
        if new_shard:
            _sync_dir(self.root)
        if dest.exists():
            self.get(h)
            return h
        fd, name = tempfile.mkstemp(prefix=".object-", dir=dest.parent)
        temp = Path(name)
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(raw)
                f.flush()
                os.fsync(f.fileno())
            try:
                os.link(temp, dest)
            except FileExistsError:
                self.get(h)
            _sync_dir(dest.parent)
        finally:
            temp.unlink(missing_ok=True)
        return h


class Radix:
    """Persistent ID -> spec-hash index. Canonical shape depends only on entries."""
    def __init__(self, objects):
        self.objects = objects

    def _read(self, h):
        n = self.objects.get(h)
        if not isinstance(n, dict) or n.get("t") not in ("leaf", "branch"):
            raise ValueError("invalid dissection index")
        return n

    def _leaf(self, entries):
        return self.objects.put({"t": "leaf", "entries": sorted(entries.items())})

    def _build(self, entries, depth):
        if len(entries) <= LEAF_SIZE:
            return self._leaf(entries)
        if depth >= 64:
            raise ValueError("semantic ID hash collision")
        groups = {}
        for key, value in entries.items():
            groups.setdefault(_route(key)[depth], {})[key] = value
        children = {k: self._build(v, depth + 1) for k, v in sorted(groups.items())}
        return self.objects.put({"t": "branch", "count": len(entries), "children": children})

    def build(self, entries):
        return self._build(dict(entries), 0)

    def build_stream(self, entries):
        """Build without retaining the complete input; intermediate objects need GC."""
        root = self._leaf({})
        for key, value in entries:
            if not isinstance(key, str) or not key or self.lookup(root, key) is not None:
                raise ValueError("invalid or duplicate streamed ID")
            root = self.change(root, key, _hash(value))
        return root

    def lookup(self, root, key):
        route = _route(key)
        for depth in range(65):
            n = self._read(root)
            if n["t"] == "leaf":
                return dict(n["entries"]).get(key)
            if depth == 64:
                raise ValueError("invalid radix depth")
            root = n["children"].get(route[depth])
            if root is None:
                return None
        raise ValueError("invalid radix")

    def items(self, root, depth=0):
        if depth > 64:
            raise ValueError("invalid radix depth")
        n = self._read(root)
        if n["t"] == "leaf":
            yield from n["entries"]
        else:
            for k in sorted(n["children"]):
                yield from self.items(n["children"][k], depth + 1)

    def change(self, root, key, value):
        """value=None deletes; untouched branches keep their content hashes."""
        route = _route(key)

        def update(h, depth):
            n = self._read(h)
            if n["t"] == "leaf":
                entries = dict(n["entries"])
                if value is None:
                    entries.pop(key, None)
                else:
                    entries[key] = _hash(value)
                return self._build(entries, depth)
            if depth >= 64:
                raise ValueError("invalid radix depth")
            children = dict(n["children"])
            nibble = route[depth]
            old = children.get(nibble)
            if old is None:
                if value is None:
                    return h
                child = self._leaf({key: _hash(value)})
            else:
                child = update(old, depth + 1)
            child_node = self._read(child)
            if child_node["t"] == "leaf" and not child_node["entries"]:
                children.pop(nibble, None)
            else:
                children[nibble] = child
            count = 0
            for ch in children.values():
                c = self._read(ch)
                count += len(c["entries"]) if c["t"] == "leaf" else c["count"]
            if count <= LEAF_SIZE:
                merged = {}
                for ch in children.values():
                    merged.update(self.items(ch, depth + 1))
                return self._leaf(merged)
            return self.objects.put({"t": "branch", "count": count, "children": children})

        return update(root, 0)


def _feature(key, kind, **data):
    return {"key": key, "kind": kind, **data}


def wire_features(spec):
    """Local analytic features and ordered construction links, not a CSG skin."""
    kind, p = spec["kind"], spec["params"]
    out = [_feature("input/" + str(i), "construction-link", target=ref)
           for i, ref in enumerate(spec["inputs"])]
    out += [_feature("param/" + k, "parameter", path=[k]) for k in sorted(p)]
    if kind == "box":
        c, size = p["center"], p["size"]
        lo = [c[i] - size[i] / 2 for i in range(3)]
        hi = [c[i] + size[i] / 2 for i in range(3)]
        if not all(math.isfinite(x) for x in lo + hi):
            raise ValueError("wireframe bounds overflow")
        def pos(signs):
            return [hi[i] if s == "+" else lo[i] for i, s in enumerate(signs)]
        for axis in range(3):
            for sign in "-+":
                others = [i for i in range(3) if i != axis]
                points = []
                for a, b in (("-", "-"), ("+", "-"), ("+", "+"), ("-", "+")):
                    signs = [""] * 3
                    signs[axis], signs[others[0]], signs[others[1]] = sign, a, b
                    points.append(pos(signs))
                out.append(_feature(f"face/{AXES[axis]}{sign}", "rectangle",
                                    points=points, edit="offset-box"))
        for a, b in itertools.combinations(range(3), 2):
            other = next(i for i in range(3) if i not in (a, b))
            for sa, sb in itertools.product("-+", repeat=2):
                ends = []
                for so in "-+":
                    signs = [""] * 3
                    signs[a], signs[b], signs[other] = sa, sb, so
                    ends.append(pos(signs))
                out.append(_feature(f"edge/{AXES[a]}{sa},{AXES[b]}{sb}", "segment",
                                    points=ends, edit="offset-box"))
        for signs in itertools.product("-+", repeat=3):
            key = ",".join(AXES[i] + s for i, s in enumerate(signs))
            out.append(_feature("corner/" + key, "point", point=pos(signs), edit="offset-box"))
    elif kind == "sphere":
        out.append(_feature("surface", "sphere", center=p["center"], radius=p["radius"],
                            boundary="smooth-no-intrinsic-edges"))
        for i in range(3):
            normal = [int(j == i) for j in range(3)]
            out.append(_feature("guide/" + AXES[i], "great-circle-guide", center=p["center"],
                                normal=normal, radius=p["radius"]))
    elif kind == "cylinder":
        out.append(_feature("surface", "cylinder", center=p["center"], axis=[0, 1, 0],
                            radius=p["radius"], height=p["height"]))
        for sign, scale in (("-", -1), ("+", 1)):
            c = list(p["center"])
            c[1] += scale * p["height"] / 2
            out.append(_feature("rim/y" + sign, "circle", center=c,
                                normal=[0, 1, 0], radius=p["radius"]))
    elif kind == "plane":
        out.append(_feature("surface", "unbounded-plane", point=p["point"], normal=p["normal"]))
    return sorted(out, key=lambda f: f["key"])


def _path_set(obj, path, value):
    if not isinstance(path, list) or not path:
        raise ValueError("parameter path must be nonempty")
    here = obj
    for k in path[:-1]:
        if isinstance(here, dict) and isinstance(k, str) and k in here:
            here = here[k]
        elif isinstance(here, list) and type(k) is int and 0 <= k < len(here):
            here = here[k]
        else:
            raise ValueError("invalid parameter path")
    k = path[-1]
    if isinstance(here, dict) and isinstance(k, str) and k in here:
        here[k] = copy.deepcopy(value)
    elif isinstance(here, list) and type(k) is int and 0 <= k < len(here):
        here[k] = copy.deepcopy(value)
    else:
        raise ValueError("invalid parameter path")


def _offset_box(spec, feature, delta):
    if spec["kind"] != "box" or not isinstance(feature, str) or "/" not in feature:
        raise ValueError("offset requires a box feature")
    kind, suffix = feature.split("/", 1)
    parts = suffix.split(",")
    count = {"face": 1, "edge": 2, "corner": 3}.get(kind)
    if count is None or len(parts) != count or any(
            not re.fullmatch(r"[xyz][+-]", p) for p in parts):
        raise ValueError("invalid box feature")
    axes = [AXES.index(p[0]) for p in parts]
    if axes != sorted(set(axes)):
        raise ValueError("box feature axes must be unique and ordered")
    if not isinstance(delta, list) or len(delta) != 3 or not all(_number(x) for x in delta):
        raise ValueError("offset needs a finite local delta")
    if any(delta[i] != 0 for i in range(3) if i not in axes) or not any(delta):
        raise ValueError("offset must move only the selected feature planes")
    p = spec["params"]
    lo = [p["center"][i] - p["size"][i] / 2 for i in range(3)]
    hi = [p["center"][i] + p["size"][i] / 2 for i in range(3)]
    for axis, part in zip(axes, parts):
        if part[1] == "-":
            lo[axis] += delta[axis]
        else:
            hi[axis] += delta[axis]
    size = [hi[i] - lo[i] for i in range(3)]
    center = [lo[i] + size[i] / 2 for i in range(3)]
    if not all(math.isfinite(x) for x in size + center) or min(size) <= 0:
        raise ValueError("offset collapses or overflows the box")
    p["center"], p["size"] = center, size


def plan_operations(graph, operations):
    """Turn dissection operations into one atomic canonical kernel patch batch."""
    if not isinstance(operations, list) or not operations:
        raise ValueError("nonempty operation list required")
    if len(operations) == 1 and isinstance(operations[0], dict) \
            and operations[0].get("op") == "import_kernel_receipt":
        op = operations[0]
        if set(op) != {"op", "receipt", "source_ref"} or not isinstance(op["source_ref"], str) \
                or not 1 <= len(op["source_ref"].strip()) <= 1024:
            raise ValueError("import requires a receipt and explicit source reference")
        receipt = op["receipt"]
        fields = {"protocol", "base_hash", "parent_receipt", "patches", "result_hash", "receipt_hash"}
        if not isinstance(receipt, dict) or set(receipt) != fields \
                or receipt["protocol"] != "forge.kernel-transaction/1":
            raise ValueError("invalid imported kernel receipt")
        body = {k: v for k, v in receipt.items() if k != "receipt_hash"}
        if digest(body) != receipt["receipt_hash"] or receipt["base_hash"] != graph.source_hash:
            raise ValueError("imported receipt hash or base mismatch")
        if not isinstance(receipt["patches"], list) or not receipt["patches"]:
            raise ValueError("empty imported kernel receipt")
        return copy.deepcopy(receipt["patches"])
    original = {k: n.spec() for k, n in graph.nodes.items()}
    working = copy.deepcopy(original)
    for index, op in enumerate(operations):
        if not isinstance(op, dict) or "op" not in op:
            raise ValueError("invalid dissection operation")
        kind = op["op"]
        if kind == "set_parameter":
            if set(op) != {"op", "node", "path", "value"} or op["node"] not in working:
                raise ValueError("invalid parameter operation")
            if working[op["node"]]["kind"] in ("mesh","surface","paged_mesh"):
                raise ValueError("mesh changes require a semantic mesh operation")
            _path_set(working[op["node"]]["params"], op["path"], op["value"])
        elif kind == "replace_input":
            if set(op) != {"op", "node", "index", "target"} or op["node"] not in working:
                raise ValueError("invalid input operation")
            refs = working[op["node"]]["inputs"]
            i = op["index"]
            if type(i) is not int or not 0 <= i < len(refs) or op["target"] not in working:
                raise ValueError("invalid input index or target")
            refs[i] = op["target"]
        elif kind == "add_node":
            if set(op) != {"op", "spec"} or not isinstance(op["spec"], dict):
                raise ValueError("invalid add operation")
            node = op["spec"].get("id")
            if not isinstance(node, str) or node in working or node in original:
                raise ValueError("node ID already exists or is being recycled")
            working[node] = copy.deepcopy(op["spec"])
        elif kind == "remove_node":
            if set(op) != {"op", "node"} or op["node"] not in working or op["node"] not in original:
                raise ValueError("invalid remove operation")
            del working[op["node"]]
        elif kind == "edit_grid_samples":
            if set(op) != {"op","node","window","changes","result"} or op["node"] not in working:
                raise ValueError("invalid grid operation")
            node = working[op["node"]]
            if node["kind"] != "layer" or node["params"]["type"] != "heightfield":
                raise ValueError("grid operation requires a heightfield")
            old = node["params"]["payload"]["height"]
            new = op["result"]
            if (not isinstance(new,dict) or set(new)!=set(old)
                    or new.get("storage")!=old.get("storage")
                    or new.get("dtype")!=old["dtype"] or new.get("shape")!=old["shape"]):
                raise ValueError("grid result type mismatch")
            node["params"]["payload"]["height"] = copy.deepcopy(new)
        elif kind == "tile_grid_storage":
            if set(op) != {"op","node","tile_shape","result"} or op["node"] not in working:
                raise ValueError("invalid height tile migration")
            node = working[op["node"]]
            if node["kind"] != "layer" or node["params"]["type"] != "heightfield":
                raise ValueError("height tile migration requires a heightfield")
            old, new = node["params"]["payload"]["height"], op["result"]
            if (set(old)!={"object","bytes","dtype","shape"} or not isinstance(new,dict)
                    or set(new)!={"storage","object","bytes","dtype","shape"}
                    or new["storage"]!="height-tiles/1"
                    or new["dtype"]!=old["dtype"] or new["shape"]!=old["shape"]):
                raise ValueError("height tile migration type mismatch")
            node["params"]["payload"]["height"] = copy.deepcopy(new)
        elif kind=="edit_mesh_vertices":
            from .dissection_mesh import move
            if set(op)!={"op","node","changes"} or op["node"] not in working:
                raise ValueError("invalid mesh edit operation")
            node=working[op["node"]]
            node["params"]["vertices"]=move(node,op["changes"])
        elif kind=="edit_paged_mesh_vertices":
            from .mesh_pages import descriptor
            if (set(op)!={"op","node","changes","result"} or op["node"] not in working or
                working[op["node"]]["kind"]!="paged_mesh"):
                raise ValueError("invalid paged mesh edit")
            old=working[op["node"]]["params"]["descriptor"]
            new=descriptor(op["result"])
            if any(old[k]!=new[k] for k in ("storage","vertices","triangles","closed")):
                raise ValueError("paged mesh layout changed")
            working[op["node"]]["params"]["descriptor"]=copy.deepcopy(new)
        elif kind in ("page_array_storage","edit_instance_scales"):
            fields=({"op","node","field","page_shape","result"} if kind=="page_array_storage"
                    else {"op","node","field","window","changes","result"})
            if set(op)!=fields or op["node"] not in working:
                raise ValueError("invalid paged array operation")
            node=working[op["node"]]
            field=op["field"]
            if node["kind"]!="layer" or field not in node["params"]["payload"]:
                raise ValueError("invalid paged array target")
            old,new=node["params"]["payload"][field],op["result"]
            storage="height-tiles/2" if field=="height" else "instance-pages/1"
            if (not isinstance(new,dict) or set(new)!={"storage","object","bytes","dtype","shape"}
                    or new["storage"]!=storage or new["dtype"]!=old["dtype"] or new["shape"]!=old["shape"]
                    or (kind=="edit_instance_scales" and old.get("storage")!=storage)
                    or (kind=="page_array_storage" and old.get("storage") in ("height-tiles/2","instance-pages/1"))):
                raise ValueError("paged array result type mismatch")
            node["params"]["payload"][field]=copy.deepcopy(new)
        elif kind == "offset_box":
            if set(op) != {"op", "node", "feature", "delta"} or op["node"] not in working:
                raise ValueError("invalid box operation")
            _offset_box(working[op["node"]], op["feature"], op["delta"])
        elif kind == "offset_box_instance":
            if set(op) != {"op", "node", "instance", "operand_path", "feature", "delta"}:
                raise ValueError("invalid instance-local operation")
            inst = working.get(op["instance"])
            path = op["operand_path"]
            if not inst or inst["kind"] != "instance" or not isinstance(path, list):
                raise ValueError("expected instance and CSG operand path")
            cursor = inst["inputs"][0]
            ancestors = []
            for side in path:
                if type(side) is not int or side not in (0, 1) or working[cursor]["kind"] not in (
                        "union", "intersection", "difference"):
                    raise ValueError("invalid CSG operand path")
                ancestors.append((cursor, side))
                cursor = working[cursor]["inputs"][side]
            if cursor != op["node"] or working[cursor]["kind"] != "box":
                raise ValueError("operand path does not reach selected box")
            seed = digest({"base": graph.source_hash, "index": index, "operation": op})[:24]
            def clone(key, suffix):
                new = "dissect." + seed + "." + str(suffix)
                if new in working or new in original:
                    raise ValueError("dissection clone ID collision")
                working[new] = copy.deepcopy(working[key])
                working[new]["id"] = new
                return new
            replacement = clone(cursor, 0)
            _offset_box(working[replacement], op["feature"], op["delta"])
            for n, (ancestor, side) in enumerate(reversed(ancestors), 1):
                parent = clone(ancestor, n)
                working[parent]["inputs"][side] = replacement
                replacement = parent
            inst["inputs"][0] = replacement
        else:
            raise ValueError("unsupported dissection operation")
    patches = []
    for key in sorted(set(working) - set(original)):
        patches.append({"op": "add", "node": key, "path": [], "value": working[key]})
    for key in sorted(set(working) & set(original)):
        before, after = original[key], working[key]
        if before["kind"] != after["kind"] or set(before["params"]) != set(after["params"]):
            raise ValueError("in-place kind or parameter schema change is not supported")
        for field in sorted(after["params"]):
            if before["params"][field] != after["params"][field]:
                patches.append({"op": "set", "node": key, "path": ["params", field],
                                "value": after["params"][field]})
        if before["inputs"] != after["inputs"]:
            patches.append({"op": "set", "node": key, "path": ["inputs"], "value": after["inputs"]})
    for key in sorted(set(original) - set(working)):
        patches.append({"op": "remove", "node": key, "path": []})
    if not patches:
        raise ValueError("dissection operation has no semantic effect")
    return patches


@contextmanager
def _exclusive_lock(path, timeout=15):
    """OS-released lock; a crashed writer cannot strand a lock directory."""
    path = Path(path)
    with path.open("a+b") as f:
        f.seek(0, os.SEEK_END)
        if f.tell() == 0:
            f.write(b"\0")
            f.flush()
        end = time.monotonic() + timeout
        if os.name == "nt":
            import msvcrt
            def acquire():
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            def release():
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            def acquire():
                fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            def release():
                fcntl.flock(f.fileno(), fcntl.LOCK_UN)
        while True:
            try:
                acquire()
                break
            except (BlockingIOError, OSError):
                if time.monotonic() >= end:
                    raise TimeoutError("dissection head lock timed out")
                time.sleep(.02)
        try:
            yield
        finally:
            release()


def _scoped_engine(fn):
    """Verify each pinned engine once per top-level operation, never globally."""
    @wraps(fn)
    def wrapped(self,*args,**kwargs):
        with self._engine_scope():
            return fn(self,*args,**kwargs)
    return wrapped


class DissectionJournal:
    """One canonical graph head plus immutable revisions and derived wire views."""
    def __init__(self, directory, *, branch="main"):
        if not isinstance(branch, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,63}", branch):
            raise ValueError("invalid dissection branch")
        self.root = Path(directory).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.branch = branch
        self.head_path = self.root / "HEAD" if branch == "main" else self.root / "heads" / branch
        self.head_path.parent.mkdir(parents=True, exist_ok=True)
        self.objects = Objects(self.root / "objects")
        self.blobs = Blobs(self.root / "blobs", _sync_dir)
        self.index = Radix(self.objects)
        self._engine_verified=ContextVar("forge_engine_verified",default=None)

    @contextmanager
    def _engine_scope(self):
        # Nested operations share the check. Each independent operation starts
        # fresh, including in a different thread/context. No cross-run trust.
        if self._engine_verified.get() is not None:
            yield
            return
        token=self._engine_verified.set(set())
        try:
            yield
        finally:
            self._engine_verified.reset(token)

    def head(self):
        path = self.head_path
        if not path.exists():
            return None
        return _hash(path.read_text(encoding="ascii").strip())

    def _head_write(self, revision):
        fd, name = tempfile.mkstemp(prefix=".head-", dir=self.head_path.parent)
        temp = Path(name)
        try:
            with os.fdopen(fd, "w", encoding="ascii") as f:
                f.write(_hash(revision) + "\n")
                f.flush()
                os.fsync(f.fileno())
            os.replace(temp, self.head_path)
            _sync_dir(self.head_path.parent)
        finally:
            temp.unlink(missing_ok=True)

    def revision(self, h):
        r = self.objects.get(_hash(h))
        fields = {"t", "tree", "source_hash", "outputs", "settings", "parent",
                  "receipt", "operations", "view", "engine", "assets"}
        if not isinstance(r, dict) or set(r) != fields or r["t"] != "revision/1":
            raise ValueError("invalid dissection revision")
        for k in ("tree", "source_hash", "engine", "assets"):
            _hash(r[k])
        for k in ("parent", "receipt", "view"):
            if r[k] is not None:
                _hash(r[k])
        if not isinstance(r["outputs"], list) or not isinstance(r["settings"], dict) \
                or not isinstance(r["operations"], list):
            raise ValueError("invalid dissection revision metadata")
        return r

    def fork(self, revision, branch):
        """Create a separate head at an existing immutable historical revision."""
        if branch == "main":
            raise ValueError("cannot replace the main head")
        self.checkout(revision)
        other = DissectionJournal(self.root, branch=branch)
        with _exclusive_lock(self.root / "LOCK"):
            if other.head() is not None:
                raise ValueError("dissection branch already exists")
            other._head_write(revision)
        return other

    def _spec_hash(self, spec):
        return self.objects.put({"t": "spec/1", "v": spec})

    def spec(self, revision, node):
        if not isinstance(node, str):
            raise ValueError("invalid node id")
        root = self.revision(revision)["tree"]
        h = self.index.lookup(root, node)
        if h is None:
            raise KeyError(node)
        obj = self.objects.get(h)
        if not isinstance(obj, dict) or set(obj) != {"t", "v"} or obj["t"] != "spec/1" \
                or not isinstance(obj["v"], dict) or obj["v"].get("id") != node:
            raise ValueError("invalid indexed node")
        return obj["v"]

    def specs(self, revision):
        seen = set()
        for key, h in self.index.items(self.revision(revision)["tree"]):
            if key in seen:
                raise ValueError("duplicate indexed node")
            seen.add(key)
            obj = self.objects.get(h)
            if not isinstance(obj, dict) or obj.get("t") != "spec/1" or obj["v"].get("id") != key:
                raise ValueError("invalid indexed node")
            yield key, obj["v"]

    def create(self, graph, *, asset_roots=(), require_external=True):
        # Revalidate the caller's graph before making it durable.
        checked = compile_graph(graph_document(graph))
        if checked.source_hash != graph.source_hash:
            raise ValueError("invalid initial graph")
        if type(require_external) is not bool:
            raise ValueError("require_external must be boolean")
        catalog = archive_graph(checked, asset_roots, self.blobs, require_external=require_external)
        assets = self.objects.put(catalog)
        entries = {k: self._spec_hash(n.spec()) for k, n in checked.nodes.items()}
        tree = self.index.build(entries)
        revision = self.objects.put({"t": "revision/1", "tree": tree,
            "source_hash": checked.source_hash, "outputs": list(checked.outputs),
            "settings": checked.settings(), "parent": None, "receipt": None,
            "operations": [], "view": None,
            "engine": self.objects.put(engine_archive(self.objects)), "assets": assets})
        with _exclusive_lock(self.root / "LOCK"):
            if self.head() is not None:
                raise ValueError("dissection journal already initialized")
            self._head_write(revision)
        return revision

    def _require_engine(self, r):
        checked=self._engine_verified.get()
        if checked is not None and r["engine"] in checked:return
        archived = self.objects.get(r["engine"])
        if not isinstance(archived, dict) or archived.get("t") != "engine/1":
            raise ValueError("invalid pinned engine archive")
        modules = archived.get("modules")
        if not isinstance(modules, dict) or not set(ENGINE_MODULES) <= set(modules)                 or set(modules) - set(ENGINE_MODULES + OPTIONAL_ENGINE_MODULES):
            raise ValueError("invalid pinned engine module inventory")
        for name in modules:
            obj = self.objects.get(modules[name])
            if obj.get("t") != "source-code/1" or obj.get("path") != name:
                raise ValueError("invalid pinned engine source")
        if archived != engine_archive():
            raise ValueError("historical revision requires its pinned engine/runtime; refusing reinterpretation")
        if checked is not None:checked.add(r["engine"])

    @_scoped_engine
    def checkout(self, revision):
        r = self.revision(revision)
        self._require_engine(r)
        doc = {"version": 1, "nodes": [s for _, s in self.specs(revision)],
               "outputs": r["outputs"]}
        if r["settings"]:
            doc["settings"] = r["settings"]
        graph = compile_graph(doc)
        if graph.source_hash != r["source_hash"]:
            raise ValueError("revision does not match canonical scene hash")
        return graph

    def _receipt(self, revision):
        h = self.revision(revision)["receipt"]
        if h is None:
            return None
        obj = self.objects.get(h)
        if not isinstance(obj, dict) or set(obj) != {"t", "v"} or obj["t"] != "receipt/1":
            raise ValueError("invalid kernel receipt object")
        return obj["v"]

    def _wire(self, revision, node):
        self._require_engine(self.revision(revision))
        spec = self.spec(revision, node)
        return {"t": "wire/1", "revision": revision, "node": node,
                "spec_hash": self._spec_hash(spec), "node_kind": spec["kind"],
                "space": "node-local", "features": wire_features(spec),
                "note": "CSG links are construction operands, not a clipped result boundary."}

    def pin_wire(self, revision, node):
        """Pin a reproducible derived view; never changes the canonical head."""
        return self.objects.put(self._wire(revision, node))

    def read_wire(self, h):
        view = self.objects.get(_hash(h))
        if not isinstance(view, dict) or view.get("t") != "wire/1":
            raise ValueError("not a dissection wire view")
        if view != self._wire(view["revision"], view["node"]):
            raise ValueError("wire view does not match its canonical revision")
        return view

    @staticmethod
    def _check_wire_operations(view, operations):
        if not isinstance(operations, list) or not operations:
            raise ValueError("nonempty wire operations required")
        keys = {f["key"]: f for f in view["features"]}
        for op in operations:
            if not isinstance(op, dict) or op.get("node") != view["node"]:
                raise ValueError("wire operation targets a different node")
            kind = op.get("op")
            if kind in ("offset_box", "offset_box_instance"):
                feature = keys.get(op.get("feature"))
                if not feature or feature.get("edit") != "offset-box":
                    raise ValueError("feature does not support a box offset")
            elif kind == "set_parameter":
                path = op.get("path")
                if not isinstance(path, list) or not path or not isinstance(path[0], str) \
                        or "param/" + path[0] not in keys:
                    raise ValueError("parameter is not in this wire view")
            elif kind == "replace_input":
                if "input/" + str(op.get("index")) not in keys:
                    raise ValueError("input is not in this wire view")
            else:
                raise ValueError("unsupported wire action")

    def apply_wire(self, expected_revision, view_hash, action, *, asset_roots=()):
        """Only edits that map to canonical operations may be made on a view."""
        view = self.read_wire(view_hash)
        if view["revision"] != expected_revision:
            raise ValueError("stale wire view; reopen it at the expected revision")
        if not isinstance(action, dict) or "op" not in action or "node" in action:
            raise ValueError("invalid wire action")
        op = dict(action, node=view["node"])
        return self.apply(expected_revision, [op], view_hash=view_hash, asset_roots=asset_roots)

    def _grid_wire(self, revision, node, window):
        from .dissection_grid import grid_wire
        graph = self.checkout(revision)
        return grid_wire(graph, revision, node, window, self.blobs)

    def pin_grid(self, revision, node, window):
        return self.objects.put(self._grid_wire(revision, node, window))

    def read_grid(self, h):
        view = self.objects.get(_hash(h))
        if not isinstance(view, dict) or view.get("t") != "grid-wire/1":
            raise ValueError("not a grid wire view")
        if view != self._grid_wire(view["revision"], view["node"], view["window"]):
            raise ValueError("grid wire differs from canonical revision")
        return view

    def apply_grid(self, expected_revision, view_hash, changes):
        from .dissection_grid import grid_edit
        if self.head() != expected_revision:
            raise ValueError("stale journal head")
        view = self.read_grid(view_hash)
        if view["revision"] != expected_revision:
            raise ValueError("stale grid wire view")
        graph = self.checkout(expected_revision)
        result = grid_edit(graph, view["node"], view["window"], changes, self.blobs, persist=True)
        op = {"op":"edit_grid_samples","node":view["node"],"window":view["window"],
              "changes":changes,"result":result}
        return self.apply(expected_revision, [op], view_hash=view_hash)

    def _check_grid_operation(self, revision, graph, operations, view_hash):
        from .dissection_grid import grid_edit
        view = self.read_grid(view_hash)
        if view["revision"] != revision or len(operations) != 1:
            raise ValueError("grid operation revision mismatch")
        op = operations[0]
        if (op.get("op") != "edit_grid_samples" or op.get("node") != view["node"]
                or op.get("window") != view["window"]):
            raise ValueError("grid operation does not match its wire")
        expected = grid_edit(graph, view["node"], view["window"], op.get("changes"), self.blobs)
        if expected != op.get("result"):
            raise ValueError("grid result differs from independently rebuilt samples")
        self.blobs.verify(expected["object"], expected["bytes"])

    def _mesh_wire(self, revision, node, vertex_ids):
        from .dissection_mesh import wire
        return wire(self.checkout(revision),revision,node,vertex_ids)

    def pin_mesh(self, revision, node, vertex_ids):
        return self.objects.put(self._mesh_wire(revision,node,vertex_ids))

    def read_mesh(self, h):
        view=self.objects.get(h)
        if (not isinstance(view,dict) or view.get("t")!="mesh-wire/1" or
            view!=self._mesh_wire(view["revision"],view["node"],[v["id"] for v in view["vertices"]])):
            raise ValueError("invalid mesh wire")
        return view

    def apply_mesh(self, expected_revision, view_hash, changes):
        if self.head()!=expected_revision:raise ValueError("stale journal head")
        view=self.read_mesh(view_hash)
        if view["revision"]!=expected_revision:raise ValueError("stale mesh wire")
        return self.apply(expected_revision,[{"op":"edit_mesh_vertices","node":view["node"],
                          "changes":changes}],view_hash=view_hash)

    def _check_mesh_operation(self, revision, graph, operations, view_hash):
        from .dissection_mesh import move
        view=self.read_mesh(view_hash)
        if view["revision"]!=revision or len(operations)!=1:
            raise ValueError("mesh operation revision mismatch")
        op=operations[0]
        if op.get("op")!="edit_mesh_vertices" or op.get("node")!=view["node"]:
            raise ValueError("mesh operation does not match wire")
        move(graph.nodes[view["node"]].spec(),op.get("changes"),{v["id"] for v in view["vertices"]})

    def _paged_mesh_wire(self,revision,node,indices):
        from .mesh_pages import wire
        spec=self.spec(revision,node)
        if spec["kind"]!="paged_mesh":raise ValueError("expected paged mesh")
        return wire(spec["params"]["descriptor"],node,revision,indices,self.blobs)

    @_scoped_engine
    def pin_paged_mesh(self,revision,node,indices):
        self._require_engine(self.revision(revision))
        return self.objects.put(self._paged_mesh_wire(revision,node,indices))

    def read_paged_mesh(self,h):
        view=self.objects.get(_hash(h))
        if (not isinstance(view,dict) or view.get("t")!="paged-mesh-wire/1" or
            view!=self._paged_mesh_wire(view["revision"],view["node"],
                                        [v["index"] for v in view["vertices"]])):
            raise ValueError("invalid paged mesh wire")
        return view

    @_scoped_engine
    def apply_paged_mesh(self,expected_revision,view_hash,changes):
        from .mesh_pages import edit
        if self.head()!=expected_revision:raise ValueError("stale journal head")
        if not (self.root/"closure-checkpoints"/expected_revision).is_file():
            catalog=self.objects.get(self.revision(expected_revision)["assets"])
            if catalog.get("t")!="asset-closure/2":
                raise ValueError("paged mesh edits require an audited closure checkpoint")
        view=self.read_paged_mesh(view_hash)
        if view["revision"]!=expected_revision:raise ValueError("stale paged mesh wire")
        result=edit(view["descriptor"],changes,self.blobs,persist=True)
        return self.apply(expected_revision,[{"op":"edit_paged_mesh_vertices","node":view["node"],
                          "changes":changes,"result":result}],view_hash=view_hash)

    def _check_paged_mesh_operation(self,revision,operations,view_hash):
        from .mesh_pages import edit
        view=self.read_paged_mesh(view_hash)
        if view["revision"]!=revision or len(operations)!=1:
            raise ValueError("paged mesh operation revision mismatch")
        op=operations[0]
        if op.get("op")!="edit_paged_mesh_vertices" or op.get("node")!=view["node"]:
            raise ValueError("paged mesh operation does not match wire")
        allowed={(v["index"],v["id"]) for v in view["vertices"]}
        changes=op.get("changes")
        if (not isinstance(changes,list) or any(not isinstance(c,dict) or
            type(c.get("index"))!=int or not isinstance(c.get("id"),str) or
            (c["index"],c["id"]) not in allowed for c in changes)):
            raise ValueError("paged mesh edit escapes pinned wire")
        expected=edit(view["descriptor"],changes,self.blobs,persist=False)
        if expected!=op.get("result"):raise ValueError("paged mesh result differs from replay")

    def page_array(self, expected_revision, node, field, page_shape):
        from .dissection_arrays import migrate
        if self.head()!=expected_revision:
            raise ValueError("stale journal head")
        graph=self.checkout(expected_revision)
        result=migrate(graph,node,field,page_shape,self.blobs,persist=True)
        return self.apply(expected_revision,[{"op":"page_array_storage","node":node,
                            "field":field,"page_shape":page_shape,"result":result}])

    def _check_page_migration(self, graph, operations):
        from .dissection_arrays import migrate
        if len(operations)!=1 or set(operations[0])!={"op","node","field","page_shape","result"}:
            raise ValueError("paged migration must be a single operation")
        op=operations[0]
        if migrate(graph,op["node"],op["field"],op["page_shape"],self.blobs)!=op["result"]:
            raise ValueError("paged migration differs from source")

    def _instance_wire(self, revision, node, field, window):
        from .dissection_arrays import instance_wire
        return instance_wire(self.checkout(revision),revision,node,field,window,self.blobs)

    def pin_instances(self, revision, node, field, window):
        return self.objects.put(self._instance_wire(revision,node,field,window))

    def read_instances(self, h):
        view=self.objects.get(h)
        if (not isinstance(view,dict) or view.get("t")!="instance-wire/1" or
                view!=self._instance_wire(view["revision"],view["node"],view["field"],view["window"])):
            raise ValueError("invalid or stale instance wire")
        return view

    def apply_instances(self, expected_revision, view_hash, changes):
        from .dissection_arrays import instance_edit
        if self.head()!=expected_revision:
            raise ValueError("stale journal head")
        view=self.read_instances(view_hash)
        if view["revision"]!=expected_revision:
            raise ValueError("stale instance wire")
        result=instance_edit(self.checkout(expected_revision),view["node"],view["field"],
                             view["window"],changes,self.blobs,persist=True)
        op={"op":"edit_instance_scales","node":view["node"],"field":view["field"],
            "window":view["window"],"changes":changes,"result":result}
        return self.apply(expected_revision,[op],view_hash=view_hash)

    def _check_instance_operation(self, revision, graph, operations, view_hash):
        from .dissection_arrays import instance_edit
        view=self.read_instances(view_hash)
        if view["revision"]!=revision or len(operations)!=1:
            raise ValueError("instance operation revision mismatch")
        op=operations[0]
        if (op.get("op")!="edit_instance_scales" or op.get("node")!=view["node"]
                or op.get("field")!=view["field"] or op.get("window")!=view["window"]):
            raise ValueError("instance operation does not match its wire")
        expected=instance_edit(graph,view["node"],view["field"],view["window"],op.get("changes"),self.blobs)
        if expected!=op.get("result"):
            raise ValueError("instance result differs from independently rebuilt pages")
        self.blobs.verify(expected["object"],expected["bytes"])

    def _check_tile_migration(self, graph, operations):
        from .height_tiles import migrate
        from .dissection_grid import grid_source
        if len(operations) != 1 or set(operations[0]) != {"op","node","tile_shape","result"}:
            raise ValueError("height tile migration must be a single operation")
        op = operations[0]
        desc, _, _, _ = grid_source(graph, op["node"], self.blobs)
        if "storage" in desc:
            raise ValueError("heightfield is already tiled")
        source = self.blobs.verify(desc["object"], desc["bytes"])
        expected = migrate(desc, source, op["tile_shape"], self.blobs)
        if expected != op["result"]:
            raise ValueError("height tile migration differs from source")
        # The subsequent asset catalog verifies every tile and the manifest.

    def tile_grid(self, expected_revision, node, tile_shape):
        """Explicit lossless migration; does not change any height samples."""
        from .height_tiles import migrate
        from .dissection_grid import grid_source
        if self.head() != expected_revision:
            raise ValueError("stale journal head")
        graph = self.checkout(expected_revision)
        desc, _, _, _ = grid_source(graph, node, self.blobs)
        if "storage" in desc:
            raise ValueError("heightfield is already tiled")
        source = self.blobs.verify(desc["object"], desc["bytes"])
        result = migrate(desc, source, tile_shape, self.blobs, persist=True)
        return self.apply(expected_revision, [{"op":"tile_grid_storage","node":node,
                           "tile_shape":tile_shape,"result":result}])

    @_scoped_engine
    def apply(self, expected_revision, operations, *, view_hash=None, asset_roots=()):
        """Commit canonical operations, persist their receipt, then CAS HEAD."""
        _hash(expected_revision)
        if not isinstance(operations, list) or not operations or any(
                not isinstance(op, dict) for op in operations):
            raise ValueError("nonempty operation objects required")
        if self.head() != expected_revision:
            raise ValueError("stale journal head")
        before = self.checkout(expected_revision)
        if any(op.get("op") == "page_array_storage" for op in operations):
            if view_hash is not None:
                raise ValueError("paged migration cannot use a wire view")
            self._check_page_migration(before,operations)
        if any(op.get("op") == "tile_grid_storage" for op in operations):
            if view_hash is not None:
                raise ValueError("height tile migration cannot use a wire view")
            self._check_tile_migration(before, operations)
        if view_hash is not None:
            raw_view = self.objects.get(view_hash)
            if raw_view.get("t") == "grid-wire/1":
                self._check_grid_operation(expected_revision, before, operations, view_hash)
            elif raw_view.get("t") == "instance-wire/1":
                self._check_instance_operation(expected_revision,before,operations,view_hash)
            elif raw_view.get("t") == "mesh-wire/1":
                self._check_mesh_operation(expected_revision,before,operations,view_hash)
            elif raw_view.get("t") == "paged-mesh-wire/1":
                self._check_paged_mesh_operation(expected_revision,operations,view_hash)
            else:
                view = self.read_wire(view_hash)
                if view["revision"] != expected_revision:
                    raise ValueError("wire view does not match operation revision")
                self._check_wire_operations(view, operations)
        elif any(op.get("op") in ("edit_grid_samples","edit_instance_scales","edit_mesh_vertices",
                                  "edit_paged_mesh_vertices") for op in operations):
            raise ValueError("array edits require a pinned wire view")
        previous = self._receipt(expected_revision)
        patches = plan_operations(before, operations)
        result = commit(before, patches, expected_source_hash=before.source_hash,
                        parent_receipt=previous["receipt_hash"] if previous else None)
        if len(operations) == 1 and operations[0].get("op") == "import_kernel_receipt" \
                and result.receipt != operations[0]["receipt"]:
            raise ValueError("imported receipt does not match the journal chain")
        prior = self.revision(expected_revision)
        from . import closure_delta
        catalog=closure_delta.advance(self,expected_revision,before,result.graph,operations)
        if catalog is None:
            prior_catalog=closure_delta.anchor(self,prior["assets"])
            catalog=archive_graph(result.graph,asset_roots,self.blobs,
                                  require_external=prior_catalog["policy"]=="require")
        assets=self.objects.put(catalog)
        root = prior["tree"]
        for key in sorted(set(before.nodes) | set(result.graph.nodes)):
            old = before.nodes.get(key)
            new = result.graph.nodes.get(key)
            if old is not None and new is not None and old.spec() == new.spec():
                continue
            value = self._spec_hash(new.spec()) if new is not None else None
            root = self.index.change(root, key, value)
        receipt = self.objects.put({"t": "receipt/1", "v": result.receipt})
        rev = self.objects.put({"t": "revision/1", "tree": root,
            "source_hash": result.graph.source_hash, "outputs": list(result.graph.outputs),
            "settings": result.graph.settings(), "parent": expected_revision,
            "receipt": receipt, "operations": copy.deepcopy(operations), "view": view_hash,
            "engine": prior["engine"], "assets": assets})
        # No old object is overwritten. A losing writer leaves only unreachable
        # immutable objects; it cannot publish a partial or stale head.
        with _exclusive_lock(self.root / "LOCK"):
            if self.head() != expected_revision:
                raise ValueError("stale journal head")
            self._head_write(rev)
        return rev

    def index_closure(self, revision):
        from .closure_delta import checkpoint
        return checkpoint(self,revision)

    def asset_catalog(self, revision):
        catalog=self.objects.get(self.revision(revision)["assets"])
        if isinstance(catalog,dict) and catalog.get("t")=="asset-closure/2":
            from .closure_delta import materialize
            return materialize(self,revision)
        if not isinstance(catalog,dict) or catalog.get("t")!="asset-closure/1":
            raise ValueError("invalid asset catalog")
        return catalog

    def asset_path(self, revision, sha):
        catalog = self.asset_catalog(revision)
        if sha not in catalog["objects"]:
            raise KeyError(sha)
        return self.blobs.verify(sha, catalog["objects"][sha])

    def restore_assets(self, revision, destination, *, require_complete=True):
        graph = self.checkout(revision)
        return restore_files(graph, self.asset_catalog(revision), self.blobs, destination,
                             require_complete=require_complete)

    def history(self, revision, *, limit=1000):
        if type(limit) is not int or not 1 <= limit <= 100000:
            raise ValueError("invalid history limit")
        seen = set()
        while revision is not None and len(seen) < limit:
            if revision in seen:
                raise ValueError("revision cycle")
            seen.add(revision)
            r = self.revision(revision)
            yield {"revision": revision, "source_hash": r["source_hash"], "parent": r["parent"],
                   "receipt": r["receipt"], "operations": r["operations"], "view": r["view"]}
            revision = r["parent"]

    def node_fingerprint(self, revision, node):
        """Transitive compiled identity, calculated by dependency traversal."""
        self._require_engine(self.revision(revision))
        memo, active = {}, set()
        stack = [(node, False)]
        while stack:
            key, expanded = stack.pop()
            if key in memo:
                continue
            spec = self.spec(revision, key)
            if expanded:
                memo[key] = digest({"spec": spec, "dependencies": [memo[x] for x in spec["inputs"]]})
                active.remove(key)
            else:
                if key in active:
                    raise ValueError("construction cycle")
                active.add(key)
                stack.append((key, True))
                for dep in reversed(spec["inputs"]):
                    if dep not in memo:
                        stack.append((dep, False))
        return memo[node]

    def node_history(self, revision, node, *, limit=1000):
        """Include indirect changes from construction/physics dependencies."""
        last = object()
        for event in self.history(revision, limit=limit):
            rev = event["revision"]
            try:
                fp = self.node_fingerprint(rev, node)
            except KeyError:
                fp = None
            if fp != last:
                yield {"revision": rev, "node": node, "fingerprint": fp,
                       "source_hash": event["source_hash"]}
                last = fp

    def inspect(self, revision, node, *, reverse=False):
        spec = self.spec(revision, node)
        out = {"revision": revision, "node": node, "spec": spec,
               "fingerprint": self.node_fingerprint(revision, node),
               "dependencies": [{"node": k, "fingerprint": self.node_fingerprint(revision, k)}
                                for k in spec["inputs"]]}
        if reverse:
            out["dependents"] = sorted(k for k, s in self.specs(revision) if node in s["inputs"])
        return out

    @_scoped_engine
    def verify_history(self, revision, *, limit=10000):
        events = list(self.history(revision, limit=limit))
        if not events or events[-1]["parent"] is not None:
            raise ValueError("history exceeds verification limit")
        events.reverse()
        first = events[0]
        if first["receipt"] is not None or first["operations"] or first["view"] is not None:
            raise ValueError("invalid genesis revision")
        graph, parent_receipt = self.checkout(first["revision"]), None
        verified = verify_catalog(graph, self.asset_catalog(first["revision"]), self.blobs)
        for event in events[1:]:
            rev = event["revision"]
            receipt = self._receipt(rev)
            if receipt is None:
                raise ValueError("missing kernel receipt")
            if any(op.get("op") == "page_array_storage" for op in event["operations"]):
                if event["view"] is not None:
                    raise ValueError("history paged migration has unexpected wire")
                self._check_page_migration(graph,event["operations"])
            if any(op.get("op") == "tile_grid_storage" for op in event["operations"]):
                if event["view"] is not None:
                    raise ValueError("history tile migration has unexpected wire")
                self._check_tile_migration(graph, event["operations"])
            if event["view"] is not None:
                raw_view = self.objects.get(event["view"])
                if raw_view.get("t") == "grid-wire/1":
                    self._check_grid_operation(event["parent"], graph, event["operations"], event["view"])
                elif raw_view.get("t") == "instance-wire/1":
                    self._check_instance_operation(event["parent"],graph,event["operations"],event["view"])
                elif raw_view.get("t") == "mesh-wire/1":
                    self._check_mesh_operation(event["parent"],graph,event["operations"],event["view"])
                elif raw_view.get("t") == "paged-mesh-wire/1":
                    self._check_paged_mesh_operation(event["parent"],event["operations"],event["view"])
                else:
                    view = self.read_wire(event["view"])
                    if view["revision"] != event["parent"]:
                        raise ValueError("history wire binding mismatch")
                    self._check_wire_operations(view, event["operations"])
            elif any(op.get("op") in ("edit_grid_samples","edit_instance_scales","edit_mesh_vertices",
                                       "edit_paged_mesh_vertices") for op in event["operations"]):
                raise ValueError("history array edit lacks a wire view")
            if plan_operations(graph, event["operations"]) != receipt["patches"]:
                raise ValueError("history operations differ from kernel patches")
            if len(event["operations"]) == 1 and event["operations"][0].get("op") == "import_kernel_receipt" \
                    and event["operations"][0]["receipt"] != receipt:
                raise ValueError("imported receipt differs from stored receipt")
            before=graph
            graph = replay(graph, [receipt], parent_receipt=parent_receipt,
                           expected_head=receipt["receipt_hash"])
            checked = self.checkout(rev)
            catalog=self.objects.get(self.revision(rev)["assets"])
            if catalog.get("t")=="asset-closure/2":
                from .closure_delta import verify_transition
                verified.update(verify_transition(self,event["parent"],before,checked,
                                                   event["operations"],catalog))
            else:
                verified = verify_catalog(checked, catalog, self.blobs, verified)
            if checked.source_hash != graph.source_hash:
                raise ValueError("history replay differs from stored revision")
            parent_receipt = receipt["receipt_hash"]
        from .closure_delta import anchor
        return {"verified": True, "revision": revision, "revisions": len(events),
                "source_hash": graph.source_hash, "receipt_head": parent_receipt,
                "archived_objects": len(verified),
                "missing_external": len(anchor(self,self.revision(revision)["assets"])["missing"])}

    def physics_at(self, revision, seconds=None):
        """Evaluate supported physics at a historical revision, without editing it."""
        from .world_runtime import evaluate_world
        graph = self.checkout(revision)
        if not graph.world_ids():
            raise ValueError("physics projection requires a canonical world")
        world = graph.outputs[0]
        if seconds is not None:
            if not _number(seconds) or seconds < 0:
                raise ValueError("invalid physical time")
            current = graph.nodes[world].spec()["params"]["time_seconds"]
            if seconds != current:
                graph = commit(graph, [{"op": "set", "node": world,
                    "path": ["params", "time_seconds"], "value": seconds}],
                    expected_source_hash=graph.source_hash).graph
        projection = evaluate_world(graph, strict=True)
        instances = {k: list(n.artifact.translation) for k, n in projection.projection.nodes.items()
                     if n.kind == "instance"}
        return {"revision": revision, "evaluated_source_hash": graph.source_hash,
                "time_seconds": projection.time_seconds, "instance_translations": instances,
                "poses": projection.poses, "note": "solver projection, not a physical capture"}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--store", type=Path, required=True)
    parser.add_argument("--branch", default="main")
    sub = parser.add_subparsers(dest="command", required=True)
    init = sub.add_parser("init")
    init.add_argument("scene", type=Path)
    init.add_argument("--asset-root", action="append", type=Path, default=[])
    init.add_argument("--allow-missing-external", action="store_true")
    for name in ("history", "verify"):
        cmd = sub.add_parser(name)
        cmd.add_argument("--revision")
    wire = sub.add_parser("wire")
    wire.add_argument("node")
    wire.add_argument("--revision")
    grid = sub.add_parser("grid-wire")
    grid.add_argument("node")
    grid.add_argument("--revision")
    grid.add_argument("--window", type=int, nargs=4, required=True)
    mw=sub.add_parser("mesh-wire")
    mw.add_argument("node")
    mw.add_argument("--revision")
    mw.add_argument("--vertices",type=Path,required=True)
    me=sub.add_parser("apply-mesh")
    me.add_argument("--expected",required=True)
    me.add_argument("--view",required=True)
    me.add_argument("--changes",type=Path,required=True)
    page = sub.add_parser("page-array")
    page.add_argument("node")
    page.add_argument("field")
    page.add_argument("--expected",required=True)
    page.add_argument("--page-shape",type=int,nargs=2,required=True)
    iw = sub.add_parser("instance-wire")
    iw.add_argument("node")
    iw.add_argument("field")
    iw.add_argument("--revision")
    iw.add_argument("--window",type=int,nargs=2,required=True)
    ie = sub.add_parser("apply-instances")
    ie.add_argument("--expected",required=True)
    ie.add_argument("--view",required=True)
    ie.add_argument("--changes",type=Path,required=True)
    seal = sub.add_parser("index-closure")
    seal.add_argument("--revision",required=True)
    step = sub.add_parser("verify-step")
    step.add_argument("--trusted-parent",required=True)
    step.add_argument("--revision",required=True)
    tile = sub.add_parser("tile-grid")
    tile.add_argument("node")
    tile.add_argument("--expected", required=True)
    tile.add_argument("--tile-shape", type=int, nargs=2, required=True)
    grid_edit = sub.add_parser("apply-grid")
    grid_edit.add_argument("--expected", required=True)
    grid_edit.add_argument("--view", required=True)
    grid_edit.add_argument("--changes", type=Path, required=True)
    inspect = sub.add_parser("inspect")
    inspect.add_argument("node")
    inspect.add_argument("--revision")
    inspect.add_argument("--reverse", action="store_true")
    apply = sub.add_parser("apply")
    apply.add_argument("--expected", required=True)
    apply.add_argument("--operations", type=Path, required=True)
    apply.add_argument("--asset-root", action="append", type=Path, default=[])
    aw = sub.add_parser("apply-wire")
    aw.add_argument("--expected", required=True)
    aw.add_argument("--view", required=True)
    aw.add_argument("--action", type=Path, required=True)
    aw.add_argument("--asset-root", action="append", type=Path, default=[])
    imported = sub.add_parser("import-receipt")
    imported.add_argument("--expected", required=True)
    imported.add_argument("--receipt", type=Path, required=True)
    imported.add_argument("--source", required=True)
    imported.add_argument("--asset-root", action="append", type=Path, default=[])
    restore = sub.add_parser("restore-assets")
    restore.add_argument("destination", type=Path)
    restore.add_argument("--revision")
    restore.add_argument("--allow-incomplete", action="store_true")
    fork = sub.add_parser("fork")
    fork.add_argument("name")
    fork.add_argument("--revision", required=True)
    physics = sub.add_parser("physics")
    physics.add_argument("--revision")
    physics.add_argument("--seconds", type=float)
    args = parser.parse_args(argv)
    try:
        journal = DissectionJournal(args.store, branch=args.branch)
        if args.command == "mesh-wire":
            ids=json.loads(args.vertices.read_text(encoding="utf-8"))
            h=journal.pin_mesh(args.revision or journal.head(),args.node,ids)
            result={"view_hash":h,"view":journal.read_mesh(h)}
        elif args.command == "apply-mesh":
            result={"revision":journal.apply_mesh(args.expected,args.view,
                    json.loads(args.changes.read_text(encoding="utf-8")))}
        elif args.command == "verify-step":
            from .closure_delta import verify_step
            result=verify_step(journal,args.trusted_parent,args.revision)
        elif args.command == "page-array":
            result={"revision":journal.page_array(args.expected,args.node,args.field,args.page_shape)}
        elif args.command == "instance-wire":
            h=journal.pin_instances(args.revision or journal.head(),args.node,args.field,args.window)
            result={"view_hash":h,"view":journal.read_instances(h)}
        elif args.command == "apply-instances":
            result={"revision":journal.apply_instances(args.expected,args.view,
                     json.loads(args.changes.read_text(encoding="utf-8")))}
        elif args.command == "index-closure":
            result=journal.index_closure(args.revision)
        elif args.command == "tile-grid":
            result = {"revision":journal.tile_grid(args.expected, args.node, args.tile_shape)}
        elif args.command == "apply-grid":
            result = {"revision": journal.apply_grid(args.expected, args.view,
                      json.loads(args.changes.read_text(encoding="utf-8")))}
        elif args.command == "import-receipt":
            receipt = json.loads(args.receipt.read_text(encoding="utf-8"))
            result = {"revision": journal.apply(args.expected, [{"op":"import_kernel_receipt",
                      "receipt":receipt, "source_ref":args.source}])}
        elif args.command == "fork":
            branch = journal.fork(args.revision, args.name)
            result = {"branch": branch.branch, "revision": branch.head()}
        elif args.command == "init":
            result = {"revision": journal.create(compile_graph(args.scene.read_text(encoding="utf-8")),
                      asset_roots=args.asset_root, require_external=not args.allow_missing_external)}
        elif args.command == "apply":
            result = {"revision": journal.apply(args.expected,
                      json.loads(args.operations.read_text(encoding="utf-8")), asset_roots=args.asset_root)}
        elif args.command == "apply-wire":
            result = {"revision": journal.apply_wire(args.expected, args.view,
                      json.loads(args.action.read_text(encoding="utf-8")), asset_roots=args.asset_root)}
        elif args.command == "restore-assets":
            rev = args.revision or journal.head()
            result = {"path": str(journal.restore_assets(rev, args.destination,
                      require_complete=not args.allow_incomplete))}
        else:
            rev = args.revision or journal.head()
            if rev is None:
                raise ValueError("journal has no head")
            if args.command == "history":
                result = list(journal.history(rev))
            elif args.command == "verify":
                result = journal.verify_history(rev)
            elif args.command == "wire":
                h = journal.pin_wire(rev, args.node)
                result = {"view_hash": h, "view": journal.read_wire(h)}
            elif args.command == "grid-wire":
                h = journal.pin_grid(rev, args.node, args.window)
                result = {"view_hash":h, "view":journal.read_grid(h)}
            elif args.command == "inspect":
                result = journal.inspect(rev, args.node, reverse=args.reverse)
            else:
                result = journal.physics_at(rev, args.seconds)
        print(json.dumps(result, indent=2, allow_nan=False))
        return 0
    except (ValueError, KeyError, OSError, TypeError) as exc:
        parser.exit(2, "dissection: " + str(exc) + "\n")


if __name__ == "__main__":
    raise SystemExit(main())
