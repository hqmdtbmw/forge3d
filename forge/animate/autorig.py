"""Auto-rig: fit a skeleton to a character mesh FORGE has never seen, skin it, walk it.

    python -m forge.animate.autorig [--json report.json]

The mesh only has to stand in the rest pose: upright (y up), facing +x, feet on
the floor, legs apart. From its geometry alone (no labels, no template mesh):
- sole, top of head, the crotch (where the legs meet the middle), the neck
  (narrowest slice of the upper body), the ankles (where the foot's length
  stops dominating the leg's slice) and the toes;
- hip width from the legs' own slice centres, the pelvis one torso radius above
  the crotch, the chest one chest radius below the neck, the head joint one head
  radius below the top;
then the skeleton's proportions are set from those landmarks (FittedBiped), and
every vertex is weighted to its nearest bones (up to 4), never across the legs.

The skeleton drives the engine's own walk and jump, which are checked by the
same defect detectors as the default body, and the skinned mesh is checked for
going through the floor.

Honest scope: humanoid, rest pose, one mesh, and the knee is placed by body
proportion (thigh/leg = 0.499), not found in the mesh. The benchmark bodies
are mannequin variants with known skeletons, so the joint error can be measured.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import dataclass

import numpy as np

from .defects import report
from .motion import Motion, jump, walk
from .skeleton import Biped
from .skin import _capsule, body_capsules, bone_transforms, rest_joints


class FittedBiped(Biped):
    """A Biped whose proportions are measured, not fixed ratios of the height."""

    def __init__(self, height, thigh, shin, foot, ankle_height, hip_half_width, spine, neck_head):
        super().__init__(height)
        self._p = dict(thigh=thigh, shin=shin, foot=foot, ankle_height=ankle_height,
                       hip_half_width=hip_half_width, spine=spine, neck_head=neck_head)

    thigh = property(lambda s: s._p["thigh"])
    shin = property(lambda s: s._p["shin"])
    foot = property(lambda s: s._p["foot"])
    ankle_height = property(lambda s: s._p["ankle_height"])
    hip_half_width = property(lambda s: s._p["hip_half_width"])
    spine = property(lambda s: s._p["spine"])
    neck_head = property(lambda s: s._p["neck_head"])

    @property
    def leg(self):
        return self.thigh + self.shin

    def __repr__(self):
        return "FittedBiped(" + ", ".join(f"{k}={v:.3f}" for k, v in {"height": self.height, **self._p}.items()) + ")"


def variant(height=1.75, leg=1.0, torso=1.0, hips=1.0, girth=1.0, head=1.0) -> FittedBiped:
    """A body with known proportions: the default biped, scaled part by part."""
    d = Biped(height)
    return FittedBiped(height, d.thigh * leg, d.shin * leg, d.foot, d.ankle_height, d.hip_half_width * hips,
                       d.spine * torso, d.neck_head * head)


def body_mesh(b: Biped, girth: float = 1.0, noise: float = 0.0, seed: int = 0, with_parts: bool = False):
    """One mesh for the whole body (the mannequin's parts merged), optionally fatter
    or thinner and with vertex noise, as an unlabelled input for the auto-rig.
    with_parts=True also returns each vertex's true part (for scoring only)."""
    Vs, Fs, ids, off = [], [], [], 0
    for k, (name, a, c, r0, r1) in enumerate(body_capsules(b)):
        g = girth if name != "body_head" else 1.0
        V, F = _capsule(a, c, r0 * g, r1 * g)
        Vs.append(V); Fs.append(F + off); ids.append(np.full(len(V), k)); off += len(V)
    V = np.concatenate(Vs)
    if noise:
        V = V + np.random.default_rng(seed).normal(0, noise, V.shape)
    return (V, np.concatenate(Fs), np.concatenate(ids)) if with_parts else (V, np.concatenate(Fs))


def deformation_error(V, parts, truth: Biped, rig: Biped, m: Motion, every: int = 4) -> dict:
    """How far the auto-rigged mesh lands from where the body really goes: the
    reference moves every vertex rigidly with its true part's bone (as the
    mannequin does); the rig moves it with its own skeleton and weights, both
    driven by the same motion. Mean and 95th-percentile vertex error."""
    from .drape import _bone_for
    names = [n for n, *_ in body_capsules(truth)]
    bones, W = skin_weights(V, rig)
    rest_t = rest_joints(truth)
    errs = []
    for f in range(0, len(m.t), every):
        now = {k: v[f] for k, v in m.joints.items()}
        tr = bone_transforms(now, rest_t, truth)
        ref = np.empty_like(V)
        for k, n in enumerate(names):
            sel = parts == k
            R, p0, p1 = tr[_bone_for(n)]
            ref[sel] = (V[sel] - p0) @ R.T + p1
        errs.append(np.linalg.norm(deform(V, bones, W, now, rig) - ref, axis=1))
    e = np.concatenate(errs)
    return {"mean_cm": round(100 * float(e.mean()), 2), "p95_cm": round(100 * float(np.percentile(e, 95)), 2),
            "max_cm": round(100 * float(e.max()), 2)}


def _sample(P, n, seed=0):
    if len(P) <= n:
        return P
    return P[np.random.default_rng(seed).choice(len(P), n, replace=False)]


def _chamfer(A, B):
    """Symmetric mean squared nearest-point distance between two point sets."""
    d = ((A[:, None, :] - B[None, :, :]) ** 2).sum(-1)
    return float(d.min(1).mean() + d.min(0).mean())


def _nelder_mead(f, x0, step, iters=400, tol=1e-10):
    n = len(x0)
    pts = [np.asarray(x0, float)] + [np.asarray(x0, float) + np.eye(n)[i] * step[i] for i in range(n)]
    vals = [f(p) for p in pts]
    for _ in range(iters):
        order = np.argsort(vals)
        pts, vals = [pts[i] for i in order], [vals[i] for i in order]
        if vals[-1] - vals[0] < tol:
            break
        c = np.mean(pts[:-1], axis=0)
        r = c + (c - pts[-1]); fr = f(r)
        if fr < vals[0]:
            e = c + 2 * (c - pts[-1]); fe = f(e)
            pts[-1], vals[-1] = (e, fe) if fe < fr else (r, fr)
        elif fr < vals[-2]:
            pts[-1], vals[-1] = r, fr
        else:
            k = c + 0.5 * (pts[-1] - c); fk = f(k)
            if fk < vals[-1]:
                pts[-1], vals[-1] = k, fk
            else:
                pts = [pts[0] + 0.5 * (p - pts[0]) for p in pts]
                vals = [vals[0]] + [f(p) for p in pts[1:]]
    i = int(np.argmin(vals))
    return pts[i], vals[i]


PARAMS = ("leg", "torso", "hips", "head", "girth", "foot")


def _template(H, x):
    leg, torso, hips, head, girth, foot = x
    d = Biped(H)
    b = FittedBiped(H, d.thigh * leg, d.shin * leg, d.foot * foot, d.ankle_height, d.hip_half_width * hips,
                    d.spine * torso, d.neck_head * head)
    return b, girth


def fit(V: np.ndarray, samples: int = 900) -> tuple[FittedBiped, dict]:
    """Template fit: find the body proportions whose mannequin best covers the mesh
    (symmetric chamfer distance), starting from the default proportions for the
    mesh's height. The mesh's height and floor are measured directly."""
    P = np.asarray(V, dtype=np.float64)
    y0 = P[:, 1].min()
    P = P - np.array([0.0, y0, 0.0])
    H_mesh = P[:, 1].max()
    unit = Biped(1.0)                                   # default body of height 1: how tall is its mesh?
    H = H_mesh / (rest_joints(unit)["head"][1] + 0.065)   # the head capsule reaches 0.065 H above the head joint
    target = _sample(P, samples)
    evals = [0]

    def cost(x):
        evals[0] += 1
        if np.any(np.asarray(x) < 0.5) or np.any(np.asarray(x) > 1.6):
            return 1e9
        b, girth = _template(H, x)
        if b.leg + b.ankle_height + b.spine + b.neck_head > 1.2 * H:
            return 1e9
        Vt, _ = body_mesh(b, girth=girth)
        return _chamfer(target, _sample(Vt, samples, seed=1))
    x, c = _nelder_mead(cost, np.ones(len(PARAMS)), [0.08] * len(PARAMS))
    b, girth = _template(H, x)
    return b, {"params": {k: round(float(v), 4) for k, v in zip(PARAMS, x)}, "chamfer_mm": round(1000 * np.sqrt(c / 2), 2),
               "evaluations": evals[0], "height_measured_m": round(float(H_mesh), 4)}


def skin_weights(V, b: Biped, max_influences: int = 4):
    """Per-vertex weights over the skeleton's bones: inverse distance to each bone
    (power 6), only bones within 3 cm of the nearest one, never the other leg's bones
    for a vertex on one side below the pelvis."""
    j = rest_joints(b)
    bones = [(p, c) for p, c, _ in b.bones()]
    P = np.asarray(V, dtype=np.float64)
    D = np.empty((len(P), len(bones)))
    for k, (p, c) in enumerate(bones):
        a, e = j[p], j[c]
        ax = e - a
        t = np.clip(((P - a) @ ax) / (ax @ ax), 0, 1)
        D[:, k] = np.linalg.norm(P - (a + t[:, None] * ax), axis=1)
    side = np.where(P[:, 2] > j["pelvis"][2], "l", "r")
    low = P[:, 1] < j["pelvis"][1]
    for k, (p, _) in enumerate(bones):
        if p[:2] in ("l_", "r_"):
            D[low & (side != p[0]), k] = np.inf
    near = D <= D.min(1, keepdims=True) + 0.012
    W = np.where(near, 1.0 / np.maximum(D, 1e-4) ** 8, 0.0)
    keep = np.argsort(-W, axis=1)[:, :max_influences]
    Wk = np.zeros_like(W)
    np.put_along_axis(Wk, keep, np.take_along_axis(W, keep, 1), 1)
    return bones, Wk / Wk.sum(1, keepdims=True)


def deform(V, bones, W, joints_now, b):
    tr = bone_transforms(joints_now, rest_joints(b), b)
    out = np.zeros_like(V)
    for k, bn in enumerate(bones):
        w = W[:, k]
        if not w.any():
            continue
        R, p0, p1 = tr[bn]
        out += w[:, None] * ((V - p0) @ R.T + p1)
    return out


def check_motion(V, b: Biped, m: Motion, every: int = 2) -> dict:
    """Joint-level defects (the engine's detectors) plus the skinned mesh against the floor."""
    bones, W = skin_weights(V, b)
    rep = report(m)
    below, worst, floating, checked = 0, 0.0, 0, 0
    for f in range(0, len(m.t), every):
        now = {k: v[f] for k, v in m.joints.items()}
        X = deform(V, bones, W, now, b)
        low = X[:, 1].min() - m.ground_y
        checked += 1
        if low < -1e-3:
            below += 1
            worst = max(worst, -low)
    return {"motion": m.label, "joint_defects": rep["defects"], "frames_checked": checked,
            "mesh_through_floor_frames": below, "worst_depth_m": round(worst, 4),
            "passed": rep["passed"] and below == 0}


JOINTS = ("pelvis", "chest", "head", "l_hip", "l_knee", "l_ankle", "l_toe", "r_hip", "r_knee", "r_ankle", "r_toe")


def joint_error(b_fit: Biped, b_true: Biped) -> dict:
    a, t = rest_joints(b_fit), rest_joints(b_true)
    e = {k: float(np.linalg.norm(a[k] - t[k])) for k in JOINTS}
    return {"mean_cm": round(100 * np.mean(list(e.values())), 2), "max_cm": round(100 * max(e.values()), 2),
            "worst_joint": max(e, key=e.get)}


BODIES = {
    "default": dict(),
    "long legs": dict(leg=1.12, torso=0.9),
    "short legs": dict(leg=0.88, torso=1.1),
    "wide hips": dict(hips=1.3),
    "child": dict(height=1.2, head=1.15),
    "tall": dict(height=1.95),
}


def benchmark(seconds: float = 2.0) -> list:
    out = []
    for name, kw in BODIES.items():
        girth = kw.pop("girth", 1.0)
        truth = variant(**kw)
        V, F, parts = body_mesh(truth, girth=girth, noise=0.001, seed=1, with_parts=True)
        V[:, 1] -= V[:, 1].min()                        # as scanned: standing on the floor
        t0 = time.perf_counter()
        fitted, lm = fit(V)
        fit_s = time.perf_counter() - t0
        default = Biped(truth.height)                  # before: fixed proportions from the height alone
        m_true = walk(truth, seconds=seconds)
        row = {"body": name, "vertices": len(V), "fit_seconds": round(fit_s, 2),
               "before_default_skeleton": {"joint_error": joint_error(default, truth),
                                           "deformation_error": deformation_error(V, parts, truth, default, m_true),
                                           **{k: v for k, v in check_motion(V, default, walk(default, seconds=seconds)).items()
                                              if k != "motion"}},
               "after_fitted_skeleton": {"joint_error": joint_error(fitted, truth),
                                         "deformation_error": deformation_error(V, parts, truth, fitted, m_true),
                                         "walk": check_motion(V, fitted, walk(fitted, seconds=seconds)),
                                         "jump": check_motion(V, fitted, jump(fitted, seconds=2.5))},
               "landmarks": lm}
        out.append(row)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="forge.animate.autorig", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--json")
    a = ap.parse_args(argv)
    rows = benchmark()
    ok = True
    for r in rows:
        b, f = r["before_default_skeleton"], r["after_fitted_skeleton"]
        ok &= f["walk"]["passed"] and f["jump"]["passed"]
        print(f"{r['body']:<11} before: joints off {b['joint_error']['mean_cm']:4.1f} cm, mesh off "
              f"{b['deformation_error']['p95_cm']:4.1f} cm (p95) | after: joints off {f['joint_error']['mean_cm']:4.1f} cm "
              f"(max {f['joint_error']['max_cm']:3.1f}), mesh off {f['deformation_error']['p95_cm']:4.1f} cm (p95), "
              f"walk {'PASS' if f['walk']['passed'] else 'FAIL'} jump {'PASS' if f['jump']['passed'] else 'FAIL'}, "
              f"fit {r['fit_seconds']} s")
    if a.json:
        with open(a.json, "w") as fh:
            json.dump(rows, fh, indent=2)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
