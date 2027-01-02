"""Walking along a curved path, with planted feet that never slide.

A typical pipeline makes a character follow a path by turning and moving its
root: the straight walk is carried along the curve, and every planted foot is
dragged sideways with it (foot skate). Here each footstep is planted where the
path puts it, with the foot turned to the path's direction at that moment, and
held there for its whole stance; the pelvis follows the curve at constant
speed and the facing follows the curve's direction. Knees come from the same
analytic IK as the straight walk, bent toward the current facing.

    python -m forge.animate.path --json results.json
"""

from __future__ import annotations

import argparse
import json
import sys

import numpy as np

from .defects import detect
from .motion import Motion, _minjerk, walk
from .skeleton import UP, Biped, two_bone_ik


class Path:
    """A curve on the floor (x, z), walked by arc length; straight beyond its ends."""

    def __init__(self, xz):
        xz = np.asarray(xz, dtype=float)
        seg = np.linalg.norm(np.diff(xz, axis=0), axis=1)
        keep = np.concatenate([[True], seg > 1e-12])
        self.xz = xz[keep]
        self.s = np.concatenate([[0.0], np.cumsum(seg[seg > 1e-12])])
        self.length = float(self.s[-1])
        d = np.gradient(self.xz, self.s, axis=0)
        self.yaw = np.unwrap(np.arctan2(-d[:, 1], d[:, 0]))   # about +y; 0 faces +x

    def at(self, s):
        """Position (…, 2) and heading (…) at arc length s."""
        s = np.asarray(s, dtype=float)
        x = np.interp(s, self.s, self.xz[:, 0])
        z = np.interp(s, self.s, self.xz[:, 1])
        yaw = np.interp(s, self.s, self.yaw)
        for end, k in ((s < 0, 0), (s > self.length, -1)):       # straight on past either end
            if np.any(end):
                ds = np.where(end, s - self.s[k], 0.0)
                x = x + np.where(end, ds * np.cos(self.yaw[k]), 0.0)
                z = z + np.where(end, -ds * np.sin(self.yaw[k]), 0.0)
        return np.stack([x, z], axis=-1), yaw


def circle(radius: float, turns: float = 1.0, n: int = 2000) -> Path:
    a = np.linspace(0, 2 * np.pi * turns, n)
    return Path(np.stack([radius * np.sin(a), radius * (np.cos(a) - 1)], 1))   # starts at 0 facing +x, turns right


def s_curve(amplitude: float = 1.5, wavelength: float = 8.0, length: float = 16.0, n: int = 2000) -> Path:
    x = np.linspace(0, length, n)
    return Path(np.stack([x, amplitude * np.sin(2 * np.pi * x / wavelength)], 1))


def _rot(yaw):
    """(…, 3, 3) yaw about +y: local +x -> (cos, 0, -sin)."""
    c, s = np.cos(yaw), np.sin(yaw)
    R = np.zeros(np.shape(yaw) + (3, 3))
    R[..., 0, 0], R[..., 0, 2], R[..., 1, 1], R[..., 2, 0], R[..., 2, 2] = c, s, 1, -s, c
    return R


