"""Many characters in one scene: each keeps its identity and history, and no two
bodies ever touch.

Every character is a persistent record (a stable id, its own body proportions,
its lane across the scene, its speed and when it reaches its lane's start)
plus the engine's own walk for that body. Nothing is baked per frame: a pose
at any time is evaluated from the record, so any character can be queried,
replayed or taken out on its own, and the same scene always gives the same
poses.

Bodies are kept apart by planning, not by pushing them at run time (which
would make feet slide): characters are planned in id order, and each one
reaches its lane later by the least delay that keeps its body clear of every
character already planned, for the whole clip. The walk itself is untouched,
so every character keeps a walk with no foot slide or other defect.

Clearance test: each character's body, over its whole gait cycle, stays inside
a vertical cylinder around its pelvis (radius measured from its own capsules,
so it is conservative), and pelvises move in straight lines at constant speed,
so the closest approach of two cylinders over the clip is exact and analytic.
The check after planning uses the body capsules themselves.

    python -m forge.animate.crowd --json results.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from dataclasses import dataclass, field

import numpy as np

from .autorig import variant
from .defects import detect
from .motion import Motion, walk
from .skeleton import Biped

JOINTS = ("pelvis", "chest", "head", "l_hip", "l_knee", "l_ankle", "l_toe", "r_hip", "r_knee", "r_ankle", "r_toe")
_J = {n: k for k, n in enumerate(JOINTS)}
MARGIN = 0.02          # metres of air kept between two bodies' cylinders


@dataclass
class Character:
    """The persistent record of one character. Its pose at any time follows from
    these fields alone."""
    id: str
    body: Biped
    origin: np.ndarray          # where its pelvis crosses the lane start (x, z), at time `delay`
    heading: float              # radians about +y; 0 faces +x
    speed: float
    step: float
    delay: float = 0.0          # when it reaches `origin` (it is walking before and after)
    history: list = field(default_factory=list)   # decisions taken about it, in order

    @property
    def direction(self):
        return np.array([np.cos(self.heading), -np.sin(self.heading)])   # yaw about +y maps +x to (cos, -sin) in (x, z)


class Cycle:
    """One gait cycle of a character's own walk, joints relative to its pelvis
    track, in its own frame. The walk is periodic: joints(t + P) = joints(t) +
    speed * P along +x, so a cycle and the pelvis line give every frame."""

    def __init__(self, c: Character, fps: float):
        self.fps = fps
        self.n = int(round(2 * c.step / c.speed * fps))          # frames per cycle (step chosen so this is whole)
        warm = 2 * self.n
        m = walk(c.body, speed=c.speed, step=c.step, seconds=(warm + self.n) / fps, fps=fps)
        J = np.stack([m.joints[k] for k in JOINTS], axis=1)       # (frames, joints, 3)
        t = m.t[warm:warm + self.n]
        self.local = J[warm:warm + self.n] - np.stack([c.speed * t, 0 * t, 0 * t], 1)[:, None, :]
        self.radius = self._reach(c.body)

    def _reach(self, b: Biped) -> float:
        """Farthest any body capsule gets from the pelvis line, horizontally, over the cycle."""
        caps = _capsules_local(self.local, b)                     # (frames, caps, 2 ends, 3), radii
        ends, rad = caps
        p = self.local[:, _J["pelvis"]][:, None, None, :]
        d = np.linalg.norm((ends - p)[..., [0, 2]], axis=-1).max(axis=2)   # (frames, caps)
        return float((d + rad[None, :]).max())


def _capsules_local(J, b: Biped):
    """The mannequin's capsules (as skin.body_capsules) placed on joints J (..., joints, 3).
    The walk keeps the spine upright and the foot level, so the head and foot capsules
    move with the chest and the ankle by translation only. Returns ends (..., 7, 2, 3)
    and each capsule's larger radius (conservative)."""
    H = b.height
    up = np.array([0.0, 1.0, 0.0])
    g = lambda n: J[..., _J[n], :]
    ends = [(g("pelvis"), g("chest")), (g("chest") + 0.06 * H * up, g("head"))]
    rad = [0.1 * H, 0.065 * H]
    for s in ("l", "r"):
        lift = (0.02 * H - b.ankle_height) * up
        ends += [(g(f"{s}_hip"), g(f"{s}_knee")), (g(f"{s}_knee"), g(f"{s}_ankle")),
                 (g(f"{s}_ankle") + lift, g(f"{s}_toe") + 0.02 * H * up)]
        rad += [0.045 * H, 0.034 * H, 0.02 * H]
    return np.stack([np.stack(e, axis=-2) for e in ends], axis=-3), np.array(rad)


