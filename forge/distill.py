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

def _read_mtl(path: Path) -> tuple[dict, list[str]]:
    """Kd colours per material name, plus features present that v0 can't import."""
    colours, unsupported, cur = {}, [], None
    for line in path.read_text().splitlines():
        tok = line.split()
        if not tok:
            continue
        if tok[0] == "newmtl":
            cur = " ".join(tok[1:])
            colours.setdefault(cur, (0.8, 0.8, 0.8))
        elif tok[0] == "Kd" and cur is not None:
            colours[cur] = tuple(float(np.clip(float(v), 0.0, 1.0)) for v in tok[1:4])
        elif tok[0].startswith("map_") or tok[0] in ("bump", "disp", "norm", "Ks", "Ke", "Pr", "Pm"):
            unsupported.append(tok[0])
    return colours, unsupported


def load_obj(path: Path, with_info: bool = False):
    """Parse OBJ into parts (one per o/g group and material, then per connected
    component). Vectorised: a multi-megabyte OBJ parses in a fraction of a second.

    with_info=True also returns the source inventory: per-part material colours
    from the .mtl, every feature present in the source (texture coordinates,
    authored normals, smoothing groups, texture maps...), which of them v0 does
    not import, and a fingerprint of the source files. Nothing is silently
    dropped: a feature that isn't imported is listed, and full-asset fidelity
    can't pass while one is present."""
    path = Path(path)
    vlines, groups, cur, mat = [], {}, "default", None
    inv = {"v": 0, "f": 0, "vt": 0, "vn": 0, "s": 0, "mtllib": [], "usemtl": set(), "other": set()}
    for line in path.read_text().splitlines():
        if line.startswith("v "):
            vlines.append(line[2:])
        elif line.startswith(("o ", "g ")):
            parts_ = line.split(maxsplit=1)
            cur = parts_[1].strip() if len(parts_) > 1 else cur
        elif line.startswith("f "):
            # remember how many vertices exist here: negative indices are relative to it
            groups.setdefault((cur, mat), []).append((line[2:], len(vlines)))
        elif line.startswith("usemtl"):
            mat = line.split(maxsplit=1)[1].strip() if len(line.split()) > 1 else None
            inv["usemtl"].add(mat)
        elif line.startswith("mtllib"):
            inv["mtllib"] += line.split()[1:]
        elif line.startswith("vt "):
            inv["vt"] += 1
        elif line.startswith("vn "):
            inv["vn"] += 1
        elif line.startswith("s ") and line.split()[1:2] not in (["off"], ["0"]):
            inv["s"] += 1
        elif line.strip() and not line.startswith("#"):
            inv["other"].add(line.split()[0])
    V = np.array(" ".join(vlines).split(), dtype=np.float64).reshape(-1, 3) if vlines else np.zeros((0, 3))
    nv = len(V)
    inv["v"] = nv
    tri = {}
    for key, flines in groups.items():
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
            raise ValueError(f"{path}: face index out of range in group {key[0]!r}")
        tri[key] = F
        inv["f"] += len(F)
    _, remap = _weld(V)
    parts, part_mats = [], []
    for (name, mname), F in tri.items():
        # connectivity from welded positions (exporters split vertices at hard
        # edges and seams), geometry from the original split vertices so hard
        # edges stay hard when the original is rendered for comparison
        for j, comp in enumerate(_components(remap[F], nv)):
            used, invi = np.unique(F[comp], return_inverse=True)
            label = (name if mname in (None, name) else f"{name}/{mname}") + ("" if j == 0 else f".{j}")
            parts.append((label, V[used], invi.reshape(-1, 3)))
            part_mats.append(mname)
    if not with_info:
        return parts
    import hashlib
    h = hashlib.sha256(path.read_bytes())
    colours, unsupported = {}, []
    for lib in inv["mtllib"]:
        mp = path.parent / lib
        if mp.is_file():
            h.update(mp.read_bytes())
            c, u = _read_mtl(mp)
            colours.update(c)
            unsupported += u
        else:
            unsupported.append(f"missing material library {lib}")
    for m in inv["usemtl"]:
        if m is not None and m not in colours:
            unsupported.append(f"material {m!r} not defined in any .mtl")
    if inv["vt"]:
        unsupported.append(f"{inv['vt']} texture coordinates (vt)")
    if inv["vn"]:
        unsupported.append(f"{inv['vn']} authored normals (vn)")
    if inv["s"]:
        unsupported.append("smoothing groups (s)")
    for k in sorted(inv["other"] - {"v", "f", "o", "g", "usemtl", "mtllib", "vt", "vn", "s"}):
        unsupported.append(f"unrecognised directive {k!r}")
    info = {"fingerprint": h.hexdigest(),
            "part_albedo": [colours.get(m) if m is not None else None for m in part_mats],
            "inventory": {"vertices": inv["v"], "faces": inv["f"], "vt": inv["vt"], "vn": inv["vn"],
                          "materials_used": sorted(m for m in inv["usemtl"] if m is not None),
                          "mtllib": inv["mtllib"]},
            "unsupported": sorted(set(unsupported))}
    return parts, info


