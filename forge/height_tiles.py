"""Exact, content-addressed height tiles. No duplicated boundary samples.

A descriptor references a canonical manifest, which references independently
addressable NPY tiles. The scene graph owns the descriptor; this module only
derives or reads its immutable storage. This is not a rendering/LOD system.
"""
from __future__ import annotations

import hashlib
from collections import OrderedDict
import json
import math
from pathlib import Path
import tempfile

import numpy as np

from .scenegraph import canonical

STORAGE = "height-tiles/1"
MAX_MANIFEST = 64 * 1024 * 1024
MAX_TILES = 1_000_000
MAX_TILE_SAMPLES = 1_048_576
DTYPES = {"<f4", ">f4", "<f8", ">f8"}


def _sha(x):
    if not isinstance(x, str) or len(x) != 64 or any(c not in "0123456789abcdef" for c in x):
        raise ValueError("invalid height tile hash")
    return x


def _shape(x, minimum=1):
    if not isinstance(x, list) or len(x) != 2 or any(type(v) is not int or v < minimum for v in x):
        raise ValueError("invalid height tile shape")
    return x


def _layout(shape, tile_shape):
    h, w = _shape(shape, 2)
    th, tw = _shape(tile_shape)
    if th * tw > MAX_TILE_SAMPLES:
        raise ValueError("height tile exceeds sample budget")
    nr, nc = (h+th-1)//th, (w+tw-1)//tw
    if nr * nc > MAX_TILES:
        raise ValueError("height tile count exceeds manifest budget")
    return nr, nc


def _bounds(shape, tile_shape, r, c):
    th, tw = tile_shape
    return (r*th, min((r+1)*th, shape[0]), c*tw, min((c+1)*tw, shape[1]))


def manifest(desc, path):
    if (not isinstance(desc, dict) or set(desc) != {"storage","object","bytes","dtype","shape"}
            or desc["storage"] != STORAGE or desc["dtype"] not in DTYPES
            or type(desc["bytes"]) is not int or not 0 < desc["bytes"] <= MAX_MANIFEST):
        raise ValueError("invalid height tiles descriptor")
    _sha(desc["object"])
    _shape(desc["shape"], 2)
    raw = Path(path).read_bytes()
    if len(raw) != desc["bytes"] or hashlib.sha256(raw).hexdigest() != desc["object"]:
        raise ValueError("height tile manifest hash mismatch")
    obj = json.loads(raw)
    if (not isinstance(obj, dict) or set(obj) != {"protocol","shape","dtype","tile_shape","tiles"}
            or obj["protocol"] != STORAGE or obj["shape"] != desc["shape"]
            or obj["dtype"] != desc["dtype"] or canonical(obj) != raw):
        raise ValueError("invalid height tile manifest")
    nr, nc = _layout(obj["shape"], obj["tile_shape"])
    tiles = obj["tiles"]
    if not isinstance(tiles, list) or len(tiles) != nr*nc:
        raise ValueError("incomplete height tile manifest")
    for i, tile in enumerate(tiles):
        if (not isinstance(tile, dict) or set(tile) != {"row","col","object","bytes"}
                or type(tile["row"]) is not int or type(tile["col"]) is not int
                or (tile["row"],tile["col"]) != divmod(i,nc)
                or type(tile["bytes"]) is not int or not 0 < tile["bytes"] <= MAX_TILE_SAMPLES*8+4096):
            raise ValueError("invalid or unordered height tile")
        _sha(tile["object"])
    return obj


def read_tile(obj, tile, path):
    r, c = tile["row"], tile["col"]
    y, yy, x, xx = _bounds(obj["shape"], obj["tile_shape"], r, c)
    a = np.load(path, mmap_mode="r", allow_pickle=False)
    if (not isinstance(a, np.ndarray) or a.shape != (yy-y,xx-x) or a.dtype.str != obj["dtype"]
            or not a.flags.c_contiguous or not np.isfinite(a).all()):
        raise ValueError("height tile type, shape or values mismatch")
    return a


def _store_bytes(raw, blobs, persist):
    sha = hashlib.sha256(raw).hexdigest()
    if persist:
        with tempfile.TemporaryDirectory(prefix="forge-height-manifest-") as td:
            path = Path(td)/"manifest.json"
            path.write_bytes(raw)
            blobs.put_file(path, sha, len(raw))
    return sha, len(raw)


def _store_tile(a, blobs, persist):
    with tempfile.TemporaryDirectory(prefix="forge-height-tile-") as td:
        path = Path(td)/"tile.npy"
        np.save(path, np.ascontiguousarray(a), allow_pickle=False)
        from .dissection_assets import file_digest
        sha, size = file_digest(path)
        if persist:
            blobs.put_file(path, sha, size)
    return sha, size


def _finish(obj, blobs, persist):
    raw = canonical(obj)
    if len(raw) > MAX_MANIFEST:
        raise ValueError("height tile manifest exceeds byte budget")
    sha, size = _store_bytes(raw, blobs, persist)
    return {"storage":STORAGE, "object":sha, "bytes":size,
            "dtype":obj["dtype"], "shape":obj["shape"]}