def walk_path(b: Biped, path: Path, speed: float = 1.3, step: float = 0.65, seconds: float = None,
              fps: float = 120.0, stance: float = 0.6, clearance: float = 0.06, bob: float = 0.015) -> Motion:
    """The straight walk's timing and feet, laid along a curve."""
    seconds = path.length / speed if seconds is None else seconds
    T = step / speed
    t = np.arange(0.0, seconds + 1e-9, 1.0 / fps)
    stance_half = stance * T
    pel_xz, yaw = path.at(speed * t)
    left = np.stack([np.sin(yaw), 0 * yaw, np.cos(yaw)], 1)      # the character's +z
    facing = np.stack([np.cos(yaw), 0 * yaw, -np.sin(yaw)], 1)
    ankles, foot_yaw = {}, {}
    for s_, side, off in (("l", 1.0, 0.0), ("r", -1.0, 1.0)):
        mids = np.array([(2 * k + off) * T for k in range(-2, int(np.ceil(seconds / (2 * T))) + 2)])
        pxz, pyaw = path.at(speed * mids)
        plant = pxz + side * b.hip_half_width * np.stack([np.sin(pyaw), np.cos(pyaw)], 1)
        a = np.zeros((len(t), 3))
        a[:, 1] = b.ankle_height
        fy = np.zeros(len(t))
        for k in range(len(mids) - 1):
            m0, m1 = mids[k], mids[k + 1]
            st = (t >= m0 - stance_half) & (t <= m0 + stance_half)
            a[st][:, [0, 2]] = 0
            a[np.ix_(st, [0, 2])] = plant[k]
            fy[st] = pyaw[k]
            sw0, sw1 = m0 + stance_half, m1 - stance_half
            sw = (t > sw0) & (t < sw1)
            u = (t[sw] - sw0) / (sw1 - sw0)
            g = _minjerk((u - 0.12) / 0.76)[:, None]      # lift first, travel, set down vertically
            a[np.ix_(sw, [0, 2])] = plant[k] + (plant[k + 1] - plant[k]) * g
            fy[sw] = pyaw[k] + (pyaw[k + 1] - pyaw[k]) * g[:, 0]
            a[sw, 1] = b.ankle_height + clearance * np.sin(np.pi * u) ** 2
        ankles[s_], foot_yaw[s_] = a, fy
    # pelvis height: low enough that every planted foot stays within reach of its hip
    dmax = 0.0
    for s_, side in (("l", 1.0), ("r", -1.0)):
        hip_xz = pel_xz + side * b.hip_half_width * left[:, [0, 2]]
        dmax = max(dmax, float(np.linalg.norm(hip_xz - ankles[s_][:, [0, 2]], axis=1).max()))
    if dmax >= 0.985 * b.leg:
        raise ValueError(f"path too sharp for this stride: a foot lands {dmax:.2f} m from its hip")
    low = b.ankle_height + np.sqrt((0.985 * b.leg) ** 2 - dmax ** 2)
    pelvis = np.column_stack([pel_xz[:, 0], low + bob * (1 + np.cos(2 * np.pi * t / T)) / 2, pel_xz[:, 1]])
    j = {"pelvis": pelvis, "chest": pelvis + b.spine * UP}
    j["head"] = j["chest"] + b.neck_head * UP
    toe_off = np.array([0.75 * b.foot, -b.ankle_height, 0.0])
    for s_, side in (("l", 1.0), ("r", -1.0)):
        hip = pelvis + side * b.hip_half_width * left
        knee, ankle, clamped = two_bone_ik(hip, ankles[s_], b.thigh, b.shin, facing)
        if clamped.any():
            raise ValueError("a foot is out of reach")
        j[f"{s_}_hip"], j[f"{s_}_knee"], j[f"{s_}_ankle"] = hip, knee, ankle
        j[f"{s_}_toe"] = ankle + _rot(foot_yaw[s_]) @ toe_off
    return Motion(t, j, b, label="path walk", facing=facing)


def root_following(b: Biped, path: Path, speed: float = 1.3, step: float = 0.65, seconds: float = None,
                   fps: float = 120.0) -> Motion:
    """Baseline: the straight walk carried along the curve by turning and moving its root."""
    seconds = path.length / speed if seconds is None else seconds
    m = walk(b, speed=speed, step=step, seconds=seconds, fps=fps)
    pel = m.joints["pelvis"]
    xz, yaw = path.at(pel[:, 0])
    R = _rot(yaw)
    j = {}
    for k, v in m.joints.items():
        rel = v - pel * np.array([1.0, 0.0, 1.0])               # relative to the root on the floor
        w = np.einsum("nij,nj->ni", R, rel)
        w[:, 0] += xz[:, 0]
        w[:, 2] += xz[:, 1]
        j[k] = w
    facing = np.stack([np.cos(yaw), 0 * yaw, -np.sin(yaw)], 1)
    return Motion(m.t, j, b, label="root-following walk", facing=facing)


def summary(m: Motion) -> dict:
    ds = detect(m)
    kinds = {}
    for d in ds:
        k = kinds.setdefault(d.kind, {"frames": 0, "worst": 0.0})
        k["frames"] += d.frames
        k["worst"] = max(k["worst"], d.worst)
    toe = {s: m.joints[f"{s}_toe"] for s in "lr"}
    return {"defects": {k: {"frames": v["frames"], "worst": round(v["worst"], 4)} for k, v in kinds.items()},
            "passed": not ds}


def benchmark() -> list[dict]:
    from .skin import bind, mannequin, surface_report
    b = Biped()
    bound = bind(mannequin(b), b)
    rows = []
    for name, p in (("circle r=3 m", circle(3.0, 0.5)), ("circle r=1.5 m", circle(1.5, 0.5)),
                    ("S-curve", s_curve())):
        row = {"path": name, "length_m": round(p.length, 2)}
        for label, fn in (("before_root_following", root_following), ("after_planted_steps", walk_path)):
            m = fn(b, p)
            row[label] = {**summary(m), "surface": surface_report(bound, m, every=6)["defect_frames"]}
        rows.append(row)
    return rows


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--json")
    a = ap.parse_args(argv)
    rows = benchmark()
    for r in rows:
        bf, af = r["before_root_following"], r["after_planted_steps"]
        fs = lambda x: x["defects"].get("foot_slide", {"frames": 0, "worst": 0})
        print(f"{r['path']:<15} before: foot slide {fs(bf)['frames']} frames (up to {fs(bf)['worst']} m/s), "
              f"{'PASS' if bf['passed'] else 'FAIL'} | after: foot slide {fs(af)['frames']}, "
              f"{'PASS' if af['passed'] else 'FAIL ' + str(af['defects'])}, surface {af['surface']}")
    if a.json:
        with open(a.json, "w") as fh:
            json.dump(rows, fh, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