def _weld(V: np.ndarray, rel_tol: float = 1e-7):
    """Merge vertices that sit at the same position. Exporters split vertices at
    hard edges and texture seams; without welding one box reads as six parts."""
    if len(V) == 0:
        return V, np.arange(0)
    size = float(np.linalg.norm(V.max(0) - V.min(0))) or 1.0
    key = np.round(V / (size * rel_tol)).astype(np.int64)
    _, first, remap = np.unique(key, axis=0, return_index=True, return_inverse=True)
    return V[first], remap.reshape(-1)


def _weld_faces(V: np.ndarray, F: np.ndarray) -> np.ndarray:
    """Faces re-indexed onto welded vertices (for topology checks only)."""
    _, remap = _weld(V)
    return remap[F]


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

def is_closed(F: np.ndarray) -> bool:
    """Watertight check: every edge is shared by exactly two triangles. Only a
    closed surface can become a solid primitive; an open shell (a garment, a
    band, a box missing a side) stays a separate surface, never a solid that
    would swallow what is inside it."""
    e = np.sort(np.vstack([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]), axis=1)
    _, counts = np.unique(e, axis=0, return_counts=True)
    return bool(len(counts)) and bool((counts == 2).all())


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

DEFAULT_ALBEDO = (0.7, 0.7, 0.7)


def distill(parts, part_albedo=None):
    """Return (scene_dict, per-part records). part_albedo gives each part's
    colour from the source materials (None = default grey)."""
    part_albedo = part_albedo or [None] * len(parts)
    colours = []
    def mat_index(a):
        a = tuple(float(v) for v in (a if a is not None else DEFAULT_ALBEDO))
        if a not in colours:
            colours.append(a)
        return colours.index(a)
    out = {"materials": [], "spheres": [], "boxes": [], "meshes": []}
    records = []
    for (name, V, F), alb in zip(parts, part_albedo):
        mi = mat_index(alb)
        closed = is_closed(_weld_faces(V, F))
        c, r, es = fit_sphere(V)
        bc, bh, eb = fit_box(V)
        if not closed:
            es = eb = np.inf   # open surfaces are never solids
        if es <= FIT_TOL and es <= eb:
            out["spheres"].append({"name": name, "center": c.round(9).tolist(), "radius": round(r, 9), "material": mi})
            records.append({"part": name, "as": "sphere", "fit_error": es, "prim": ("sphere", (c, r))})
        elif eb <= FIT_TOL:
            out["boxes"].append({"name": name, "center": bc.round(9).tolist(), "half": bh.round(9).tolist(), "material": mi})
            records.append({"part": name, "as": "box", "fit_error": eb, "prim": ("box", (bc, bh))})
        else:
            out["meshes"].append(dict(encode(V, F), material=mi, name=name))
            records.append({"part": name, "as": "mesh (not yet recognised)" if closed else "open surface (kept separate)",
                            "fit_error": float(min(es, eb)) if np.isfinite(min(es, eb)) else None, "prim": None})
        records[-1]["albedo"] = list(colours[mi])
    out["materials"] = [{"albedo": list(c)} for c in colours] or [{"albedo": list(DEFAULT_ALBEDO)}]
    return out, records


