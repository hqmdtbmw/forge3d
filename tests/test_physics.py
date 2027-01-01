import numpy as np
import pytest

from forge.physics import Body, simulate_event_driven, simulate_naive_euler
from forge.reference.drop import bounce_events, bouncing_sphere_reference
from forge.score import max_penetration_plane, score_trajectory, trajectory_rmse


def test_reference_first_impact_and_rest_time():
    h0, r, e, g = 1.0, 0.1, 0.7, 9.81
    impacts, speeds, t_rest = bounce_events(h0, r, e, g)
    t0 = np.sqrt(2 * (h0 - r) / g)
    assert impacts[0] == pytest.approx(t0)
    assert speeds[0] == pytest.approx(e * g * t0)
    # the geometric series of bounce durations sums to t_rest
    assert impacts[-1] == pytest.approx(t_rest, rel=1e-6)


def test_reference_never_below_ground():
    tr = bouncing_sphere_reference(rate_hz=2000)
    assert tr[:, 2].min() >= 0.1 - 1e-12


@pytest.mark.parametrize("rate", [24.0, 240.0, 1000.0])
def test_event_driven_matches_closed_form_at_any_rate(rate):
    ref = bouncing_sphere_reference(rate_hz=rate)
    sim = simulate_event_driven([Body((0, 1, 0), 0.1, restitution=0.7)], 3.0, rate_hz=rate)
    assert trajectory_rmse(sim, ref) < 1e-9
    assert max_penetration_plane(sim, [0.1]) == 0.0


def test_event_driven_handles_sideways_throw_and_zero_restitution():
    bodies = [Body((0, 0.5, 0), 0.05, velocity=(2.0, 3.0, -1.0), restitution=0.0)]
    sim = simulate_event_driven(bodies, 2.0)
    assert max_penetration_plane(sim, [0.05]) == 0.0
    assert sim[-1, 2] == pytest.approx(0.05)          # ends resting in contact
    assert sim[-1, 1] > 0.5                           # moved sideways while airborne


def test_event_driven_rejects_start_inside_ground():
    with pytest.raises(ValueError):
        simulate_event_driven([Body((0, 0.05, 0), 0.1)], 1.0)


def test_naive_euler_sinks_and_benchmark_rejects_it():
    ref = bouncing_sphere_reference()
    naive = simulate_naive_euler([Body((0, 1, 0), 0.1)], 3.0)
    axis = score_trajectory(naive, ref, [0.1], 0.1)
    assert axis.metrics["max_penetration_m"] > 0.01
    assert not axis.gates["no_interpenetration"]


def test_rmse_resamples_candidate_timeline():
    ref = bouncing_sphere_reference(rate_hz=240)
    fine = bouncing_sphere_reference(rate_hz=4800)
    assert trajectory_rmse(fine, ref) < 1e-3


def test_trajectory_validation():
    ref = bouncing_sphere_reference()
    with pytest.raises(ValueError):
        trajectory_rmse(ref[:10], ref)                # does not cover the span
    with pytest.raises(ValueError):
        trajectory_rmse(ref[:, :3], ref)              # malformed columns


def test_body_starting_at_rest_on_the_ground_stays_there():
    sim = simulate_event_driven([Body((0, 0.1, 0), 0.1)], 1.0)
    assert np.allclose(sim[:, 2], 0.1)


def test_simultaneous_impacts_all_bounce():
    bodies = [Body((0, 1, 0), 0.1, restitution=0.7), Body((1, 1, 0), 0.1, restitution=0.7)]
    sim = simulate_event_driven(bodies, 3.0)
    ref = bouncing_sphere_reference(x=1.0)
    assert max_penetration_plane(sim, [0.1, 0.1]) == 0.0
    assert trajectory_rmse(sim[:, [0, 4, 5, 6]], ref) < 1e-9
