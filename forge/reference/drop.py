"""Closed-form bouncing sphere: the rigid-contact reference.

A sphere of radius r released from rest with its centre at height h0 above a
ground plane, under gravity g, bouncing with coefficient of restitution e.
Between bounces the motion is an exact parabola. Bounce n leaves the ground at
speed v_n = e^n * v_0, so the infinite bounce series sums to a finite time
t_rest = t_0 + 2 v_1 / (g (1 - e)), after which the sphere rests at height r.
"""

from __future__ import annotations

import numpy as np


def bounce_events(h0: float, radius: float, e: float, g: float, v_min: float = 1e-9):
    """Return (impact_times, launch_speeds, t_rest)."""
    if h0 < radius:
        raise ValueError("sphere starts below the ground")
    if not 0.0 <= e < 1.0:
        raise ValueError("restitution must be in [0, 1)")
    drop = h0 - radius
    t0 = np.sqrt(2 * drop / g)
    v_impact = g * t0
    times, speeds = [t0], []
    v = e * v_impact
    t = t0
    while v > v_min:
        speeds.append(v)
        t += 2 * v / g
        times.append(t)
        v *= e
    t_rest = t0 + (2 * e * v_impact / (g * (1 - e)) if e > 0 else 0.0)
    return np.array(times), np.array(speeds), t_rest


def bouncing_sphere_height(t: np.ndarray, h0: float, radius: float, e: float, g: float) -> np.ndarray:
    """Exact centre height y(t) for an array of times."""
    t = np.asarray(t, dtype=np.float64)
    impacts, speeds, t_rest = bounce_events(h0, radius, e, g)
    y = np.full_like(t, radius)
    pre = t < impacts[0]
    y[pre] = h0 - 0.5 * g * t[pre] ** 2
    for k, v in enumerate(speeds):
        a, b = impacts[k], impacts[k + 1]
        m = (t >= a) & (t < b)
        s = t[m] - a
        y[m] = radius + v * s - 0.5 * g * s * s
    y[t >= t_rest] = radius
    return y


def bouncing_sphere_reference(h0: float = 1.0, radius: float = 0.1, e: float = 0.7,
                              g: float = 9.81, duration: float = 3.0, rate_hz: float = 240.0,
                              x: float = 0.0, z: float = 0.0) -> np.ndarray:
    """Reference trajectory sampled like high-speed video (default 240 fps).
    Returns (N, 4): t, x, y, z."""
    t = np.arange(0.0, duration + 1e-12, 1.0 / rate_hz)
    y = bouncing_sphere_height(t, h0, radius, e, g)
    return np.column_stack([t, np.full_like(t, x), y, np.full_like(t, z)])