class Crowd:
    def __init__(self, characters: list[Character], seconds: float = 10.0, fps: float = 120.0):
        self.chars = characters
        self.seconds, self.fps = seconds, fps
        self.frames = int(round(seconds * fps)) + 1
        self.cycles = [Cycle(c, fps) for c in characters]
        self._pack()

    def _pack(self):
        n = max(cy.n for cy in self.cycles)
        self._cyc_n = np.array([cy.n for cy in self.cycles])
        self._cyc = np.zeros((len(self.chars), n, len(JOINTS), 3))
        for i, cy in enumerate(self.cycles):
            self._cyc[i, :cy.n] = cy.local
        self._radius = np.array([cy.radius for cy in self.cycles])
        self._refresh()

    def _refresh(self):
        c = self.chars
        self._origin = np.array([ch.origin for ch in c])
        self._dir = np.array([ch.direction for ch in c])
        self._speed = np.array([ch.speed for ch in c])
        self._delay_f = np.array([int(round(ch.delay * self.fps)) for ch in c])
        cs, sn = np.cos([ch.heading for ch in c]), np.sin([ch.heading for ch in c])
        # yaw about +y: x' = cos x + sin z, z' = -sin x + cos z
        self._rot = np.zeros((len(c), 3, 3))
        self._rot[:, 0, 0], self._rot[:, 0, 2], self._rot[:, 1, 1] = cs, sn, 1
        self._rot[:, 2, 0], self._rot[:, 2, 2] = -sn, cs

    # ---- evaluation: every pose comes from the records -------------------------------------
    def pose(self, frame: int, idx=None) -> np.ndarray:
        """Joints of the chosen characters (all by default) at one frame: (n, joints, 3)."""
        idx = np.arange(len(self.chars)) if idx is None else np.asarray(idx)
        k = frame - self._delay_f[idx]                             # frames since it reached its origin
        phase = np.mod(k, self._cyc_n[idx])
        local = self._cyc[idx, phase].copy()                       # (n, joints, 3)
        local[..., 0] += (self._speed[idx] * (k / self.fps))[:, None]
        w = np.einsum("nij,nkj->nki", self._rot[idx], local)
        w[..., 0] += self._origin[idx, 0][:, None]
        w[..., 2] += self._origin[idx, 1][:, None]
        return w

    def motion(self, i: int) -> Motion:
        """One character's whole clip, as the engine's Motion (for its defect checks)."""
        P = np.stack([self.pose(f, [i])[0] for f in range(self.frames)])
        t = np.arange(self.frames) / self.fps
        m = Motion(t, {n: P[:, k] for n, k in _J.items()}, self.chars[i].body, label=f"walk {self.chars[i].id}")
        m.facing = self._rot[i] @ np.array([1.0, 0.0, 0.0])
        return m

    # ---- planning ------------------------------------------------------------------------
    def _closest(self, i, js, delays, side=0.0):
        """Closest approach of i's pelvis line (moved `side` metres to its left) to each
        j's over the clip, for each candidate delay of i: (len(delays), len(js)).
        Pelvis of c at time t: origin + dir * speed * (t - delay)."""
        T = self.seconds
        vi = self._dir[i] * self._speed[i]
        left = np.array([-self._dir[i][1], self._dir[i][0]])          # the character's left (+z) in (x, z)
        oi = self._origin[i] + side * left
        vj = self._dir[js] * self._speed[js][:, None]
        a = (oi[None, None, :] - vi[None, None, :] * delays[:, None, None]
             - (self._origin[js] - vj * (self._delay_f[js] / self.fps)[:, None])[None])   # rel. position at t=0
        w = (vi[None, :] - vj)[None]                                    # rel. velocity
        ww = np.maximum((w * w).sum(-1), 1e-12)
        t = np.clip(-(a * w).sum(-1) / ww, 0, T)
        return np.linalg.norm(a + w * t[..., None], axis=-1)

    def plan(self, max_shift: float = None, step_s: float = 0.05, side_step: float = 0.5,
             max_side: float = 10.0) -> dict:
        """Give each character, in id order, the smallest change that keeps its body
        clear of every character planned before it for the whole clip: a shift in time
        (it reaches its lane later, or earlier: already further along), and only if no
        shift works, its lane moved sideways by the least distance that does."""
        max_shift = self.seconds if max_shift is None else max_shift
        half = np.arange(0, max_shift + 1e-9, step_s)
        cand = np.empty(2 * len(half) - 1)                            # 0, +s, -s, +2s, -2s, ...: least change first
        cand[0::2], cand[1::2] = half, -half[1:]
        cand = np.round(cand * self.fps) / self.fps                   # on the frame grid
        k = np.arange(1, int(max_side / side_step) + 1) * side_step
        sides = np.concatenate([[0.0], np.stack([k, -k], 1).ravel()])   # 0, +d, -d, +2d, ...: least change first
        # broad phase: every place a pelvis can be over the clip, for any shift or lane move
        vel = self._dir * self._speed[:, None]
        A, B = self._origin - vel * max_shift, self._origin + vel * (self.seconds + max_shift)
        pad = (self._radius + max_side + MARGIN)[:, None]
        lo, hi = np.minimum(A, B) - pad, np.maximum(A, B) + pad
        unplaced = []
        for i, c in enumerate(self.chars):
            js = np.arange(i)
            if len(js):                       # only characters whose reachable boxes overlap i's
                js = js[((lo[js] <= hi[i]) & (hi[js] >= lo[i])).all(axis=1)]
            placed = False
            for side in sides:
                if len(js):
                    need = self._radius[i] + self._radius[js] + MARGIN
                    ok = (self._closest(i, js, cand, side) >= need[None, :]).all(axis=1)
                else:
                    ok = np.ones(len(cand), bool)
                if ok.any():
                    k = int(np.argmax(ok))
                    if side:
                        left = np.array([-c.direction[1], c.direction[0]])
                        c.origin = c.origin + side * left
                        self._origin[i] = c.origin
                    c.delay = float(cand[k])
                    if k or side:
                        blockers = [self.chars[j].id for j in js[self._closest(i, js, cand[:1])[0] < need]]
                        c.history.append({"decision": "yield", "time_shift_s": c.delay, "lane_moved_m": float(side),
                                          "yields_to": blockers})
                    else:
                        c.history.append({"decision": "go", "time_shift_s": 0.0, "lane_moved_m": 0.0})
                    placed = True
                    break
            if not placed:
                c.delay = 0.0
                unplaced.append(c.id)
                c.history.append({"decision": "no clear slot", "time_shift_s": 0.0, "lane_moved_m": 0.0})
            self._delay_f[i] = int(round(c.delay * self.fps))
        moved = [abs(h["lane_moved_m"]) for ch in self.chars for h in ch.history[-1:]]
        return {"unplaced": unplaced, "lanes_moved": int(sum(m > 0 for m in moved))}

    # ---- checks --------------------------------------------------------------------------
    def touches(self, every: int = 1) -> dict:
        """Body contact with the capsules themselves: pairs and frames where two bodies'
        capsules come closer than their (larger) radii add up to."""
        pairs, frames, worst = set(), 0, 0.0
        for f in range(0, self.frames, every):
            P = self.pose(f)
            pel = P[:, _J["pelvis"], :][:, [0, 2]]
            d = np.linalg.norm(pel[:, None] - pel[None], axis=-1)
            near = np.argwhere(np.triu(d < self._radius[:, None] + self._radius[None], 1))
            hit = False
            for i, j in near:
                ei, ri = _capsules_local(P[i], self.chars[i].body)
                ej, rj = _capsules_local(P[j], self.chars[j].body)
                dist = _seg_seg(ei[:, None, 0], ei[:, None, 1], ej[None, :, 0], ej[None, :, 1])
                pen = (ri[:, None] + rj[None, :]) - dist
                if pen.max() > 0:
                    pairs.add((self.chars[i].id, self.chars[j].id)); hit = True
                    worst = max(worst, float(pen.max()))
            frames += hit
        return {"touching_pairs": len(pairs), "frames_with_contact": frames,
                "frames_checked": len(range(0, self.frames, every)), "deepest_cm": round(100 * worst, 1)}

    def digest(self, every: int = 30) -> str:
        """Hash of every character's pose at sampled frames: the same scene gives the same digest."""
        h = hashlib.sha256()
        for f in range(0, self.frames, every):
            h.update(np.round(self.pose(f), 6).tobytes())
        return h.hexdigest()[:16]


