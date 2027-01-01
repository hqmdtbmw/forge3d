"""Explicit opt-in C ABI bridge for the native analytic CSG query kernel."""
from __future__ import annotations

import ctypes as C
from pathlib import Path

import numpy as np

from .scenegraph import CompiledGraph

KINDS = {"sphere": 1, "box": 2, "cylinder": 3, "union": 4, "intersection": 5, "difference": 6}


class NativeQueryError(ValueError):
    pass


class _Node(C.Structure):
    _fields_ = [("kind", C.c_int32), ("left", C.c_int32), ("right", C.c_int32),
                ("reserved", C.c_int32), ("p", C.c_double * 6)]


class NativeQuery:
    """Compile geometry to a stable ABI; load only a caller-selected trusted library."""
    def __init__(self, graph: CompiledGraph, library):
        self.graph = graph
        self.library = C.CDLL(str(Path(library).resolve(strict=True)))
        self.library.forge_query_abi.argtypes = []
        self.library.forge_query_abi.restype = C.c_int
        if self.library.forge_query_abi() != 1 or C.sizeof(_Node) != 64:
            raise NativeQueryError("incompatible native query ABI")
        ptr = C.POINTER(C.c_double)
        self.library.forge_query_batch.argtypes = [
            C.POINTER(_Node), C.c_size_t, C.c_size_t, ptr, ptr, C.c_size_t,
            C.c_double, C.c_int, ptr, ptr]
        self.library.forge_query_batch.restype = C.c_int
        self._compiled = {}

    def _encode(self, root):
        if root in self._compiled:
            return self._compiled[root]
        if root not in self.graph.nodes or self.graph.nodes[root].kind not in KINDS:
            raise NativeQueryError("expected a geometry root")
        needed, pending = set(), [root]
        while pending:
            key = pending.pop()
            if key not in needed:
                needed.add(key)
                pending.extend(self.graph.nodes[key].inputs)
        order = [key for key in self.graph.order if key in needed]
        index = {key: i for i, key in enumerate(order)}
        arr = (_Node * len(order))()
        for i, key in enumerate(order):
            spec = self.graph.nodes[key].spec()
            kind, p, refs = spec["kind"], spec["params"], spec["inputs"]
            n = arr[i]
            n.kind = KINDS[kind]
            n.left = index[refs[0]] if refs else -1
            n.right = index[refs[1]] if refs else -1
            if kind in ("sphere", "box", "cylinder"):
                values = list(p["center"])
                values += ([p["radius"]] if kind == "sphere" else p["size"] if kind == "box"
                           else [p["radius"], p["height"]])
                for j, value in enumerate(values):
                    n.p[j] = value
        self._compiled[root] = arr, index[root]
        return self._compiled[root]

    def query(self, root, origins, directions, *, minimum=1e-6, nearest=False):
        """Return (t, normals); misses have t=inf and zero normal.

        Nearest mode finds the boundary closest to the ray origin, including
        negative t, for normal recovery at a known surface point.
        """
        o = np.ascontiguousarray(origins, dtype=np.float64)
        d = np.ascontiguousarray(directions, dtype=np.float64)
        if (o.ndim != 2 or o.shape[1] != 3 or d.shape != o.shape or
                not np.isfinite(o).all() or not np.isfinite(d).all() or
                type(nearest) is not bool or not np.isfinite(minimum)):
            raise NativeQueryError("expected finite Nx3 rays and a finite minimum")
        nodes, index = self._encode(root)
        t = np.empty(len(o), dtype=np.float64)
        normals = np.empty_like(o)
        ptr = C.POINTER(C.c_double)
        status = self.library.forge_query_batch(
            nodes, len(nodes), index, o.ctypes.data_as(ptr), d.ctypes.data_as(ptr), len(o),
            float(minimum), int(nearest), t.ctypes.data_as(ptr), normals.ctypes.data_as(ptr))
        if status:
            reason = {-1: "invalid input or numeric range", -2: "CSG event budget exceeded",
                      -3: "native allocation failed"}.get(status, "unknown native failure")
            raise NativeQueryError(reason)
        return t, normals
