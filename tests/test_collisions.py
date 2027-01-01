"""Sphere-sphere contact in the event-driven solver."""

import numpy as np
import pytest

from forge.physics.contact import Body, UnsupportedContact, simulate_event_driven
from forge.score.physics import max_penetration_pairs, max_penetration_plane


def _energy_momentum(out, bodies, g, dt):
    pos = out[:, 1:].reshape(len(out), len(bodies), 3)
    vel = np.gradient(pos, dt, axis=0)
    m = np.array([b.radius ** 3 for b in bodies])
    ke = 0.5 * (m[None, :, None] * vel ** 2).sum(axis=(1, 2))
    pe = g * (m[None, :] * pos[:, :, 1]).sum(axis=1)
    p = (m[None, :, None] * vel).sum(axis=1)
    return ke + pe, p


def test_elastic_midair_collision_conserves_energy_and_momentum():
    g = 9.81
    bodies = [Body((-0.6, 2.0, 0.0), 0.1, (2.0, 1.0, 0.0), 1.0), Body((0.6, 2.0, 0.05), 0.2, (-2.0, 1.0, 0.0), 1.0)]
    rate = 20000.0
    out = simulate_event_driven(bodies, 0.5, rate_hz=rate, g=g)
    E, p = _energy_momentum(out, bodies, g, 1 / rate)
    inner = slice(5, -5)   # skip the ends of the finite-difference velocity
    # momentum changes only by gravity; energy is constant (away from the impact instant)
    m = np.array([b.radius ** 3 for b in bodies]).sum()
    t = out[:, 0]
    assert np.allclose(p[inner, 0], p[5, 0], atol=1e-6)
    assert np.allclose(p[inner, 1] + m * g * t[inner], p[5, 1] + m * g * t[5], atol=1e-5)
    ok = np.abs(E[inner] - E[5]) < 1e-5 * abs(E[5])
    assert ok.mean() > 0.999   # the one or two samples straddling the impact differ
    assert max_penetration_pairs(out, [0.1, 0.2]) == 0.0


def test_rain_of_balls_never_interpenetrates_and_never_gains_energy():
    rng = np.random.default_rng(3)
    bodies = []
    while len(bodies) < 12:
        p = (rng.uniform(-0.5, 0.5), rng.uniform(0.3, 2.0), rng.uniform(-0.5, 0.5))
        r = rng.uniform(0.04, 0.1)
        if all(np.linalg.norm(np.subtract(p, b.position)) > r + b.radius + 0.01 for b in bodies):
            bodies.append(Body(p, r, (rng.uniform(-1, 1), 0.0, rng.uniform(-1, 1)), rng.uniform(0.3, 0.9)))
    g, rate = 9.81, 2000.0
    try:
        out = simulate_event_driven(bodies, 1.5, rate_hz=rate, g=g)
    except UnsupportedContact:
        pytest.skip("this random rain ended with one ball resting on another (refused, not faked)")
    radii = [b.radius for b in bodies]
    assert max_penetration_pairs(out, radii) <= 1e-9
    assert max_penetration_plane(out, radii) <= 1e-12
    E, _ = _energy_momentum(out, bodies, g, 1 / rate)
    # finite-difference speeds are wrong on the samples that straddle an impact, so
    # compare the energy in 50 ms windows by their smoothest (median) value
    w = E[3:-3][: (len(E) - 6) // 100 * 100].reshape(-1, 100)
    med = np.median(w, axis=1)
    assert np.all(np.diff(med) <= 1e-6 * E[0])   # losses only (restitution < 1)
    assert med[-1] < med[0]


def test_ball_knocked_off_the_ground_resting_balls_are_hit_along():
    bodies = [Body((-0.3, 0.05, 0.0), 0.05, (2.0, 0.0, 0.0), 1.0), Body((0.0, 0.05, 0.0), 0.05, restitution=1.0)]
    out = simulate_event_driven(bodies, 0.5, rate_hz=1000.0)
    x0, x1 = out[-1, 1], out[-1, 4]
    assert x0 == pytest.approx(-0.1, abs=1e-9)          # stopped where it hit
    assert x1 == pytest.approx(0.0 + 2.0 * (0.5 - 0.1), abs=1e-9)


def test_a_ball_landing_squarely_on_another_is_refused_not_faked():
    bodies = [Body((0.0, 0.1, 0.0), 0.1, restitution=0.5), Body((0.0, 0.6, 0.0), 0.1, restitution=0.5)]
    with pytest.raises(UnsupportedContact):
        simulate_event_driven(bodies, 3.0)


def test_overlapping_start_is_rejected():
    with pytest.raises(ValueError):
        simulate_event_driven([Body((0, 1, 0), 0.1), Body((0.05, 1, 0), 0.1)], 0.1)


def test_touching_at_rest_under_gravity_is_refused_not_overlapped():
    """An airborne ball already touching a grounded one, both still: gravity presses them
    together, which is a resting stack; the solver refuses instead of letting them overlap."""
    bodies = [Body((0, 1, 0), 1.0, restitution=1.0), Body((0, 3, 0), 1.0, restitution=1.0)]
    with pytest.raises(UnsupportedContact):
        simulate_event_driven(bodies, 0.5)


def test_slow_elastic_collision_in_the_air_is_not_refused():
    """Shared gravity cancels between two airborne balls, so even a very slow elastic
    collision separates normally."""
    bodies = [Body((0, 2.0, 0), 0.1, (0, 0.00025, 0), 1.0), Body((0, 2.20001, 0), 0.1, (0, -0.00025, 0), 1.0)]
    out = simulate_event_driven(bodies, 0.1, rate_hz=1000.0)
    assert max_penetration_pairs(out, [0.1, 0.1]) <= 1e-9
    gap_end = out[-1, 5] - out[-1, 2]
    assert gap_end > 0.2   # they bounced apart
