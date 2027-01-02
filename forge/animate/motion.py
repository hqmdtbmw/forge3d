"""Walk and jump built from constraints and physics, plus the baselines a
typical keyframe pipeline produces (kept so the detectors can prove they catch
them).

- Walk: each foot is planted at a fixed point for its whole stance and swings
  on a smooth arc between plants; the pelvis moves at constant speed with a
  small bob; knees come from analytic IK, so legs never stretch and feet never
  slide. Pelvis height is chosen so every planted foot stays within reach.
- Jump: crouch, push, exact free fall (pelvis on a parabola under g), land,
  absorb, stand. On the ground the pelvis only ever accelerates in ways the
  ground can cause (it can push, never pull), and in the air it falls at g.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .skeleton import FORWARD, LEFT, UP, Biped, two_bone_ik

G = 9.81


@dataclass
class Motion:
    t: np.ndarray
    joints: dict
    biped: Biped
    ground_y: float = 0.0
    label: str = ""
    facing: np.ndarray = field(default_factory=lambda: FORWARD.copy())


def turned(m: Motion, yaw: float, offset=(0.0, 0.0)) -> Motion:
    """The same motion walked in another direction: turned by yaw radians about +y
    (0 keeps +x; pi/2 faces -z) and moved by offset (x, z)."""
    c, s = np.cos(yaw), np.sin(yaw)
    R = np.array([[c, 0.0, s], [0.0, 1.0, 0.0], [-s, 0.0, c]])
    o = np.array([offset[0], 0.0, offset[1]])
    fc = np.asarray(m.facing, dtype=float)
    return Motion(m.t, {k: v @ R.T + o for k, v in m.joints.items()}, m.biped, m.ground_y,
                  m.label + f" turned {np.degrees(yaw):.0f} deg", fc @ R.T)


def _minjerk(s):
    s = np.clip(s, 0, 1)
    return s ** 3 * (10 - 15 * s + 6 * s * s)


def _hermite(s, y0, y1, v0, v1, T):
    """Cubic with y(0)=y0, y(T)=y1, y'(0)=v0, y'(T)=v1 at s in [0, T]."""
    u = s / T
    h00, h10, h01, h11 = 2 * u**3 - 3 * u**2 + 1, u**3 - 2 * u**2 + u, -2 * u**3 + 3 * u**2, u**3 - u**2
    return h00 * y0 + h10 * T * v0 + h01 * y1 + h11 * T * v1


def _assemble(b: Biped, t, pelvis, ankles, pole=FORWARD, straight_knees=False, label=""):
    """Full joint set from pelvis and ankle tracks. ankles: {'l': (N,3), 'r': (N,3)}."""
    j = {"pelvis": pelvis, "chest": pelvis + b.spine * UP}
    j["head"] = j["chest"] + b.neck_head * UP
    toe_off = np.array([0.75 * b.foot, -b.ankle_height, 0.0])
    for s, side in (("l", 1.0), ("r", -1.0)):
        hip = pelvis + side * b.hip_half_width * LEFT
        a = ankles[s]
        if straight_knees:       # baseline: knee on the hip-ankle line, whatever the distance
            knee = hip + (a - hip) * (b.thigh / b.leg)
            ankle = a
        else:
            knee, ankle, _ = two_bone_ik(hip, a, b.thigh, b.shin, pole)
        j[f"{s}_hip"], j[f"{s}_knee"], j[f"{s}_ankle"] = hip, knee, ankle
        j[f"{s}_toe"] = ankle + toe_off
    return Motion(t, j, b, label=label)


def walk(b: Biped = None, speed: float = 1.3, step: float = 0.65, seconds: float = 4.0, fps: float = 120.0,
         stance: float = 0.6, clearance: float = 0.06, bob: float = 0.015, keyframed: bool = False) -> Motion:
    """keyframed=True is the baseline: feet interpolated between plant keys with no hold."""
    b = b or Biped()
    T = step / speed                       # one step; a gait cycle is two
    t = np.arange(0.0, seconds + 1e-9, 1.0 / fps)
    stance_half = stance * T               # each foot's stance lasts 2 * stance * T, centred on its plant time
    dx_max = speed * stance_half           # farthest a planted foot gets from under its hip
    low = b.ankle_height + np.sqrt((0.985 * b.leg) ** 2 - dx_max ** 2)   # pelvis height at double support
    # pelvis lowest at step changes (t = T/2 + kT, feet farthest apart), highest mid-stance
    pelvis = np.column_stack([speed * t, low + bob * (1 + np.cos(2 * np.pi * t / T)) / 2, np.zeros_like(t)])
    ankles = {}
    for s, side, off in (("l", 1.0, 0.0), ("r", -1.0, 1.0)):
        mids = [(2 * k + off) * T for k in range(-2, int(np.ceil(seconds / (2 * T))) + 2)]
        a = np.zeros((len(t), 3))
        a[:, 2] = side * b.hip_half_width
        a[:, 1] = b.ankle_height
        for m0, m1 in zip(mids[:-1], mids[1:]):
            x0, x1 = speed * m0, speed * m1
            if keyframed:        # baseline: straight interpolation between plant keys
                sel = (t >= m0) & (t < m1)
                s_ = (t[sel] - m0) / (m1 - m0)
                a[sel, 0] = x0 + (x1 - x0) * s_
                a[sel, 1] = b.ankle_height + clearance * np.sin(np.pi * s_) * (s_ > 0.3) * (s_ < 0.7)
                continue
            st = (t >= m0 - stance_half) & (t <= m0 + stance_half)
            a[st, 0] = x0
            sw0, sw1 = m0 + stance_half, m1 - stance_half
            sw = (t > sw0) & (t < sw1)
            s_ = (t[sw] - sw0) / (sw1 - sw0)
            # lift first, travel, then set down vertically: the foot never moves sideways
            # while it is still touching the ground
            a[sw, 0] = x0 + (x1 - x0) * _minjerk((s_ - 0.12) / 0.76)
            a[sw, 1] = b.ankle_height + clearance * np.sin(np.pi * s_) ** 2
        ankles[s] = a
    return _assemble(b, t, pelvis, ankles, label="keyframed walk" if keyframed else "walk")


def jump(b: Biped = None, height: float = 0.35, seconds: float = 3.0, fps: float = 120.0,
         linear_flight: bool = False) -> Motion:
    """Vertical jump whose pelvis rises `height` above its take-off height.
    linear_flight=True is the baseline: the pelvis moves up then down at constant speed."""
    b = b or Biped()
    t = np.arange(0.0, seconds + 1e-9, 1.0 / fps)
    stand = b.ankle_height + 0.96 * b.leg
    crouch_y = stand - 0.2 * b.leg
    takeoff_y = b.ankle_height + 0.985 * b.leg
    v0 = np.sqrt(2 * G * height)
    t_stand, t_crouch, t_push = 0.4, 0.45, 0.22
    t_fly = 2 * v0 / G
    t_absorb, t_rise = 0.25, 0.45
    e1 = t_stand
    e2 = e1 + t_crouch
    e3 = e2 + t_push
    e4 = e3 + t_fly
    e5 = e4 + t_absorb
    e6 = e5 + t_rise
    if e6 > seconds:
        raise ValueError("the jump needs more seconds")
    y = np.full_like(t, stand)
    m = (t >= e1) & (t < e2); y[m] = stand + (crouch_y - stand) * _minjerk((t[m] - e1) / t_crouch)
    m = (t >= e2) & (t < e3); y[m] = _hermite(t[m] - e2, crouch_y, takeoff_y, 0.0, v0, t_push)
    m = (t >= e3) & (t < e4)
    s = t[m] - e3
    if linear_flight:
        apex = t_fly / 2
        y[m] = takeoff_y + np.where(s < apex, s, t_fly - s) * (height / apex)
    else:
        y[m] = takeoff_y + v0 * s - 0.5 * G * s * s
    m = (t >= e4) & (t < e5); y[m] = _hermite(t[m] - e4, takeoff_y, crouch_y, -v0, 0.0, t_absorb)
    m = (t >= e5) & (t < e6); y[m] = crouch_y + (stand - crouch_y) * _minjerk((t[m] - e5) / t_rise)
    pelvis = np.column_stack([np.zeros_like(t), y, np.zeros_like(t)])
    ankles = {}
    for sd, side in (("l", 1.0), ("r", -1.0)):
        a = np.column_stack([np.zeros_like(t), np.full_like(t, b.ankle_height),
                             np.full_like(t, side * b.hip_half_width)])
        air = (t >= e3) & (t < e4)
        # in the air the leg tucks and extends again: ankle hangs below the pelvis by a
        # length that shortens and returns, so the feet leave and meet the ground exactly
        s = (t[air] - e3) / t_fly
        hang = (takeoff_y - b.ankle_height) - 0.25 * b.leg * np.sin(np.pi * s) ** 2
        a[air, 1] = y[air] - hang
        ankles[sd] = a
    return _assemble(b, t, pelvis, ankles, label="linear-flight jump" if linear_flight else "jump")


def baseline(kind: str) -> Motion:
    """Defective motions a typical pipeline produces; each must fail the detectors."""
    b = Biped()
    if kind == "foot_slide":
        return walk(b, keyframed=True)
    if kind == "floating":
        return jump(b, linear_flight=True)
    if kind == "stretched_legs":
        m = walk(b, seconds=2.0)
        ank = {s: m.joints[f"{s}_ankle"].copy() for s in ("l", "r")}
        pel = m.joints["pelvis"].copy()
        pel[:, 1] += 0.08 * b.leg       # pelvis too high for the planted feet
        return _assemble(b, m.t, pel, ank, straight_knees=True, label="stretched legs")
    if kind == "backward_knees":
        m = walk(b, seconds=2.0)
        ank = {s: m.joints[f"{s}_ankle"] for s in ("l", "r")}
        return _assemble(b, m.t, m.joints["pelvis"], ank, pole=-FORWARD, label="backward knees")
    if kind == "pop":
        m = walk(b, seconds=2.0)
        k = len(m.t) // 2
        for name in m.joints:
            m.joints[name] = m.joints[name].copy()
            m.joints[name][k] += 0.25 * FORWARD    # one frame teleports
        m.label = "one-frame pop"
        return m
    if kind == "sunk":
        m = walk(b, seconds=2.0)
        for name in m.joints:
            m.joints[name] = m.joints[name] - 0.03 * UP   # whole character 3 cm into the floor
        m.label = "sunk into the floor"
        return m
    if kind == "jitter":
        m = jump(b)
        rest = m.t < 0.35          # standing still before the jump
        wob = 0.0006 * np.where(np.arange(len(m.t)) % 2 == 0, 1.0, -1.0)[:, None] * FORWARD
        for name in ("pelvis", "chest", "head"):
            m.joints[name] = m.joints[name] + wob * rest[:, None]
        m.label = "jitter at rest"
        return m
    raise ValueError(kind)


BASELINES = ("foot_slide", "floating", "stretched_legs", "backward_knees", "pop", "sunk", "jitter")
