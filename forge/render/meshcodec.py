"""Compact mesh encoding for the parts distillation can't yet turn into recipes.

Vertices are quantised to 16 bits inside the mesh's bounding box, delta-coded
(neighbouring vertices are close), and face indices are delta-coded; both are
then zlib-compressed. Lossy only in vertex position, by at most half a
quantisation step (bbox / 65535 / 2), which the distill report measures."""

from __future__ import annotations

import base64
import zlib

import numpy as np


def encode(vertices: np.ndarray, faces: np.ndarray) -> dict:
    v = np.asarray(vertices, dtype=np.float64)
    lo, hi = v.min(0), v.max(0)
    span = np.where(hi - lo > 0, hi - lo, 1.0)
    q = np.round((v - lo) / span * 65535).astype(np.int64)
    dq = np.diff(q, axis=0, prepend=np.zeros((1, 3), dtype=np.int64)).astype(np.int32)
    f = np.asarray(faces, dtype=np.int64).reshape(-1)
    df = np.diff(f, prepend=0).astype(np.int32)
    blob = zlib.compress(dq.tobytes() + df.tobytes(), 9)
    return {"encoding": "q16-delta-zlib", "n_vertices": len(v), "n_faces": len(faces),
            "lo": lo.tolist(), "hi": hi.tolist(), "data": base64.b64encode(blob).decode("ascii")}


def decode(d: dict) -> tuple[np.ndarray, np.ndarray]:
    if d.get("encoding") != "q16-delta-zlib":
        raise ValueError(f"unknown mesh encoding {d.get('encoding')!r}")
    raw = zlib.decompress(base64.b64decode(d["data"]))
    nv, nf = d["n_vertices"], d["n_faces"]
    dq = np.frombuffer(raw[: nv * 12], dtype=np.int32).reshape(nv, 3).astype(np.int64)
    df = np.frombuffer(raw[nv * 12:], dtype=np.int32).astype(np.int64)
    if df.size != nf * 3:
        raise ValueError("corrupt mesh data")
    q = np.cumsum(dq, axis=0)
    lo, hi = np.array(d["lo"]), np.array(d["hi"])
    span = np.where(hi - lo > 0, hi - lo, 1.0)
    return lo + q / 65535 * span, np.cumsum(df).reshape(nf, 3)
