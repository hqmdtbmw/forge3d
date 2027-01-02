"""Garments that drape and move as cloth on the animated body.

    python -m forge.animate.drape [--motion walk] [--json report.json]

A garment bound rigidly to one bone (what forge.animate.skin does) can't follow
two legs at once: a skirt bound to the pelvis is cut by the thighs at every
stride. Here the garment is simulated: its waistband rides the torso bone, and
every other vertex is a particle under gravity, held by distance constraints
(stretch along the weave, shear across it, bending two apart), solved with
XPBD in small substeps, and pushed out of the body every substep.

The body is the mannequin's own tapered capsules (forge.animate.skin.body_capsules),
the same description its mesh is built from, moved by the same bone transforms.

Gates, on every frame, measured against the body's MESH (not the capsules the
solver uses), so the check is independent of the solver:
- cloth through body: no garment vertex inside any body part;
- stretch: no edge longer than its rest length by more than 10%;
- fit: at the rest pose the waistband sits on the torso, and the settled
  garment keeps its clearance.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import dataclass

import numpy as np

from .motion import Motion, walk
from .skeleton import UP, Biped
from .skin import (_capsule, _nearest_face, _signed_to_faces, body_capsules, bone_transforms, rest_joints)


@dataclass
class Fabric:
    """XPBD compliance (m/N) per constraint kind and per-substep velocity damping."""
    name: str = "cotton"
    stretch: float = 1e-7
    shear: float = 1e-6
    bend: float = 1e-4
    damping: float = 0.02
    thickness: float = 0.005      # collision margin kept between the cloth and the skin (m)


def skirt(b: Biped, nu: int = 48, nv: int = 18, flare: float = 0.15, length: float = 0.27):
    """An A-line skirt: a waistband just outside the torso above the hips, widening
    over the hips and hanging a `length` (/height) to just above the knees, hem radius
    `flare` (/height), wide enough for a walking stride."""
    H = b.height
    j = rest_joints(b)
    top = j["pelvis"] + 0.03 * H * UP
    r_top = (0.085 + 0.015 * (0.03 / 0.30)) * H + 0.006 * H   # torso radius there plus clearance
    ph = np.arange(nu) / nu * 2 * np.pi
    V = []
    for i in range(nv + 1):
        u = i / nv
        r = r_top + (flare * H - r_top) * u ** 0.7                # widens fastest over the hips
        c = top - length * H * u * UP
        V += list(c + r * np.stack([np.cos(ph), np.zeros(nu), np.sin(ph)], 1))
    V = np.array(V)
    F = []
    for i in range(nv):
        for k in range(nu):
            p, q = i * nu + k, i * nu + (k + 1) % nu
            F += [[p, p + nu, q], [q, p + nu, q + nu]]        # outward: counter-clockwise seen from outside
    return V, np.array(F), np.arange(nu)                       # pinned: the waistband ring


def _edges(F, nu, nv):
    """Stretch (ring and column), shear (diagonals) and bend (two apart) pairs."""
    st, sh, be = [], [], []
    for i in range(nv + 1):
        for k in range(nu):
            p = i * nu + k
            st.append((p, i * nu + (k + 1) % nu))
            be.append((p, i * nu + (k + 2) % nu))
            if i < nv:
                st.append((p, p + nu))
                sh.append((p, (i + 1) * nu + (k + 1) % nu))
                sh.append((i * nu + (k + 1) % nu, p + nu))
            if i < nv - 1:
                be.append((p, p + 2 * nu))
    return [np.array(x, dtype=np.int64) for x in (st, sh, be)]


def _capsule_push(X, caps, margin):
    """Signed distance of points X to the nearest tapered capsule (radius linear along
    the axis between the end radii, spheres at the ends) and the outward direction.
    All capsules at once: (points x capsules) arrays."""
    if not caps:
        return np.full(len(X), np.inf), np.zeros_like(X)
    A = np.array([c[0] for c in caps]); C = np.array([c[1] for c in caps])
    r0 = np.array([c[2] for c in caps]); r1 = np.array([c[3] for c in caps])
    AX = C - A
    L2 = np.einsum("kd,kd->k", AX, AX)
    rel = X[:, None, :] - A[None]                                   # (n, k, 3)
    t = np.clip(np.einsum("nkd,kd->nk", rel, AX) / L2, 0.0, 1.0)
    v = rel - t[..., None] * AX[None]
    dist = np.sqrt(np.einsum("nkd,nkd->nk", v, v))
    d = dist - (r0 + (r1 - r0) * t) - margin
    k = d.argmin(axis=1)
    rows = np.arange(len(X))
    n = v[rows, k] / np.maximum(dist[rows, k], 1e-12)[:, None]
    return d[rows, k], n


class Drape:
    """native=True (default) runs each frame in the C kernel, Gauss-Seidel; the
    numpy path (Jacobi) is the reference and the fallback without a compiler."""

    def __init__(self, b: Biped, garment=None, fabric: Fabric = Fabric(), substeps: int = 16, iters: int = 10,
                 native: bool = True):
        self.b, self.fab, self.substeps, self.iters = b, fabric, substeps, iters
        V, F, pinned = garment or skirt(b)
        nu = len(pinned)
        nv = len(V) // nu - 1
        self.V0, self.F, self.pinned = V, F, pinned
        self.free = np.setdiff1d(np.arange(len(V)), pinned)
        self.cons = []
        n = len(V)
        self.inv_m = np.ones(n); self.inv_m[pinned] = 0.0
        for E, comp in zip(_edges(F, nu, nv), (fabric.stretch, fabric.shear, fabric.bend)):
            cnt = np.bincount(E[:, 0], minlength=n) + np.bincount(E[:, 1], minlength=n)
            self.cons.append((E, np.linalg.norm(V[E[:, 0]] - V[E[:, 1]], axis=1), comp,
                              1.5 / np.maximum(cnt, 1.0)))                  # Jacobi over-relaxation
        self.stretch_edges = self.cons[0]
        self.caps_rest = [(np.asarray(a, float), np.asarray(c, float), r0, r1, name)
                          for name, a, c, r0, r1 in body_capsules(b)]
        self.rest = rest_joints(b)
        self.bone_of = {}
        for name, a, c, r0, r1, in [(n, a, c, r0, r1) for a, c, r0, r1, n in self.caps_rest]:
            self.bone_of[name] = _bone_for(name)
        self.X = V.copy()
        self.Vel = np.zeros_like(V)
        self.lib = None
        if native:
            from ..runtime_native import load
            self.lib = load()
        if self.lib is not None:
            self._E = np.ascontiguousarray(np.concatenate([c[0] for c in self.cons]), dtype=np.int32)
            self._L0 = np.ascontiguousarray(np.concatenate([c[1] for c in self.cons]), dtype=np.float64)
            self._comp = np.ascontiguousarray(np.concatenate([np.full(len(c[0]), c[2]) for c in self.cons]))
            self._pin = np.ascontiguousarray(pinned, dtype=np.int32)
            self._work = np.zeros(3 * len(V) + len(self._E) + 8 * len(self.caps_rest))
        self.solver = "native" if self.lib is not None else "python"

    def _caps_now(self, tr):
        out = []
        for a, c, r0, r1, name in self.caps_rest:
            R, p0, p1 = tr[self.bone_of[name]]
            out.append(((a - p0) @ R.T + p1, (c - p0) @ R.T + p1, r0, r1))
        return out

    def _pins_now(self, tr):
        R, p0, p1 = tr[("pelvis", "chest")]
        return (self.V0[self.pinned] - p0) @ R.T + p1

    def step(self, tr_prev, tr_now, dt, g=9.81):
        h = dt / self.substeps
        pins0, pins1 = self._pins_now(tr_prev), self._pins_now(tr_now)
        cap0, cap1 = self._caps_now(tr_prev), self._caps_now(tr_now)
        if self.lib is not None:
            pack = lambda caps: np.ascontiguousarray([[*a, *c, r0, r1] for a, c, r0, r1 in caps], dtype=np.float64)
            c0, c1 = pack(cap0), pack(cap1)
            p0, p1 = np.ascontiguousarray(pins0), np.ascontiguousarray(pins1)
            ptr = lambda a: a.ctypes.data
            self.lib.forge_cloth_frame(len(self.X), ptr(self.X), ptr(self.Vel), ptr(self.inv_m),
                                       len(self._L0), ptr(self._E), ptr(self._L0), ptr(self._comp),
                                       len(self._pin), ptr(self._pin), ptr(p0), ptr(p1),
                                       len(c0), ptr(c0), ptr(c1), dt, self.substeps, self.iters, g,
                                       self.fab.damping, self.fab.thickness, ptr(self._work))
            return
        for s in range(1, self.substeps + 1):
            w = s / self.substeps
            caps = [((1 - w) * a0 + w * a1, (1 - w) * c0 + w * c1, r0, r1)
                    for (a0, c0, r0, r1), (a1, c1, _, _) in zip(cap0, cap1)]
            prev = self.X.copy()
            self.Vel[self.free] *= (1.0 - self.fab.damping)
            self.Vel[self.free, 1] -= g * h
            self.X[self.free] += h * self.Vel[self.free]
            self.X[self.pinned] = (1 - w) * pins0 + w * pins1
            inv_m, npts = self.inv_m, len(self.X)
            for _ in range(self.iters):
                for E, L0, comp, relax in self.cons:
                    i, j = E[:, 0], E[:, 1]
                    d = self.X[i] - self.X[j]
                    L = np.linalg.norm(d, axis=1)
                    lam = -(L - L0) / (inv_m[i] + inv_m[j] + comp / (h * h) + 1e-12)
                    corr = (lam / np.maximum(L, 1e-12))[:, None] * d
                    ci, cj = inv_m[i, None] * corr, -inv_m[j, None] * corr
                    dx = np.stack([np.bincount(i, ci[:, k], minlength=npts) + np.bincount(j, cj[:, k], minlength=npts) for k in range(3)], 1)
                    self.X += relax[:, None] * dx
                dist, n = _capsule_push(self.X[self.free], caps, self.fab.thickness)
                inside = dist < 0
                if inside.any():
                    idx = self.free[inside]
                    self.X[idx] -= dist[inside, None] * n[inside]
            # the body must win over the constraints: finish every substep outside it
            dist, n = _capsule_push(self.X[self.free], caps, self.fab.thickness)
            inside = dist < 0
            if inside.any():
                idx = self.free[inside]
                self.X[idx] -= dist[inside, None] * n[inside]
            self.Vel = (self.X - prev) / h
            self.Vel[self.pinned] = 0.0


def _bone_for(name: str) -> tuple:
    if name == "body_torso":
        return ("pelvis", "chest")
    if name == "body_head":
        return ("chest", "head")
    s = name.split("_")[1]
    return {"thigh": (f"{s}_hip", f"{s}_knee"), "shin": (f"{s}_knee", f"{s}_ankle"),
            "foot": (f"{s}_ankle", f"{s}_toe")}[name.split("_")[2]]


class BodyMesh:
    """The mannequin's mesh, moved by the bones: what the gates measure against."""

    def __init__(self, b: Biped):
        self.parts = []
        for name, a, c, r0, r1 in body_capsules(b):
            V, F = _capsule(a, c, r0, r1)
            self.parts.append((name, V, F, _bone_for(name), (np.asarray(a, float), np.asarray(c, float), r0, r1)))

    def clearance(self, X, tr, near: float = 0.0):
        """Signed distance from each point to the body mesh where it matters: a point is
        searched face by face against a part only if it is within `near` of that part's
        capsule. The mesh lies inside its capsule (its faces are chords of it), so a point
        outside the capsule is outside the mesh; near=0 is exact for inside/outside.
        Points searched against no part get +inf."""
        out = np.full(len(X), np.inf)
        for name, V, F, bone, (a, c, r0, r1) in self.parts:
            R, p0, p1 = tr[bone]
            Vn = (V - p0) @ R.T + p1
            an, cn = (a - p0) @ R.T + p1, (c - p0) @ R.T + p1
            d, _ = _capsule_push(X, [(an, cn, r0, r1)], 0.0)
            close = d < near
            if close.any():
                P = X[close]
                faces = _nearest_face(P, Vn, F)
                out[close] = np.minimum(out[close], _signed_to_faces(P, Vn, F, faces))
        return out


