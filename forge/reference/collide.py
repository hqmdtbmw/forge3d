"""Closed-form sphere-sphere references, written independently of the solver.

Mid-air collision: two spheres in free flight share the same gravity, so their
relative motion is a straight line and the time of impact is the first root of
a quadratic. Momentum is exchanged along the line of centres with restitution
e, masses in proportion to volume; both then continue on parabolas.

Newton's cradle: equal balls resting on a frictionless floor in a row, the
first one moving. With e = 1 and equal masses each collision hands the whole
velocity to the next ball, so every ball's motion is piecewise linear.
"""

from __future__ import annotations

import numpy as np


def _parabola(p, v, g, s):
    s = np.asarray(s, dtype=np.float64)[:, None]
    return np.asarray(p) + np.asarray(v) * s + np.array([0.0, -0.5 * g, 0.0]) * s * s


def midair_collision_reference(b1: dict, b2: dict, g: float, duration: float, rate_hz: float) -> np.ndarray:
    p1, v1, r1 = (np.asarray(b1[k], dtype=np.float64) for k in ("position", "velocity", "radius"))
    p2, v2, r2 = (np.asarray(b2[k], dtype=np.float64) for k in ("position", "velocity", "radius"))
    e = min(b1["restitution"], b2["restitution"])
    d, w, R = p1 - p2, v1 - v2, r1 + r2
    a, b, c = w @ w, 2 * (d @ w), d @ d - R * R
    disc = b * b - 4 * a * c
    if a == 0 or disc < 0:
        raise ValueError("the spheres never meet")
    s = (-b - np.sqrt(disc)) / (2 * a)
    if s <= 0:
        raise ValueError("the spheres don't meet in the future")
    t = np.arange(0.0, duration + 1e-12, 1.0 / rate_hz)
    q1, q2 = _parabola(p1, v1, g, [s])[0], _parabola(p2, v2, g, [s])[0]
    u1, u2 = v1 + np.array([0, -g * s, 0]), v2 + np.array([0, -g * s, 0])
    n = (q1 - q2) / np.linalg.norm(q1 - q2)
    m1, m2 = r1 ** 3, r2 ** 3
    vn = (u1 - u2) @ n
    j = -(1 + e) * vn / (1 / m1 + 1 / m2)
    u1, u2 = u1 + j / m1 * n, u2 - j / m2 * n
    pre, post = t < s, t >= s
    out1, out2 = np.empty((len(t), 3)), np.empty((len(t), 3))
    out1[pre], out2[pre] = _parabola(p1, v1, g, t[pre]), _parabola(p2, v2, g, t[pre])
    out1[post], out2[post] = _parabola(q1, u1, g, t[post] - s), _parabola(q2, u2, g, t[post] - s)
    if (out1[:, 1] < r1).any() or (out2[:, 1] < r2).any():
        raise ValueError("a sphere reaches the ground inside the duration: this reference covers flight only")
    return np.column_stack([t, out1, out2])


def cradle_reference(bodies: list[dict], duration: float, rate_hz: float) -> np.ndarray:
    """Balls in a row along x on the floor; only the first moves, toward +x. e = 1, equal radii."""
    r = bodies[0]["radius"]
    if any(b["radius"] != r or b["restitution"] != 1.0 for b in bodies):
        raise ValueError("the cradle reference needs equal balls with restitution 1")
    x0 = np.array([b["position"][0] for b in bodies], dtype=np.float64)
    v = float(bodies[0]["velocity"][0])
    if np.any(np.diff(x0) < 2 * r) or v <= 0:
        raise ValueError("balls must be in a row with gaps, the first moving toward +x")
    t = np.arange(0.0, duration + 1e-12, 1.0 / rate_hz)
    xs = np.tile(x0, (len(t), 1))
    start = 0.0
    for k in range(len(x0)):
        # ball k moves from `start` until it reaches ball k+1 (or forever, for the last ball)
        stop = start + (x0[k + 1] - 2 * r - x0[k]) / v if k + 1 < len(x0) else np.inf
        m = t >= start
        xs[m, k] = x0[k] + v * (np.minimum(t[m], stop) - start)
        start = stop
    cols = [t]
    for k, b in enumerate(bodies):
        cols += [xs[:, k], np.full_like(t, b["position"][1]), np.full_like(t, b["position"][2])]
    return np.column_stack(cols)