def measure(src: Path, out_path: Path, width: int = 96, height: int = 72, samples: int = 20000) -> dict:
    t0 = time.perf_counter()
    parts, info = load_obj(src, with_info=True)
    scene_dict, records = distill(parts, info["part_albedo"])
    text = json.dumps(scene_dict, separators=(",", ":"))
    out_path.write_text(text)
    seconds = time.perf_counter() - t0
    bytes_in = src.stat().st_size + sum((src.parent / m).stat().st_size for m in info["inventory"]["mtllib"]
                                        if (src.parent / m).is_file())
    bytes_out = len(text.encode())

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

    # the original is rendered with its own source materials, so a change in
    # material alone changes the comparison, not just the geometry
    mats = [Material(tuple(a) if a is not None else DEFAULT_ALBEDO) for a in info["part_albedo"]] or \
        [Material(DEFAULT_ALBEDO)]
    original = Scene(materials=mats, meshes=[Mesh(V, F, i) for i, (_, V, F) in enumerate(parts)])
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
    geometry_passed = all(gates.values())
    unsupported = info["unsupported"]
    full = {"passed": geometry_passed and not unsupported,
            "status": ("PASS" if geometry_passed and not unsupported else
                       "FAIL" if not geometry_passed else "UNVERIFIED: source has features v0 does not import"),
            "unsupported": unsupported}
    return {"input": src.name, "source_fingerprint": info["fingerprint"], "inventory": info["inventory"],
            "geometry_fidelity": {"passed": geometry_passed, "gates": gates},
            "full_asset_fidelity": full,
            "bytes_in": bytes_in, "bytes_out": bytes_out,
            "ratio": bytes_in / bytes_out, "triangles_in": int(sum(len(F) for _, _, F in parts)),
            "parts": records, "quality": q, "views": views, "gates": gates,
            "passed": full["passed"], "distill_seconds": round(seconds, 3)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="forge.distill", description="Rebuild an OBJ asset natively in FORGE and measure it.")
    ap.add_argument("asset", type=Path)
    ap.add_argument("--out", type=Path, help="distilled FORGE scene (default: ASSET.forge.json)")
    ap.add_argument("--report", type=Path, help="write the measurement report as JSON")
    a = ap.parse_args(argv)
    out = a.out or a.asset.with_suffix(".forge.json")
    rep = measure(a.asset, out)
    full = rep["full_asset_fidelity"]
    print(f"{full['status'].split(':')[0]}  {rep['input']}: {rep['bytes_in']:,} bytes -> "
          f"{rep['bytes_out']:,} bytes  (x{rep['ratio']:,.0f} smaller, {rep['triangles_in']:,} triangles in)")
    for p in rep["parts"]:
        print(f"  {p['part']:<16} -> {p['as']:<26} max deviation {p['max_deviation_rel']:.4%} of size")
    print(f"  geometry fidelity: {'PASS' if rep['geometry_fidelity']['passed'] else 'FAIL'}; "
          f"full-asset fidelity: {full['status']}")
    for u in full["unsupported"]:
        print(f"    not imported yet: {u}")
    q = rep["quality"]
    print(f"  quality vs original: SSIM >= {q['ssim_min']:.4f}, Delta E <= {q['delta_e2000_max']:.3f}, "
          f"PSNR >= {q['psnr_db_min']:.1f} dB over 3 views")
    if a.report:
        a.report.write_text(json.dumps(rep, indent=2, default=float))
    return 0 if rep["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