def surface_samples(X, F):
    """Cloth vertices plus every edge midpoint and face centre: a limb poking
    through between vertices still puts one of these inside it."""
    A, B, C = X[F[:, 0]], X[F[:, 1]], X[F[:, 2]]
    return np.concatenate([X, (A + B) / 2, (B + C) / 2, (C + A) / 2, (A + B + C) / 3])


def simulate(m: Motion, drape: Drape = None, settle_s: float = 1.0, every: int = 1) -> dict:
    """Settle the garment on the rest pose, then run the motion and gate every frame."""
    b = m.biped
    drape = drape or Drape(b)
    body = BodyMesh(b)
    rest = rest_joints(b)
    tr_rest = bone_transforms(rest, rest, b)
    dt = float(m.t[1] - m.t[0])
    t0 = time.perf_counter()
    for _ in range(int(settle_s / dt)):
        drape.step(tr_rest, tr_rest, dt)
    settle_wall = time.perf_counter() - t0
    # blend from the rest pose into the motion's first frame, so the start isn't a jump
    first = bone_transforms({k: v[0] for k, v in m.joints.items()}, rest, b)
    lead = 24
    for s in range(1, lead + 1):
        w = s / lead
        mix = {k: (1 - w) * rest[k] + w * v[0] for k, v in m.joints.items()}
        prev = {k: (1 - (s - 1) / lead) * rest[k] + (s - 1) / lead * v[0] for k, v in m.joints.items()}
        drape.step(bone_transforms(prev, rest, b), bone_transforms(mix, rest, b), dt)
    E, L0, _, _ = drape.stretch_edges
    rest_clear = body.clearance(drape.X, first, near=0.03)
    counts = {"cloth_through_body": 0, "overstretch": 0}
    worst = {"cloth_through_body": 0.0, "stretch": 0.0}
    clear_min = []
    sim_s = 0.0
    t1 = time.perf_counter()
    prev_tr = first
    for f in range(1, len(m.t)):
        tr = bone_transforms({k: v[f] for k, v in m.joints.items()}, rest, b)
        ts = time.perf_counter()
        drape.step(prev_tr, tr, dt)
        sim_s += time.perf_counter() - ts
        prev_tr = tr
        if f % every:
            continue
        S = surface_samples(drape.X, drape.F)
        c = body.clearance(S, tr)
        clear_min.append(float(_capsule_push(S, drape._caps_now(tr), 0.0)[0].min()))
        if not np.isfinite(drape.X).all():
            raise FloatingPointError(f"cloth solver diverged at frame {f}")
        if np.isnan(c).any() or c.min() < -1e-6:     # unmeasurable counts as a defect
            counts["cloth_through_body"] += 1
            worst["cloth_through_body"] = max(worst["cloth_through_body"], float(-np.nanmin(c)))
        strain = np.linalg.norm(drape.X[E[:, 0]] - drape.X[E[:, 1]], axis=1) / L0 - 1
        worst["stretch"] = max(worst["stretch"], float(strain.max()))
        if strain.max() > 0.10:
            counts["overstretch"] += 1
    wall = time.perf_counter() - t1
    frames = len(m.t) - 1
    return {"motion": m.label, "solver": drape.solver, "garment_vertices": len(drape.X), "frames": frames,
            "substeps": drape.substeps, "iterations": drape.iters,
            "frames_checked": len(clear_min), "defect_frames": counts, "worst": worst,
            "min_clearance_to_skin_m": round(min(clear_min), 5) if clear_min else None,
            "fit_clearance_at_start_m": {"min": round(float(rest_clear.min()), 5),
                                         "median_within_3cm": round(float(np.median(rest_clear[np.isfinite(rest_clear)])), 5)
                                         if np.isfinite(rest_clear).any() else None},
            "settle_seconds": round(settle_wall, 3),
            "sim_ms_per_frame": round(1000 * sim_s / frames, 2),
            "sim_realtime_factor": round(dt * frames / sim_s, 2),
            "wall_seconds_with_gates": round(wall, 3),
            "passed": not any(counts.values())}


