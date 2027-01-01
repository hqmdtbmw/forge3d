"""Reference-free animation defect detectors for any sampled skeleton motion.

Each detector returns Defect records; a clean motion returns none. The
thresholds are set well below what a viewer notices and well above float
round-off, and the baselines in forge.animate.motion show each one firing.

| defect | rule |
|---|---|
| foot_slide | a foot joint touching the ground moves sideways faster than 1 cm/s |
| ground_penetration | any joint goes below the floor (by more than 0.1 mm) |
| bone_stretch | a bone's length changes by more than 0.1% |
| backward_knee | a knee bends backward relative to the facing direction |
| floating | nothing touches the ground, yet the body doesn't fall at g |
| ground_pulls | the body accelerates down faster than g while standing (the ground can only push) |
| pop | a joint moves faster than 12 m/s (a teleport, not motion) |
| invalid samples | any non-finite time or joint position (never counted as clean) |
| jitter | a nearly still joint keeps reversing direction (3+ reversals within 0.1 s, each over 0.1 mm) |
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .motion import G, Motion


@dataclass
class Defect:
    kind: str
    joint: str
    frames: int
    worst: float
    detail: str


def _vel(x, t):
    return np.gradient(x, t, axis=0)


def _contact(m: Motion, name: str, eps: float = 1e-3):
    return m.joints[name][:, 1] <= m.ground_y + m.biped.radius(name) + eps


def detect(m: Motion) -> list[Defect]:
    out = []
    t, b = m.t, m.biped
    # invalid samples are a defect, never a pass: NaN compares false against every threshold
    bad_t = ~np.isfinite(t)
    if bad_t.any() or len(t) < 5 or np.any(np.diff(t[np.isfinite(t)]) <= 0):
        return [Defect("invalid_samples", "time", int(bad_t.sum()) or len(t), float("nan"),
                       "time stamps must be finite, increasing, and at least 5")]
    for name, x in m.joints.items():
        bad = ~np.isfinite(x).all(axis=1)
        if bad.any():
            out.append(Defect("invalid_samples", name, int(bad.sum()), float("nan"), "non-finite joint position"))
    if out:
        return out
    dt = float(np.median(np.diff(t)))
    add = lambda kind, joint, mask, worst, detail: out.append(
        Defect(kind, joint, int(np.sum(mask)), float(worst), detail)) if np.any(mask) else None

    for name in b.contacts:
        x = m.joints[name]
        c = _contact(m, name)
        # frame-to-frame sideways motion of a touching foot (forward differences,
        # only where the foot touches at both ends)
        both = c[1:] & c[:-1]
        sp = np.linalg.norm(np.diff(x[:, [0, 2]], axis=0), axis=1) / dt
        bad = both & (sp > 0.01)
        add("foot_slide", name, bad, sp[bad].max() if bad.any() else 0, "touching foot slides")

    for name, x in m.joints.items():
        depth = (m.ground_y + b.radius(name)) - x[:, 1]
        bad = depth > 1e-4
        add("ground_penetration", name, bad, depth.max(), "below the floor")
        sp = np.linalg.norm(_vel(x, t), axis=1)
        bad = sp > 12.0
        add("pop", name, bad, sp.max(), "moves faster than a body can")
        # jitter: a nearly still joint whose velocity keeps reversing (3+ reversals in
        # 0.1 s, each swing over 0.1 mm); starting or stopping a motion is not jitter
        v = _vel(x, t)
        win = max(3, int(round(0.1 / dt)))
        flags = np.zeros(len(t), dtype=bool)
        for ax in range(3):
            step = np.diff(x[:, ax])
            sgn = np.sign(np.where(np.abs(step) > 1e-4, step, 0))
            nz = np.flatnonzero(sgn)
            if len(nz) < 4:
                continue
            rev = nz[1:][sgn[nz[1:]] != sgn[nz[:-1]]]
            for i in range(len(rev) - 2):
                if rev[i + 2] - rev[i] <= win and sp[rev[i]:rev[i + 2] + 1].max() < 0.05:
                    flags[rev[i]:rev[i + 2] + 1] = True
        add("jitter", name, flags, np.abs(v[flags]).max() if flags.any() else 0, "shakes while nearly still")

    for parent, child, rest_len in b.bones():
        length = np.linalg.norm(m.joints[child] - m.joints[parent], axis=1)
        err = np.abs(length / rest_len - 1)
        add("bone_stretch", f"{parent}->{child}", err > 1e-3, err.max(), "bone length changes")

    for s in ("l", "r"):
        hip, knee, ankle = m.joints[f"{s}_hip"], m.joints[f"{s}_knee"], m.joints[f"{s}_ankle"]
        u = ankle - hip
        u /= np.maximum(np.linalg.norm(u, axis=1, keepdims=True), 1e-12)
        k = knee - hip
        perp = k - np.sum(k * u, axis=1, keepdims=True) * u     # knee's offset from the hip-ankle line
        fwd = np.sum(perp * m.facing, axis=1)
        add("backward_knee", f"{s}_knee", fwd < -1e-6, -fwd.min(), "knee bends backward")

    # whole-body dynamics from the pelvis (the centre-of-mass proxy in this v0)
    p = m.joints["pelvis"]
    acc = np.gradient(_vel(p, t), t, axis=0)
    touching = np.zeros(len(t), dtype=bool)
    for name in b.contacts:
        touching |= _contact(m, name)
    # judge only frames whose two neighbours on each side are in the same state (the
    # acceleration estimate spans 5 frames), so it never straddles a take-off or landing
    def steady(state):
        s = state.copy()
        for k in (1, 2):
            s[k:] &= state[:-k]
            s[:-k] &= state[k:]
        s[:2] = False      # the clip's first and last two frames lack neighbours on one side,
        s[-2:] = False     # where the acceleration estimate is biased
        return s
    air3, gnd3 = steady(~touching), steady(touching)
    free = np.linalg.norm(acc - np.array([0.0, -G, 0.0]), axis=1)
    add("floating", "pelvis", air3 & (free > 0.5), free[air3].max() if air3.any() else 0,
        "in the air but not falling at g")
    pull = -(acc[:, 1] + G)
    add("ground_pulls", "pelvis", gnd3 & (pull > 0.5), pull[gnd3].max() if gnd3.any() else 0,
        "accelerates down faster than g while standing")
    return out


def report(m: Motion) -> dict:
    ds = detect(m)
    kinds = {}
    for d in ds:
        kinds.setdefault(d.kind, 0)
        kinds[d.kind] += d.frames
    return {"motion": m.label, "frames": len(m.t), "seconds": round(float(m.t[-1] - m.t[0]), 3),
            "defects": len(ds), "defect_frames_by_kind": kinds,
            "details": [d.__dict__ for d in ds], "passed": not ds}