def _seg_seg(p0, p1, q0, q1):
    """Distance between segments p0-p1 and q0-q1 (broadcast over leading axes)."""
    u, v, w = p1 - p0, q1 - q0, p0 - q0
    a, b, c = (u * u).sum(-1), (u * v).sum(-1), (v * v).sum(-1)
    d, e = (u * w).sum(-1), (v * w).sum(-1)
    den = np.maximum(a * c - b * b, 1e-12)
    s = np.clip((b * e - c * d) / den, 0, 1)
    t = np.clip((b * s + e) / np.maximum(c, 1e-12), 0, 1)
    s = np.clip((b * t - d) / np.maximum(a, 1e-12), 0, 1)
    return np.linalg.norm(p0 + u * s[..., None] - q0 - v * t[..., None], axis=-1)


def scene(n: int, seed: int = 0, density: float = 0.04, seconds: float = 10.0, fps: float = 120.0) -> Crowd:
    """n people crossing a square plaza on random lanes, each with its own body.
    density: people per square metre of plaza."""
    rng = np.random.default_rng(seed)
    side = np.sqrt(n / density)
    chars = []
    for k in range(n):
        h = rng.uniform(1.5, 1.95)
        b = variant(height=h, leg=rng.uniform(0.92, 1.08), torso=rng.uniform(0.92, 1.08),
                    hips=rng.uniform(0.9, 1.1), head=rng.uniform(0.95, 1.05))
        speed = rng.uniform(1.1, 1.5)
        frames = int(round(2 * 0.65 * (h / 1.75) / speed * fps))        # whole frames per gait cycle
        step = frames * speed / (2 * fps)
        start = rng.uniform(-side / 2, side / 2, 2)
        target = rng.uniform(-side / 2, side / 2, 2)
        dx, dz = target - start
        heading = float(np.arctan2(-dz, dx)) if (dx or dz) else 0.0
        cid = hashlib.sha256(f"forge-crowd/{seed}/{k}".encode()).hexdigest()[:10]
        chars.append(Character(cid, b, start, heading, speed, step))
    return Crowd(chars, seconds=seconds, fps=fps)