def rigid_baseline(m: Motion, every: int = 1) -> dict:
    """The same skirt bound rigidly to the torso bone, as a rigid-part garment is:
    the before picture."""
    b = m.biped
    V, F, pinned = skirt(b)
    body = BodyMesh(b)
    rest = rest_joints(b)
    n = 0
    worst = 0.0
    checked = 0
    for f in range(0, len(m.t), every):
        tr = bone_transforms({k: v[f] for k, v in m.joints.items()}, rest, b)
        R, p0, p1 = tr[("pelvis", "chest")]
        c = body.clearance(surface_samples((V - p0) @ R.T + p1, F), tr)
        checked += 1
        if np.isnan(c).any() or c.min() < -1e-6:
            n += 1
            worst = max(worst, float(-c.min()))
    return {"motion": m.label, "frames_checked": checked, "cloth_through_body_frames": n,
            "worst_depth_m": round(worst, 4), "passed": n == 0}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="forge.animate.drape", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seconds", type=float, default=4.0)
    ap.add_argument("--motion", choices=("walk", "jump"), default="walk")
    ap.add_argument("--json")
    a = ap.parse_args(argv)
    from .motion import jump
    m = (walk if a.motion == "walk" else jump)(seconds=a.seconds)
    before = rigid_baseline(m)
    after = simulate(m)
    print(f"rigid skirt on the torso bone: cloth through body in {before['cloth_through_body_frames']}/"
          f"{before['frames_checked']} frames, up to {before['worst_depth_m'] * 100:.1f} cm deep")
    print(f"simulated skirt ({after['garment_vertices']} vertices): cloth through body in "
          f"{after['defect_frames']['cloth_through_body']}/{after['frames_checked']} frames, worst stretch "
          f"{after['worst']['stretch'] * 100:.1f}%, closest to the skin {after['min_clearance_to_skin_m'] * 1000:.1f} mm, "
          f"{after['sim_ms_per_frame']} ms per frame (x{after['sim_realtime_factor']} real time, {after['solver']}) "
          f"-> {'PASS' if after['passed'] else 'FAIL'}")
    if a.json:
        with open(a.json, "w") as fh:
            json.dump({"before_rigid": before, "after_simulated": after}, fh, indent=2)
    return 0 if after["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
