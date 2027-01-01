"""Rigid sphere contact: sphere on plane and sphere on sphere.

`simulate_event_driven` never steps blindly: for every body it solves the
ballistic motion's quadratic for the exact time of impact with the plane,
advances all bodies to the earliest event (or the next output sample), applies
the restitution impulse there, and repeats. Position is therefore never below
the surface, at any step size. When a bounce is too small to leave the ground
(the Zeno limit of infinite tiny bounces), the body is put to rest in contact.

Sphere-sphere contact uses the same loop. Between events every body moves on
a known curve (a parabola, or a straight slide along the ground), so the gap
between two spheres is a polynomial in time of degree at most 4, and its
first root is the exact time of impact. A normal impulse with restitution and
mass in proportion to volume is applied there. Bodies that come to rest on the
ground keep sliding horizontally (the ground is frictionless in this model), so
momentum passed along a row of balls is not lost.

Not handled yet, and refused rather than faked: a sphere resting on another
sphere (needs friction, rolling and a simultaneous contact solve). The solver
raises UnsupportedContact when contacts between spheres stop separating.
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


class UnsupportedContact(RuntimeError):
    pass


def _pair_time_of_impact(d0, w, da, R, horizon):
    """Smallest s in (0, horizon] with |d0 + w s + da s^2 / 2| = R while the
    spheres approach, else inf. d0, w, da: relative position, velocity, acceleration."""
    a2 = 0.5 * da
    # |d0 + w s + a2 s^2|^2 - R^2 as a polynomial in s, highest power first
    c4 = a2 @ a2
    c3 = 2 * (w @ a2)
    c2 = w @ w + 2 * (d0 @ a2)
    c1 = 2 * (d0 @ w)
    c0 = d0 @ d0 - R * R
    coeffs = np.array([c4, c3, c2, c1, c0])
    nz = np.flatnonzero(np.abs(coeffs) > 1e-300)
    if nz.size == 0 or nz[0] == 4:
        return np.inf
    roots = np.roots(coeffs[nz[0]:])
    best = np.inf
    for r in roots:
        if abs(r.imag) > 1e-9 * max(1.0, abs(r.real)):
            continue
        s = r.real
        if 1e-12 < s <= horizon and s < best:
            # polish the root with Newton steps, then require approach at contact
            poly = np.poly1d(coeffs[nz[0]:])
            dp = poly.deriv()
            for _ in range(3):
                dv = dp(s)
                if dv != 0:
                    s -= poly(s) / dv
            d = d0 + w * s + a2 * s * s
            v = w + da * s
            if d @ v < 0 and 0 < s < best:
                best = s
    return best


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
    mass = rad ** 3   # uniform density: mass in proportion to volume
    n = len(bodies)
    for i in range(n):
        for j in range(i + 1, n):
            if np.linalg.norm(pos[i] - pos[j]) < rad[i] + rad[j] - 1e-12:
                raise ValueError(f"bodies {i} and {j} start overlapping")
    resting = np.zeros(n, dtype=bool)
    samples = np.arange(0.0, duration + 1e-12, 1.0 / rate_hz)
    out = np.empty((len(samples), 1 + 3 * len(bodies)))
    t = 0.0
    si = 0

    def advance(dt: float):
        nonlocal pos, vel
        pos += vel * dt                      # resting bodies slide along the ground (vy = 0)
        moving = ~resting
        pos[moving, 1] -= 0.5 * g * dt * dt
        vel[moving, 1] -= g * dt

    def accel(k):
        return np.array([0.0, 0.0 if resting[k] else -g, 0.0])

    def resolve_pairs() -> bool:
        """Impulses for every touching, approaching pair. Returns True if any applied."""
        hit_any = False
        for _ in range(64 * n * n):
            hit = False
            for i in range(n):
                for j in range(i + 1, n):
                    dvec = pos[i] - pos[j]
                    dist = np.linalg.norm(dvec)
                    if dist > rad[i] + rad[j] + 1e-9 * (rad[i] + rad[j]):
                        continue
                    nrm = dvec / dist
                    vn = (vel[i] - vel[j]) @ nrm
                    an = (accel(i) - accel(j)) @ nrm     # < 0: gravity presses them together
                    if vn >= 0:
                        if vn < rest_speed and an < 0:
                            # touching, not separating fast enough, and pressed together: a ball
                            # resting on another ball, which needs a contact solve we don't have yet
                            raise UnsupportedContact(
                                f"bodies {i} and {j} would rest on each other: stacking spheres needs "
                                "friction, rolling and a simultaneous contact solve (not built yet)")
                        continue
                    ee = min(e[i], e[j])
                    jimp = -(1 + ee) * vn / (1 / mass[i] + 1 / mass[j])
                    vel[i] += jimp / mass[i] * nrm
                    vel[j] -= jimp / mass[j] * nrm
                    for k in (i, j):
                        if resting[k]:
                            if vel[k, 1] > rest_speed:
                                resting[k] = False     # knocked off the ground
                            else:
                                vel[k, 1] = 0.0        # the ground takes the downward part
                    vn_after = (vel[i] - vel[j]) @ nrm
                    an = (accel(i) - accel(j)) @ nrm
                    if vn_after < rest_speed and an < 0:
                        raise UnsupportedContact(
                            f"bodies {i} and {j} would come to rest on each other: stacking spheres "
                            "needs friction, rolling and a simultaneous contact solve (not built yet)")
                    hit = hit_any = True
            if not hit:
                return hit_any
        raise UnsupportedContact("sphere contacts did not separate (a persistent multi-body contact)")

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
            vel[settle, 1] = 0.0        # vertical motion stops; horizontal sliding continues
            resting[settle] = True

    def resolve_all():
        for _ in range(64):
            resolve_contacts()
            if not resolve_pairs():
                resolve_contacts()
                return
        raise UnsupportedContact("ground and sphere contacts did not settle")

    resolve_all()
    while si < len(samples):
        toi = np.array([np.inf if resting[k] else
                        _time_of_impact(pos[k, 1], vel[k, 1], rad[k], g, plane_y)
                        for k in range(n)])
        horizon = samples[si] - t
        best_pair = np.inf
        h = min(horizon, toi.min())
        for i in range(n):
            for j in range(i + 1, n):
                d0, w0 = pos[i] - pos[j], vel[i] - vel[j]
                da = accel(i) - accel(j)
                # conservative skip: the gap can't close within the horizon
                if np.linalg.norm(d0) - rad[i] - rad[j] > np.linalg.norm(w0) * h + 0.5 * np.linalg.norm(da) * h * h + 1e-12:
                    continue
                s = _pair_time_of_impact(pos[i] - pos[j], vel[i] - vel[j], accel(i) - accel(j),
                                         rad[i] + rad[j], min(horizon, toi.min()) + 1e-12)
                best_pair = min(best_pair, s)
        t_event = t + min(toi.min(), best_pair)
        t_sample = samples[si]
        if t_sample <= t_event:
            advance(t_sample - t)
            t = t_sample
            out[si, 0] = t
            out[si, 1:] = pos.reshape(-1)
            si += 1
            resolve_all()   # a contact that falls exactly on a sample time is still resolved
            continue
        advance(t_event - t)
        t = t_event
        resolve_all()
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