def migrate(desc, source_path, tile_shape, blobs, *, persist=False):
    """Deterministically tile a verified legacy NPY; preserves dtype and values."""
    if not isinstance(desc, dict) or set(desc) != {"object","bytes","dtype","shape"}:
        raise ValueError("migration requires a flat height NPY")
    from .dissection_assets import file_digest
    if file_digest(source_path) != (_sha(desc["object"]), desc["bytes"]):
        raise ValueError("source height hash mismatch")
    source = np.load(source_path, mmap_mode="r", allow_pickle=False)
    if (source.dtype.str not in DTYPES or source.dtype.str != desc["dtype"]
            or list(source.shape) != desc["shape"] or not source.flags.c_contiguous):
        raise ValueError("invalid source height array")
    nr, nc = _layout(desc["shape"], tile_shape)
    tiles = []
    for r in range(nr):
        for c in range(nc):
            y, yy, x, xx = _bounds(desc["shape"], tile_shape, r, c)
            a = source[y:yy,x:xx]
            if not np.isfinite(a).all():
                raise ValueError("non-finite source height")
            sha, size = _store_tile(a, blobs, persist)
            tiles.append({"row":r,"col":c,"object":sha,"bytes":size})
    obj = {"protocol":STORAGE,"shape":desc["shape"],"dtype":desc["dtype"],
           "tile_shape":tile_shape,"tiles":tiles}
    return _finish(obj, blobs, persist)


class TileArray:
    """Bounded scalar access; only requested tiles are read and verified."""
    def __init__(self, desc, blobs):
        self.obj = manifest(desc, blobs.verify(desc["object"], desc["bytes"]))
        self.shape = tuple(desc["shape"])
        self.dtype = np.dtype(desc["dtype"])
        self.blobs = blobs
        self.cache = OrderedDict()
        self.nr, self.nc = _layout(desc["shape"], self.obj["tile_shape"])

    def tile(self, r, c):
        if type(r) is not int or type(c) is not int or not (0 <= r < self.nr and 0 <= c < self.nc):
            raise ValueError("height tile outside bounds")
        key = (r,c)
        if key not in self.cache:
            entry = self.obj["tiles"][r*self.nc+c]
            path = self.blobs.verify(entry["object"], entry["bytes"])
            self.cache[key] = read_tile(self.obj, entry, path)
            if len(self.cache) > 32:
                self.cache.popitem(last=False)
        self.cache.move_to_end(key)
        return self.cache[key]

    def __getitem__(self, key):
        y, x = key
        if type(y) is not int or type(x) is not int or not (0 <= y < self.shape[0] and 0 <= x < self.shape[1]):
            raise ValueError("height sample outside bounds")
        th, tw = self.obj["tile_shape"]
        return self.tile(y//th,x//tw)[y%th,x%tw]

    def read_window(self, row, col, rows, cols):
        """Read a bounded region, including across tile boundaries."""
        if (any(type(v) is not int for v in (row,col,rows,cols))
                or min(row,col) < 0 or min(rows,cols) < 1 or rows*cols > MAX_TILE_SAMPLES
                or row+rows > self.shape[0] or col+cols > self.shape[1]):
            raise ValueError("height window outside bounds or budget")
        th, tw = self.obj["tile_shape"]
        out = np.empty((rows,cols), dtype=self.dtype)
        for r in range(row//th, (row+rows-1)//th+1):
            for c in range(col//tw, (col+cols-1)//tw+1):
                y,yy,x,xx = _bounds(self.shape, self.obj["tile_shape"], r, c)
                y0,y1,x0,x1 = max(row,y),min(row+rows,yy),max(col,x),min(col+cols,xx)
                out[y0-row:y1-row,x0-col:x1-col] = self.tile(r,c)[y0-y:y1-y,x0-x:x1-x]
        return out

    def materialize(self):
        """Explicit full allocation for legacy export, not a local edit."""
        out = np.empty(self.shape, dtype=self.dtype)
        for t in self.obj["tiles"]:
            r,c = t["row"],t["col"]
            y,yy,x,xx = _bounds(self.obj["shape"], self.obj["tile_shape"], r,c)
            out[y:yy,x:xx] = self.tile(r,c)
        return out


def edit(desc, changes, blobs, *, persist=False):
    """Copy only touched tiles. Caller validates changes against the wire window."""
    array = TileArray(desc, blobs)
    obj = dict(array.obj, tiles=[dict(t) for t in array.obj["tiles"]])
    th, tw = obj["tile_shape"]
    touched = {}
    for (y,x), value in changes.items():
        if not (0 <= y < array.shape[0] and 0 <= x < array.shape[1]):
            raise ValueError("height sample outside bounds")
        key = (y//th,x//tw)
        if key not in touched:
            touched[key] = np.array(array.tile(*key), copy=True)
        touched[key][y%th,x%tw] = value
    changed = 0
    for (r,c), a in sorted(touched.items()):
        if not np.isfinite(a).all():
            raise ValueError("non-finite edited height")
        sha, size = _store_tile(a, blobs, persist)
        index = r*array.nc+c
        if obj["tiles"][index]["object"] != sha:
            changed += 1
        obj["tiles"][index] = {"row":r,"col":c,"object":sha,"bytes":size}
    if not changed:
        raise ValueError("grid edit has no representable effect")
    return _finish(obj, blobs, persist)


def materialize(desc, resolve):
    """Resolve an archived descriptor with resolve(sha, size), then flatten."""
    obj = manifest(desc, resolve(desc["object"], desc["bytes"]))
    out = np.empty(desc["shape"], dtype=np.dtype(desc["dtype"]))
    for tile in obj["tiles"]:
        r,c = tile["row"],tile["col"]
        y,yy,x,xx = _bounds(obj["shape"], obj["tile_shape"], r,c)
        out[y:yy,x:xx] = read_tile(obj, tile, resolve(tile["object"], tile["bytes"]))
    return out
