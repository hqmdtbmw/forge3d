"""Bind a character's own mesh to the skeleton so the walk and jump move it.

FORGE keeps a character as separate named parts (body parts, garments,
accessories), so binding is per part: each part follows the bone it belongs
to, found automatically as the bone nearest the part's centre in the rest
pose. A garment follows the same bone as the body part it covers, so it moves
with the body instead of through it. Rigid per-part binding keeps every
length, angle and volume exactly, which is what makes a zero-defect gate on
the surface possible; smooth blended skinning for single-surface meshes is the
next step and will be held to the same gate.

Surface defects checked every frame:
- ground penetration: a vertex below the floor
- cloth through body: a garment vertex ends up inside the body part it covers
  (signed clearance to the nearest body vertex along its normal goes negative)
- volume change: a part's volume changes by more than 0.1%
- torn joint: two parts that meet at a joint in the rest pose pull apart there by more than 2 mm
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .motion import Motion
from .skeleton import FORWARD, LEFT, UP, Biped


def rest_joints(b: Biped) -> dict:
    pelvis = np.array([0.0, b.ankle_height + b.leg, 0.0])
    j = {"pelvis": pelvis, "chest": pelvis + b.spine * UP}
    j["head"] = j["chest"] + b.neck_head * UP
    for s, side in (("l", 1.0), ("r", -1.0)):
        hip = pelvis + side * b.hip_half_width * LEFT
        knee = hip - b.thigh * UP
        ankle = knee - b.shin * UP
        j[f"{s}_hip"], j[f"{s}_knee"], j[f"{s}_ankle"] = hip, knee, ankle
        j[f"{s}_toe"] = ankle + np.array([0.75 * b.foot, -b.ankle_height, 0.0])
    return j


def _frame(d, ref):
    """Orthonormal frame with first axis along d and second toward ref."""
    x = d / np.linalg.norm(d)
    a = ref - (ref @ x) * x
    if np.linalg.norm(a) < 1e-9:
        a = UP - (UP @ x) * x
        if np.linalg.norm(a) < 1e-9:
            a = LEFT - (LEFT @ x) * x
    a /= np.linalg.norm(a)
    return np.stack([x, a, np.cross(x, a)], axis=1)


def _bone_ref(parent: str):
    # the reference that fixes a bone's twist: legs and feet use the facing
    # direction; the spine and neck use the facing direction as well
    return FORWARD


def bone_transforms(joints_now: dict, rest: dict, b: Biped) -> dict:
    """For each bone (parent, child): rotation R and the parent's position, rest -> now."""
    out = {}
    for parent, child, _ in b.bones():
        r0 = _frame(rest[child] - rest[parent], _bone_ref(parent))
        r1 = _frame(joints_now[child] - joints_now[parent], _bone_ref(parent))
        out[(parent, child)] = (r1 @ r0.T, rest[parent], joints_now[parent])
    return out


def _seg_dist(p, a, c):
    ab = c - a
    t = np.clip(((p - a) @ ab) / (ab @ ab), 0, 1)
    return np.linalg.norm(p - (a + np.outer(t, ab) if p.ndim == 2 else a + t * ab), axis=-1)


@dataclass
class BoundPart:
    name: str
    vertices: np.ndarray      # rest pose
    faces: np.ndarray
    bone: tuple
    garment: bool
    # optional smooth (linear-blend) skinning: bones and per-vertex weights (N, len(bones));
    # None means the whole part follows `bone` rigidly
    blend: tuple | None = None


def bind(parts, b: Biped, garments=None) -> list[BoundPart]:
    """parts: [(name, V, F)] in the rest pose (standing, facing +X, feet on y = 0).
    garments: names of parts that are clothing (default: any part not named body_*)."""
    rest = rest_joints(b)
    bones = [(p, c) for p, c, _ in b.bones()]
    out = []
    for name, V, F in parts:
        V = np.asarray(V, dtype=np.float64)
        centre = V.mean(axis=0)
        d = [float(_seg_dist(centre, rest[p], rest[c])) for p, c in bones]
        g = (name in garments) if garments is not None else not name.startswith("body_")
        out.append(BoundPart(name, V, np.asarray(F, dtype=np.int64), bones[int(np.argmin(d))], g))
    return out


def deform(bound: list[BoundPart], joints_now: dict, b: Biped) -> list[np.ndarray]:
    tr = bone_transforms(joints_now, rest_joints(b), b)
    out = []
    for p in bound:
        if p.blend is None:
            R, p0, p1 = tr[p.bone]
            out.append((p.vertices - p0) @ R.T + p1)
        else:
            bones, W = p.blend
            V = np.zeros_like(p.vertices)
            for k, bn in enumerate(bones):
                R, p0, p1 = tr[bn]
                V += W[:, k:k + 1] * ((p.vertices - p0) @ R.T + p1)
            out.append(V)
    return out


