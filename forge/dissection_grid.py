"""Bounded, exact heightfield wire windows and persistent canonical sample edits.

The full NPY is streamed into a new immutable object on edit. This is a v1
storage path, not a claim of tile-local write cost or rendered fidelity.
"""
from __future__ import annotations

import math
from pathlib import Path
import tempfile

import numpy as np

from .dissection_assets import file_digest

MAX_WINDOW = 4096


def _finite(x):
    try:
        return type(x) in (int, float) and math.isfinite(x)
    except OverflowError:
        return False


def grid_source(graph, node, blobs):
    spec = graph.nodes[node].spec()
    if spec["kind"] != "layer" or spec["params"]["type"] != "heightfield":
        raise ValueError("expected a canonical heightfield layer")
    p = spec["params"]
    desc = p["payload"].get("height")
    from .height_tiles import STORAGE, TileArray
    if not isinstance(desc, dict) or (set(desc) != {"object","bytes","dtype","shape"}
            and not (set(desc)=={"storage","object","bytes","dtype","shape"} and desc["storage"] in (STORAGE,"height-tiles/2"))):
        raise ValueError("unsupported heightfield storage")
    shape = desc["shape"]
    if (not isinstance(shape, list) or len(shape) != 2 or min(shape) < 2
            or desc["dtype"] not in ("<f4",">f4","<f8",">f8")):
        raise ValueError("invalid heightfield descriptor")
    attrs = p["attributes"]
    width, height = attrs.get("width_m"), attrs.get("height_m")
    if not all(_finite(x) and x > 0 for x in (width,height)):
        raise ValueError("heightfield needs metric dimensions")
    if desc.get("storage") == STORAGE:
        array = TileArray(desc, blobs)
    elif desc.get("storage") == "height-tiles/2":
        from .merkle_arrays import ArrayPages
        array = ArrayPages(desc,blobs)
    else:
        path = blobs.verify(desc["object"], desc["bytes"])
        array = np.load(path, mmap_mode="r", allow_pickle=False)
    if (list(array.shape) != shape or array.dtype.str != desc["dtype"]
            or (isinstance(array, np.ndarray) and not array.flags.c_contiguous)):
        raise ValueError("heightfield object does not match descriptor")
    return desc, array, width, height


def _window(window, shape):
    if (not isinstance(window, list) or len(window) != 4 or any(type(x) is not int for x in window)):
        raise ValueError("window must be [row, col, rows, cols]")
    r,c,n,m = window
    if min(r,c)<0 or min(n,m)<2 or n*m>MAX_WINDOW or r+n>shape[0] or c+m>shape[1]:
        raise ValueError("heightfield window outside bounds or budget")
    return r,c,n,m


def grid_wire(graph, revision, node, window, blobs):
    desc, a, width, height = grid_source(graph, node, blobs)
    r,c,n,m = _window(window, a.shape)
    vertices, edges = [], []
    for y in range(r,r+n):
        for x in range(c,c+m):
            z = float(a[y,x])
            if not math.isfinite(z):
                raise ValueError("non-finite height sample")
            key = f"sample/{y}/{x}"
            vertices.append({"key":key, "point":[(x/(a.shape[1]-1)-.5)*width,
                (.5-y/(a.shape[0]-1))*height, z]})
            if x+1<c+m:
                edges.append({"key":f"edge/{y}/{x}/col","ends":[key,f"sample/{y}/{x+1}"]})
            if y+1<r+n:
                edges.append({"key":f"edge/{y}/{x}/row","ends":[key,f"sample/{y+1}/{x}"]})
    return {"t":"grid-wire/1","revision":revision,"node":node,"field":"height",
            "window":window,"descriptor":desc,"space":"local-xy-metres-z-up",
            "vertices":vertices,"edges":edges}


def grid_edit(graph, node, window, changes, blobs, *, persist=False):
    desc, a, _, _ = grid_source(graph, node, blobs)
    r,c,n,m = _window(window, a.shape)
    if not isinstance(changes, list) or not 1 <= len(changes) <= n*m:
        raise ValueError("nonempty bounded grid changes required")
    selected = {}
    for change in changes:
        if not isinstance(change, dict) or set(change) != {"row","col","value"}:
            raise ValueError("invalid grid change")
        y,x,v = change["row"],change["col"],change["value"]
        if (type(y) is not int or type(x) is not int or not r<=y<r+n or not c<=x<c+m
                or type(v) not in (int,float) or (y,x) in selected):
            raise ValueError("duplicate, invalid or out-of-window grid sample")
        try:
            with np.errstate(over="ignore", invalid="ignore"):
                value = np.asarray(v, dtype=a.dtype)[()]
        except (OverflowError, ValueError) as exc:
            raise ValueError("invalid grid sample value") from exc
        if not np.isfinite(value):
            raise ValueError("non-finite grid sample value")
        selected[y,x] = value
    if all(a[y,x] == v for (y,x),v in selected.items()):
        raise ValueError("grid edit has no representable effect")
    if desc.get("storage") == "height-tiles/1":
        from .height_tiles import edit
        return edit(desc, selected, blobs, persist=persist)
    if desc.get("storage") == "height-tiles/2":
        from .merkle_arrays import edit
        return edit(desc, selected, blobs, persist=persist)
    with tempfile.TemporaryDirectory(prefix="forge-grid-edit-") as td:
        target = Path(td)/"height.npy"
        out = np.lib.format.open_memmap(target, mode="w+", dtype=a.dtype, shape=a.shape)
        for start in range(0,a.shape[0],256):
            out[start:start+256] = a[start:start+256]
        for (y,x),v in selected.items():
            out[y,x] = v
        out.flush()
        del out
        with target.open("r+b") as f:
            import os
            os.fsync(f.fileno())
        sha, size = file_digest(target)
        if persist:
            blobs.put_file(target, sha, size)
    if sha == desc["object"]:
        raise ValueError("grid edit produced unchanged content")
    return {"object":sha,"bytes":size,"dtype":desc["dtype"],"shape":desc["shape"]}
