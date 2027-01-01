"""Sphere-on-plane rigid contact.

`simulate_event_driven` never steps blindly: for every body it solves the
ballistic motion's quadratic for the exact time of impact with the plane,
advances all bodies to the earliest event (or the next output sample), applies
the restitution impulse there, and repeats. Position is therefore never below
the surface, at any step size. When a bounce is too small to leave the ground
(the Zeno limit of infinite tiny bounces), the body is put to rest in contact.
This is the seed of the "guaranteed-contact" kernel in docs/architecture.md:
the same event loop extends to sphere-sphere and, with conservative advancement,
to general SDF shapes (next PR in issue #2).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass
class Body:
    position: tuple            # centre (x, y, z), y up
    radius: float
    velocity: tuple = (0.0, 0.0, 0.0)
    restitution: float = 0.7


def _time_of_impact(y: float, vy: float, r: float, g: float, plane_y: float) -> float:
    """Smallest s > 0 with y + vy s - g s^2 / 2 = plane_y + r, else inf."""
    gap = y - (plane_y + r)
    a, b, c = -0.5 * g, vy, gap
    disc = b * b - 4 * a * c
    if disc < 0:
        return np.inf
    sq = np.sqrt(disc)
    roots = sorted([(-b - sq) / (2 * a), (-b + sq) / (2 * a)])
    for s in roots:
        if s > 1e-12:
            return s
    return np.inf


def simulate_event_driven(bodies: list[Body], duration: float, rate_hz: float = 240.0,
                          g: float = 9.81, plane_y: float = 0.0, rest_speed: float = 1e-3,
                          contact_tol: float = 1e-9) -> np.ndarray:
    """Exact event-driven simulation, sampled at rate_hz. Returns (N, 1+3K)."""
    pos = np.array([b.position for b in bodies], dtype=np.float64)
    vel = np.array([b.velocity for b in bodies], dtype=np.float64)
    rad = np.array([b.radius for b in bodies], dtype=np.float64)
    e = np.array([b.restitution for b in bodies], dtype=np.float64)
    if np.any(pos[:, 1] < plane_y + rad - 1e-12):
        raise ValueError("a body starts inside the ground")
    resting = np.zeros(len(bodies), dtype=bool)
    samples = np.arange(0.0, duration + 1e-12, 1.0 / rate_hz)
    out = np.empty((len(samples), 1 + 3 * len(bodies)))
    t = 0.0
    si = 0

    def advance(dt: float):
        nonlocal pos, vel
        moving = ~resting
        pos[moving] += vel[moving] * dt
        pos[moving, 1] -= 0.5 * g * dt * dt
        vel[moving, 1] -= g * dt

    def resolve_contacts():
        """Apply impulses to every body touching the plane and not separating,
        including bodies resting at t=0 and several bodies hitting at once."""
        while True:
            gap = pos[:, 1] - (plane_y + rad)
            touching = (~resting) & (gap <= contact_tol) & (vel[:, 1] <= 0.0)
            if not touching.any():
                return
            pos[touching, 1] = plane_y + rad[touching]   # exactly in contact, never below
            vel[touching, 1] = -e[touching] * vel[touching, 1]
            settle = touching & (vel[:, 1] < rest_speed)
            vel[settle] = 0.0
            resting[settle] = True

    resolve_contacts()
    while si < len(samples):
        toi = np.array([np.inf if resting[k] else
                        _time_of_impact(pos[k, 1], vel[k, 1], rad[k], g, plane_y)
                        for k in range(len(bodies))])
        t_event = t + toi.min()
        t_sample = samples[si]
        if t_sample <= t_event:
            advance(t_sample - t)
            t = t_sample
            out[si, 0] = t
            out[si, 1:] = pos.reshape(-1)
            si += 1
            continue
        advance(t_event - t)
        t = t_event
        resolve_contacts()
    return out


def simulate_naive_euler(bodies: list[Body], duration: float, dt: float = 1 / 60,
                         rate_hz: float = 240.0, g: float = 9.81, plane_y: float = 0.0) -> np.ndarray:
    """What a typical game loop does: fixed-step semi-implicit Euler, detect
    overlap *after* the step and flip velocity, with no position correction.
    It sinks into the ground and jitters at rest; the benchmark must catch that."""
    pos = np.array([b.position for b in bodies], dtype=np.float64)
    vel = np.array([b.velocity for b in bodies], dtype=np.float64)
    rad = np.array([b.radius for b in bodies], dtype=np.float64)
    e = np.array([b.restitution for b in bodies], dtype=np.float64)
    steps = int(np.ceil(duration / dt)) + 1
    ts = [0.0]
    ps = [pos.copy()]
    for i in range(steps):
        vel[:, 1] -= g * dt
        pos += vel * dt
        hit = (pos[:, 1] < plane_y + rad) & (vel[:, 1] < 0)
        vel[hit, 1] *= -e[hit]
        ts.append((i + 1) * dt)
        ps.append(pos.copy())
    ts = np.array(ts)
    ps = np.array(ps).reshape(len(ts), -1)
    samples = np.arange(0.0, duration + 1e-12, 1.0 / rate_hz)
    out = np.empty((len(samples), ps.shape[1] + 1))
    out[:, 0] = samples
    for c in range(ps.shape[1]):
        out[:, c + 1] = np.interp(samples, ts, ps[:, c])
    return out
