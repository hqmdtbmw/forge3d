"""Strict sampled geometric parity, independent of visual or physical claims."""
import numpy as np


def distances(source,exported):
    a=np.asarray(source,float);b=np.asarray(exported,float)
    if (a.shape!=b.shape or a.ndim!=2 or a.shape[1]!=3 or not len(a) or
        not np.isfinite(a).all() or not np.isfinite(b).all()):
        raise ValueError("invalid pose samples")
    d=np.linalg.norm(a-b,axis=1)
    return {"median_m":float(np.median(d)),"p95_m":float(np.quantile(d,.95)),"max_m":float(d.max())}


def passes(rows,tolerance_m,ambiguous_vertices):
    if (not rows or not np.isfinite(tolerance_m) or tolerance_m<=0 or
        type(ambiguous_vertices) is not int or ambiguous_vertices<0):raise ValueError("invalid parity gate")
    return not ambiguous_vertices and all(np.isfinite(r["max_m"]) and 0<=r["max_m"]<=tolerance_m for r in rows)