def benchmark(sizes=(10, 50, 200, 1000), check_upto: int = 1000, seed: int = 0) -> list[dict]:
    rows = []
    for n in sizes:
        t0 = time.perf_counter()
        c = scene(n, seed=seed)
        build = time.perf_counter() - t0
        every = 1 if n <= 50 else (4 if n <= 200 else 12)
        row = {"characters": n, "build_seconds": round(build, 2)}
        if n <= check_upto:
            row["before_no_planning"] = c.touches(every=every)
        t0 = time.perf_counter()
        r = c.plan()
        row["plan_seconds"] = round(time.perf_counter() - t0, 3)
        row["unplaced"] = len(r["unplaced"])
        row["lanes_moved"] = r["lanes_moved"]
        if n <= check_upto:
            row["after_planning"] = c.touches(every=every)
        d = np.array([ch.delay for ch in c.chars])
        row["time_shift_seconds"] = {"mean_abs": round(float(np.abs(d).mean()), 2), "max_abs": round(float(np.abs(d).max()), 2),
                                "share_shifted": round(float((d != 0).mean()), 2)}
        reps = 200
        t0 = time.perf_counter()
        for f in range(reps):
            c.pose(f)
        per = (time.perf_counter() - t0) / reps
        row["pose_all_ms_per_frame"] = round(1000 * per, 3)
        row["characters_per_60hz_frame"] = int(n / (per * 60)) if per else None
        sample = list(range(min(n, 5)))
        row["walk_defects_sampled"] = sum(len(detect(c.motion(i))) for i in sample)
        row["sampled_characters"] = len(sample)
        row["digest"] = c.digest()
        row["digest_repeat_matches"] = _replan_digest(n, seed) == row["digest"]
        rows.append(row)
    return rows


def _replan_digest(n, seed):
    c = scene(n, seed=seed)
    c.plan()
    return c.digest()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--sizes", default="10,50,200,1000")
    ap.add_argument("--json")
    a = ap.parse_args(argv)
    rows = benchmark(tuple(int(s) for s in a.sizes.split(",")))
    for r in rows:
        b, f = r.get("before_no_planning"), r.get("after_planning")
        print(f"{r['characters']:>5} people | before: "
              + (f"{b['touching_pairs']} pairs touch in {b['frames_with_contact']}/{b['frames_checked']} frames "
                 f"(deepest {b['deepest_cm']} cm)" if b else "not checked")
              + " | after: " + (f"{f['touching_pairs']} pairs, {f['frames_with_contact']} frames" if f else "not checked")
              + f", unplaced {r['unplaced']}, lanes moved {r['lanes_moved']}, plan {r['plan_seconds']} s, pose all {r['pose_all_ms_per_frame']} ms/frame, "
              f"defects {r['walk_defects_sampled']}, repeatable {r['digest_repeat_matches']}")
    if a.json:
        with open(a.json, "w") as fh:
            json.dump(rows, fh, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
