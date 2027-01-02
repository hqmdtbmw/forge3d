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


def facing_at(m: Motion, f: int) -> np.ndarray:
    """The direction the character faces at frame f (one vector, or one per frame)."""
    fc = np.asarray(m.facing, dtype=float)
    return fc[f] if fc.ndim == 2 else fc


def bone_transforms(joints_now: dict, rest: dict, b: Biped, facing=None) -> dict:
    """For each bone (parent, child): rotation R and the parent's position, rest -> now.
    A bone's twist is fixed by the direction the character faces now (the rest pose
    faces +x), so a character walking any way skins like one walking along +x."""
    ref_now = FORWARD if facing is None else np.asarray(facing, dtype=float)
    out = {}
    for parent, child, _ in b.bones():
        d0, d1 = rest[child] - rest[parent], joints_now[child] - joints_now[parent]
        if child.endswith("_toe"):       # a foot's twist follows its own heading on the floor, which
            h0, h1 = d0 * [1, 0, 1], d1 * [1, 0, 1]   # a planted foot keeps while the body turns
            r0 = _frame(d0, h0 if h0 @ h0 > 1e-12 else _bone_ref(parent))
            r1 = _frame(d1, h1 if h1 @ h1 > 1e-12 else ref_now)
        else:
            r0 = _frame(d0, _bone_ref(parent))
            r1 = _frame(d1, ref_now)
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


def deform(bound: list[BoundPart], joints_now: dict, b: Biped, facing=None) -> list[np.ndarray]:
    tr = bone_transforms(joints_now, rest_joints(b), b, facing)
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


def _carry(p: BoundPart, J, tr):
    """Where part p takes the rest-pose point J: by its bone, or, for a blended part,
    with the weights of its vertex nearest J (the same influences that move its mesh)."""
    if p.blend is None:
        R, p0, p1 = tr[p.bone]
        return R @ (J - p0) + p1
    bones, W = p.blend
    w = W[int(np.argmin(np.linalg.norm(p.vertices - J, axis=1)))]
    out = np.zeros(3)
    for k, bn in enumerate(bones):
        R, p0, p1 = tr[bn]
        out += w[k] * (R @ (J - p0) + p1)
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


def _closest_on_triangles(P, A, B, C):
    """Closest points on triangles (A, B, C) to points P, row by row (Ericson, RTCD 5.1.5)."""
    ab, ac, ap = B - A, C - A, P - A
    d1, d2 = np.sum(ab * ap, 1), np.sum(ac * ap, 1)
    bp = P - B
    d3, d4 = np.sum(ab * bp, 1), np.sum(ac * bp, 1)
    cp = P - C
    d5, d6 = np.sum(ab * cp, 1), np.sum(ac * cp, 1)
    va, vb, vc = d3 * d6 - d5 * d4, d5 * d2 - d1 * d6, d1 * d4 - d3 * d2
    denom = np.where(np.abs(va + vb + vc) > 1e-30, va + vb + vc, 1e-30)
    v, w = vb / denom, vc / denom
    out = A + ab * v[:, None] + ac * w[:, None]                          # inside the face
    def pick(mask, val):
        out[mask] = val[mask]
    with np.errstate(divide="ignore", invalid="ignore"):
        e_bc = (va <= 0) & (d4 - d3 >= 0) & (d5 - d6 >= 0)
        pick(e_bc, B + (C - B) * (((d4 - d3) / ((d4 - d3) + (d5 - d6))))[:, None])
        e_ac = (vb <= 0) & (d2 >= 0) & (d6 <= 0)
        pick(e_ac, A + ac * (d2 / (d2 - d6))[:, None])
        e_ab = (vc <= 0) & (d1 >= 0) & (d3 <= 0)
        pick(e_ab, A + ab * (d1 / (d1 - d3))[:, None])
    pick((d6 >= 0) & (d5 <= d6), C)
    pick((d3 >= 0) & (d4 <= d3), B)
    pick((d1 <= 0) & (d2 <= 0), A)
    return out


