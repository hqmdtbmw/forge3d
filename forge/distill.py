"""Semantic distillation: rebuild foreign assets natively in FORGE, and measure it.

    python -m forge.distill asset.obj --out asset.forge.json --report report.json

Each part of the input mesh is *understood* before it is stored: if it is a
sphere or a box, it becomes that primitive (a few dozen bytes, exact and
infinitely smooth), however many triangles it arrived as. Parts v0 cannot
recognise are kept as a compact quantised mesh, so nothing is ever dropped.

The report is the point. It gives bytes in, bytes out, the ratio, and quality
before vs after: surface deviation sampled over the original triangles, and
noise-free renders of original and distilled from three views compared with
PSNR, SSIM and CIEDE2000. The gate fails if quality moved, whatever the ratio.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

from .render import preview
from .render.meshcodec import encode
from .render.scene import Box, Camera, Material, Mesh, Scene, Sphere
from .score import delta_e2000, psnr, ssim

FIT_TOL = 0.005            # a part is a primitive if no vertex deviates more than 0.5% of its size
GATE_DEV_MAX = 0.005       # distilled surface within 0.5% of object size everywhere sampled
GATE_SSIM_MIN = 0.98
GATE_DE_MAX = 1.0          # mean CIEDE2000 below ~1 is not visible


# ---------- input ----------

def load_obj(path: Path) -> list[tuple[str, np.ndarray, np.ndarray]]:
    """Parse OBJ into parts (one per o/g group, then per connected component).
    Vectorised: a multi-megabyte OBJ parses in a fraction of a second."""
    vlines, groups, cur = [], {}, "default"
    for line in Path(path).read_text().splitlines():
        if line.startswith("v "):
            vlines.append(line[2:])
        elif line.startswith(("o ", "g ")):
            parts_ = line.split(maxsplit=1)
            cur = parts_[1].strip() if len(parts_) > 1 else cur
        elif line.startswith("f "):
            # remember how many vertices exist here: negative indices are relative to it
            groups.setdefault(cur, []).append((line[2:], len(vlines)))
    V = np.array(" ".join(vlines).split(), dtype=np.float64).reshape(-1, 3) if vlines else np.zeros((0, 3))
    nv = len(V)
    tri = {}
    for name, flines in groups.items():
        simple = [(f, n) for f, n in flines if "/" not in f and f.count(" ") == 2]
        F, base = [], []
        if simple:
            F.append(np.array(" ".join(f for f, _ in simple).split(), dtype=np.int64).reshape(-1, 3))
            base.append(np.array([n for _, n in simple], dtype=np.int64))
        for f, n in flines:
            if "/" in f or f.count(" ") != 2:   # general polygon or v/vt/vn: fan-triangulate
                idx = [int(tok.split("/")[0]) for tok in f.split()]
                tris = [[idx[0], idx[k], idx[k + 1]] for k in range(1, len(idx) - 1)]
                F.append(np.array(tris, dtype=np.int64))
                base.append(np.full(len(tris), n, dtype=np.int64))
        F = np.vstack(F) if F else np.zeros((0, 3), dtype=np.int64)
        base = np.concatenate(base)[:, None] if base else np.zeros((0, 1), dtype=np.int64)
        F = np.where(F > 0, F - 1, base + F)
        if F.size and (F.min() < 0 or F.max() >= nv):
            raise ValueError(f"{path}: face index out of range in group {name!r}")
        tri[name] = F
    _, remap = _weld(V)
    parts = []
    for name, F in tri.items():
        # connectivity from welded positions (exporters split vertices at hard
        # edges and seams), geometry from the original split vertices so hard
        # edges stay hard when the original is rendered for comparison
        for j, comp in enumerate(_components(remap[F], nv)):
            used, inv = np.unique(F[comp], return_inverse=True)
            label = name if j == 0 else f"{name}.{j}"
            parts.append((label, V[used], inv.reshape(-1, 3)))
    return parts


def _weld(V: np.ndarray, rel_tol: float = 1e-7):
    """Merge vertices that sit at the same position. Exporters split vertices at
    hard edges and texture seams; without welding one box reads as six parts."""
    if len(V) == 0:
        return V, np.arange(0)
    size = float(np.linalg.norm(V.max(0) - V.min(0))) or 1.0
    key = np.round(V / (size * rel_tol)).astype(np.int64)
    _, first, remap = np.unique(key, axis=0, return_index=True, return_inverse=True)
    return V[first], remap.reshape(-1)


def _components(F: np.ndarray, nv: int) -> list[np.ndarray]:
    """Connected components of a triangle list: label propagation with pointer
    jumping, vectorised."""
    label = np.arange(nv)
    while True:
        m = label[F].min(axis=1)
        new = label.copy()
        for k in range(3):
            np.minimum.at(new, F[:, k], m)
        new = new[new]                       # pointer jumping
        if np.array_equal(new, label):
            break
        label = new
    roots = label[F[:, 0]]
    order = np.argsort(roots, kind="stable")
    uniq, starts = np.unique(roots[order], return_index=True)
    return np.split(order, starts[1:])


# ---------- recognition ----------

def fit_sphere(V: np.ndarray):
    A = np.column_stack([2 * V, np.ones(len(V))])
    sol, *_ = np.linalg.lstsq(A, (V ** 2).sum(1), rcond=None)
    c = sol[:3]
    r = float(np.sqrt(max(sol[3] + c @ c, 0.0)))
    dev = np.abs(np.linalg.norm(V - c, axis=1) - r)
    return c, r, float(dev.max() / max(2 * r, 1e-12))


def fit_box(V: np.ndarray):
    lo, hi = V.min(0), V.max(0)
    c, h = (lo + hi) / 2, (hi - lo) / 2
    if (h <= 0).any():
        return c, h, np.inf
    dist = np.min(np.abs(np.abs(V - c) - h), axis=1)   # to nearest face plane
    return c, h, float(dist.max() / np.linalg.norm(2 * h))


# ---------- quality ----------

def sample_surface(V: np.ndarray, F: np.ndarray, n: int, rng) -> np.ndarray:
    a, b, c = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    area = 0.5 * np.linalg.norm(np.cross(b - a, c - a), axis=1)
    pick = rng.choice(len(F), size=n, p=area / area.sum())
    u, v = rng.random(n), rng.random(n)
    flip = u + v > 1
    u[flip], v[flip] = 1 - u[flip], 1 - v[flip]
    return a[pick] + u[:, None] * (b[pick] - a[pick]) + v[:, None] * (c[pick] - a[pick])


def surface_distance(p: np.ndarray, kind: str, prim) -> np.ndarray:
    if kind == "sphere":
        c, r = prim
        return np.abs(np.linalg.norm(p - c, axis=1) - r)
    if kind == "box":
        c, h = prim
        q = np.abs(p - c) - h
        outside = np.linalg.norm(np.maximum(q, 0), axis=1)
        inside = np.minimum(q.max(axis=1), 0)
        return np.abs(outside + inside)
    raise ValueError(kind)


def _views(centre, radius, w, h):
    cams = []
    for az, el in [(35, 20), (-120, 10), (150, 55)]:
        a, e = np.radians(az), np.radians(el)
        dirn = np.array([np.sin(a) * np.cos(e), np.sin(e), np.cos(a) * np.cos(e)])
        eye = centre + dirn * radius / np.sin(np.radians(20) * 0.75)
        cams.append(Camera(tuple(eye), tuple(centre), (0, 1, 0), 40.0, w, h))
    return cams


# ---------- distill ----------

def distill(parts, albedo=(0.7, 0.7, 0.7)):
    """Return (scene_dict, per-part records)."""
    out = {"materials": [{"albedo": list(albedo)}], "spheres": [], "boxes": [], "meshes": []}
    records = []
    for name, V, F in parts:
        c, r, es = fit_sphere(V)
        bc, bh, eb = fit_box(V)
        if es <= FIT_TOL and es <= eb:
            out["spheres"].append({"center": c.round(9).tolist(), "radius": round(r, 9)})
            records.append({"part": name, "as": "sphere", "fit_error": es, "prim": ("sphere", (c, r))})
        elif eb <= FIT_TOL:
            out["boxes"].append({"center": bc.round(9).tolist(), "half": bh.round(9).tolist()})
            records.append({"part": name, "as": "box", "fit_error": eb, "prim": ("box", (bc, bh))})
        else:
            out["meshes"].append(encode(V, F))
            records.append({"part": name, "as": "mesh (not yet recognised)",
                            "fit_error": min(es, eb), "prim": None})
    return out, records


def measure(src: Path, out_path: Path, width: int = 96, height: int = 72, samples: int = 20000) -> dict:
    t0 = time.perf_counter()
    parts = load_obj(src)
    scene_dict, records = distill(parts)
    text = json.dumps(scene_dict, separators=(",", ":"))
    out_path.write_text(text)
    seconds = time.perf_counter() - t0
    bytes_in, bytes_out = src.stat().st_size, len(text.encode())

    rng = np.random.default_rng(0)
    allV = np.vstack([V for _, V, _ in parts])
    size = float(np.linalg.norm(allV.max(0) - allV.min(0)))
    worst_dev = 0.0
    from .render.meshcodec import decode
    mesh_iter = iter(scene_dict["meshes"])
    for (name, V, F), rec in zip(parts, records):
        p = sample_surface(V, F, max(200, samples // len(parts)), rng)
        if rec["prim"] is not None:
            dist = surface_distance(p, *rec["prim"])
        else:  # compact mesh: compare vertex positions after the round trip
            V2, _ = decode(next(mesh_iter))
            dist = np.linalg.norm(V2 - V, axis=1)
        rec["max_deviation_rel"] = float(dist.max() / size)
        worst_dev = max(worst_dev, rec["max_deviation_rel"])
        rec.pop("prim")

    mats = [Material((0.7, 0.7, 0.7))]
    original = Scene(materials=mats, meshes=[Mesh(V, F) for _, V, F in parts])
    distilled = Scene.from_dict(scene_dict)
    centre = (allV.max(0) + allV.min(0)) / 2
    views = []
    for cam in _views(centre, size / 2, width, height):
        a = preview.shade(Scene(camera=cam, materials=mats, meshes=original.meshes))
        b = preview.shade(Scene(camera=cam, materials=distilled.materials, spheres=distilled.spheres,
                                boxes=distilled.boxes, meshes=distilled.meshes))
        views.append({"psnr_db": psnr(b, a), "ssim": ssim(b, a), "delta_e2000": delta_e2000(b, a)})
    q = {"psnr_db_min": min(v["psnr_db"] for v in views), "ssim_min": min(v["ssim"] for v in views),
         "delta_e2000_max": max(v["delta_e2000"] for v in views), "max_surface_deviation_rel": worst_dev}
    gates = {"surface_deviation": worst_dev <= GATE_DEV_MAX, "ssim": q["ssim_min"] >= GATE_SSIM_MIN,
             "delta_e": q["delta_e2000_max"] <= GATE_DE_MAX}
    return {"input": src.name, "bytes_in": bytes_in, "bytes_out": bytes_out,
            "ratio": bytes_in / bytes_out, "triangles_in": int(sum(len(F) for _, _, F in parts)),
            "parts": records, "quality": q, "views": views, "gates": gates,
            "passed": all(gates.values()), "distill_seconds": round(seconds, 3)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="forge.distill", description="Rebuild an OBJ asset natively in FORGE and measure it.")
    ap.add_argument("asset", type=Path)
    ap.add_argument("--out", type=Path, help="distilled FORGE scene (default: ASSET.forge.json)")
    ap.add_argument("--report", type=Path, help="write the measurement report as JSON")
    a = ap.parse_args(argv)
    out = a.out or a.asset.with_suffix(".forge.json")
    rep = measure(a.asset, out)
    print(f"{'PASS' if rep['passed'] else 'FAIL'}  {rep['input']}: {rep['bytes_in']:,} bytes -> "
          f"{rep['bytes_out']:,} bytes  (x{rep['ratio']:,.0f} smaller, {rep['triangles_in']:,} triangles in)")
    for p in rep["parts"]:
        print(f"  {p['part']:<16} -> {p['as']:<26} max deviation {p['max_deviation_rel']:.4%} of size")
    q = rep["quality"]
    print(f"  quality vs original: SSIM >= {q['ssim_min']:.4f}, Delta E <= {q['delta_e2000_max']:.3f}, "
          f"PSNR >= {q['psnr_db_min']:.1f} dB over 3 views")
    if a.report:
        a.report.write_text(json.dumps(rep, indent=2, default=float))
    return 0 if rep["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