def _volume(V, F):
    a, c, d = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    return float(np.sum(np.einsum("ij,ij->i", a, np.cross(c, d))) / 6.0)


def _vertex_normals(V, F):
    n = np.zeros_like(V)
    fn = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
    for k in range(3):
        np.add.at(n, F[:, k], fn)
    return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)


def _nearest(a, b_, chunk=2048):
    idx = np.empty(len(a), dtype=np.int64)
    dist = np.empty(len(a))
    for i in range(0, len(a), chunk):
        d = np.linalg.norm(a[i:i + chunk, None, :] - b_[None, :, :], axis=2)
        idx[i:i + chunk] = d.argmin(axis=1)
        dist[i:i + chunk] = d.min(axis=1)
    return idx, dist


def surface_report(bound: list[BoundPart], m: Motion, every: int = 1) -> dict:
    """Run the motion on the bound mesh and count surface defects."""
    b = m.biped
    body = [k for k, p in enumerate(bound) if not p.garment]
    # pairs fixed in the rest pose: each garment vertex and its nearest vertex on the body
    # part it covers, chosen by geometry (the part the garment sits closest to), never by
    # which bone it was bound to, so a garment bound to the wrong bone is caught
    pairs = []
    for gi, p in enumerate(bound):
        if not p.garment or not body:
            continue
        k = min(body, key=lambda q: np.median(_nearest(p.vertices[::4], bound[q].vertices)[1]))
        idx, _ = _nearest(p.vertices, bound[k].vertices)
        nb = _vertex_normals(bound[k].vertices, bound[k].faces)[idx]
        rest_clear = np.sum((p.vertices - bound[k].vertices[idx]) * nb, axis=1)
        if (rest_clear < -1e-6).any():
            raise ValueError(f"garment {p.name} is already inside {bound[k].name} in the rest pose")
        pairs.append((gi, np.full(len(idx), k), idx))
    # parts that touch in the rest pose share a joint: the bone end of one that lies
    # closest to the other's bone. Each part carries that point along with it; if the
    # two copies drift apart, the joint has torn open.
    rest = rest_joints(b)
    touching = []
    for i in range(len(bound)):
        for j in range(i + 1, len(bound)):
            if bound[i].garment or bound[j].garment or bound[i].bone == bound[j].bone:
                continue
            _, d = _nearest(bound[i].vertices[::3], bound[j].vertices[::3])
            if d.min() >= 0.01:
                continue
            ends = [rest[n] for n in bound[i].bone + bound[j].bone]
            dist = [max(_seg_dist(e, *[rest[n] for n in bound[i].bone]),
                        _seg_dist(e, *[rest[n] for n in bound[j].bone])) for e in ends]
            touching.append((i, j, ends[int(np.argmin(dist))]))
    vol0 = [0.0 if p.garment else _volume(p.vertices, p.faces) for p in bound]   # garments are open shells
    counts = {"ground_penetration": 0, "cloth_through_body": 0, "volume_change": 0, "torn_joint": 0}
    worst = {k: 0.0 for k in counts}
    frames = range(0, len(m.t), every)
    for f in frames:
        now = {k: v[f] for k, v in m.joints.items()}
        Vs = deform(bound, now, b)
        low = min(V[:, 1].min() for V in Vs) - m.ground_y
        if low < -1e-4:
            counts["ground_penetration"] += 1
            worst["ground_penetration"] = max(worst["ground_penetration"], -low)
        for gi, owners, locs in pairs:
            g = Vs[gi]
            clear = np.empty(len(g))
            for k in set(owners.tolist()):
                sel = owners == k
                nb = _vertex_normals(Vs[k], bound[k].faces)[locs[sel]]
                clear[sel] = np.sum((g[sel] - Vs[k][locs[sel]]) * nb, axis=1)
            if clear.min() < -1e-6:
                counts["cloth_through_body"] += 1
                worst["cloth_through_body"] = max(worst["cloth_through_body"], -clear.min())
        for k, V in enumerate(Vs):
            dv = abs(_volume(V, bound[k].faces) / vol0[k] - 1) if vol0[k] else 0.0
            if dv > 1e-3:
                counts["volume_change"] += 1
                worst["volume_change"] = max(worst["volume_change"], dv)
        if touching:
            tr = bone_transforms(now, rest, b)
            for i, j, J in touching:
                Ri, pi0, pi1 = tr[bound[i].bone]
                Rj, pj0, pj1 = tr[bound[j].bone]
                gap = float(np.linalg.norm((Ri @ (J - pi0) + pi1) - (Rj @ (J - pj0) + pj1)))
                if gap > 0.002:
                    counts["torn_joint"] += 1
                    worst["torn_joint"] = max(worst["torn_joint"], gap)
    return {"motion": m.label, "frames_checked": len(frames), "parts": {p.name: "-".join(p.bone) for p in bound},
            "defect_frames": counts, "worst": worst, "passed": not any(counts.values())}