def _signed_to_faces(P, V, F, faces):
    """Signed distance from P to the given faces (row by row): + outside, - inside."""
    A, B, C = V[F[faces, 0]], V[F[faces, 1]], V[F[faces, 2]]
    q = _closest_on_triangles(P, A, B, C)
    n = np.cross(B - A, C - A)
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-30)
    d = np.linalg.norm(P - q, axis=1)
    return np.where(np.sum((P - q) * n, axis=1) >= 0, d, -d)


def _nearest_face(P, V, F, chunk=256):
    """Index of the face closest to each point (exact closest-point search)."""
    out = np.empty(len(P), dtype=np.int64)
    A, B, C = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    for i in range(0, len(P), chunk):
        p = P[i:i + chunk]
        k = len(p)
        q = _closest_on_triangles(np.repeat(p, len(F), 0), np.tile(A, (k, 1)), np.tile(B, (k, 1)), np.tile(C, (k, 1)))
        d = np.linalg.norm(np.repeat(p, len(F), 0) - q, axis=1).reshape(k, len(F))
        out[i:i + chunk] = d.argmin(axis=1)
    return out


def _nearest(a, b_, chunk=2048):
    idx = np.empty(len(a), dtype=np.int64)
    dist = np.empty(len(a))
    for i in range(0, len(a), chunk):
        d = np.linalg.norm(a[i:i + chunk, None, :] - b_[None, :, :], axis=2)
        idx[i:i + chunk] = d.argmin(axis=1)
        dist[i:i + chunk] = d.min(axis=1)
    return idx, dist


_DEPTH = {"pelvis": 0, "chest": 1, "l_hip": 1, "r_hip": 1, "l_knee": 2, "r_knee": 2, "l_ankle": 3, "r_ankle": 3}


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
        faces = _nearest_face(p.vertices, bound[k].vertices, bound[k].faces)
        rest_clear = _signed_to_faces(p.vertices, bound[k].vertices, bound[k].faces, faces)
        if (rest_clear < -1e-6).any():
            raise ValueError(f"garment {p.name} is already inside {bound[k].name} in the rest pose")
        pairs.append((gi, k, faces))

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
            # the joint two rigid parts turn about is the pivot of the one further down the
            # body (hip for torso and thigh, knee for thigh and shin): a point the two carry
            # identically however the lower part turns, sideways too
            di, dj = _DEPTH.get(bound[i].bone[0], 0), _DEPTH.get(bound[j].bone[0], 0)
            if di != dj:
                touching.append((i, j, rest[(bound[i] if di > dj else bound[j]).bone[0]]))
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
        Vs = deform(bound, now, b, facing_at(m, f))
        low = min(V[:, 1].min() for V in Vs) - m.ground_y
        if low < -1e-4:
            counts["ground_penetration"] += 1
            worst["ground_penetration"] = max(worst["ground_penetration"], -low)
        for gi, k, faces in pairs:
            clear = _signed_to_faces(Vs[gi], Vs[k], bound[k].faces, faces)
            if clear.min() < -1e-6:
                counts["cloth_through_body"] += 1
                worst["cloth_through_body"] = max(worst["cloth_through_body"], -clear.min())
        for k, V in enumerate(Vs):
            dv = abs(_volume(V, bound[k].faces) / vol0[k] - 1) if vol0[k] else 0.0
            if dv > 1e-3:
                counts["volume_change"] += 1
                worst["volume_change"] = max(worst["volume_change"], dv)
        if touching:
            tr = bone_transforms(now, rest, b, facing_at(m, f))
            for i, j, J in touching:
                gap = float(np.linalg.norm(_carry(bound[i], J, tr) - _carry(bound[j], J, tr)))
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
            F += [[p, q, p + nu], [q, q + nu, p + nu]]     # counter-clockwise from outside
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