# --- a character to bind: the engine's mannequin -----------------------------

def _capsule(a, c, r0, r1, nu=24, nv=8, ns=12):
    """Closed tapered capsule from a (radius r0) to c (radius r1), with ns rings along the side."""
    a, c = np.asarray(a, float), np.asarray(c, float)
    ax = c - a
    L = np.linalg.norm(ax)
    x = ax / L
    ref = FORWARD if abs(x @ FORWARD) < 0.9 else UP
    y = np.cross(x, ref); y /= np.linalg.norm(y)
    z = np.cross(x, y)
    rings = []
    for i in range(nv + 1):                       # cap at a
        th = np.pi / 2 * (1 - i / nv)
        rings.append((a - x * r0 * np.sin(th), r0 * np.cos(th)))
    for i in range(1, ns):                        # side
        u = i / ns
        rings.append((a + ax * u, r0 + (r1 - r0) * u))
    for i in range(nv + 1):                       # cap at c
        th = np.pi / 2 * i / nv
        rings.append((c + x * r1 * np.sin(th), r1 * np.cos(th)))
    ph = np.arange(nu) / nu * 2 * np.pi
    V = []
    for ctr, rad in rings:
        V += list(ctr + rad * (np.outer(np.cos(ph), y) + np.outer(np.sin(ph), z)))
    V = np.array(V)
    F = []
    nr = len(rings)
    for i in range(nr - 1):
        for k in range(nu):
            p, q = i * nu + k, i * nu + (k + 1) % nu
            F += [[p, q, p + nu], [q, q + nu, p + nu]]     # counter-clockwise from outside
    return V, np.array(F)


def _tube(a, c, r0, r1, nu=32, nv=12):
    """Open tapered tube (a garment: no caps)."""
    a, c = np.asarray(a, float), np.asarray(c, float)
    x = (c - a) / np.linalg.norm(c - a)
    ref = FORWARD if abs(x @ FORWARD) < 0.9 else UP
    y = np.cross(x, ref); y /= np.linalg.norm(y)
    z = np.cross(x, y)
    ph = np.arange(nu) / nu * 2 * np.pi
    V = np.concatenate([a + (c - a) * (i / nv) + (r0 + (r1 - r0) * i / nv) *
                        (np.outer(np.cos(ph), y) + np.outer(np.sin(ph), z)) for i in range(nv + 1)])
    F = []
    for i in range(nv):
        for k in range(nu):
            p, q = i * nu + k, i * nu + (k + 1) % nu
            F += [[p, p + nu, q], [q, p + nu, q + nu]]
    return V, np.array(F)


def mannequin(b: Biped = None, shirt: bool = True):
    """A separate-part character sized from the biped, in the rest pose, with an
    optional shirt over the torso. Parts meet at the joints."""
    b = b or Biped()
    j = rest_joints(b)
    H = b.height
    parts = [("body_torso", *_capsule(j["pelvis"], j["chest"], 0.085 * H, 0.1 * H)),
             ("body_head", *_capsule(j["chest"] + 0.06 * H * UP, j["head"], 0.03 * H, 0.065 * H))]
    for s in ("l", "r"):
        parts += [(f"body_{s}_thigh", *_capsule(j[f"{s}_hip"], j[f"{s}_knee"], 0.045 * H, 0.035 * H)),
                  (f"body_{s}_shin", *_capsule(j[f"{s}_knee"], j[f"{s}_ankle"], 0.034 * H, 0.025 * H)),
                  # the sole rests exactly on the floor: capsule axis one radius above it
                  (f"body_{s}_foot", *_capsule(np.array([j[f"{s}_ankle"][0], 0.02 * H, j[f"{s}_ankle"][2]]),
                                               np.array([j[f"{s}_toe"][0], 0.02 * H, j[f"{s}_toe"][2]]),
                                               0.02 * H, 0.02 * H))]
    if shirt:
        lo, hi = 0.08 / 0.3, 0.95
        r_lo, r_hi = 0.085 + 0.015 * lo, 0.085 + 0.015 * hi          # torso radius (/H) at the shirt's ends
        parts.append(("shirt", *_tube(j["pelvis"] + lo * b.spine * UP, j["pelvis"] + hi * b.spine * UP,
                                      (r_lo + 0.008) * H, (r_hi + 0.008) * H)))
    return parts
