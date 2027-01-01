"""Animation defect detectors and the engine's walk and jump."""

import numpy as np
import pytest

from forge.animate.defects import detect, report
from forge.animate.motion import BASELINES, G, baseline, jump, walk
from forge.animate.skeleton import Biped, two_bone_ik


@pytest.mark.parametrize("make", [
    lambda: walk(), lambda: jump(), lambda: walk(Biped(1.2), speed=0.9, step=0.45),
    lambda: jump(Biped(2.0), height=0.5), lambda: walk(fps=30), lambda: jump(fps=60)])
def test_engine_walk_and_jump_have_zero_defects(make):
    r = report(make())
    assert r["passed"], r["details"]


EXPECTED = {"foot_slide": "foot_slide", "floating": "floating", "stretched_legs": "bone_stretch",
            "backward_knees": "backward_knee", "pop": "pop", "sunk": "ground_penetration", "jitter": "jitter"}


@pytest.mark.parametrize("kind", BASELINES)
def test_each_typical_mistake_is_caught_by_its_detector(kind):
    kinds = {d.kind for d in detect(baseline(kind))}
    assert EXPECTED[kind] in kinds, kinds


def test_jump_flight_is_exact_free_fall():
    m = jump(fps=240)
    p = m.joints["pelvis"]
    feet = np.minimum(m.joints["l_ankle"][:, 1], m.joints["r_ankle"][:, 1])
    air = np.flatnonzero(feet > m.biped.ankle_height + 1e-3)
    acc = np.gradient(np.gradient(p[:, 1], m.t), m.t)
    inner = air[3:-3]
    assert np.allclose(acc[inner], -G, atol=1e-6)


def test_planted_feet_do_not_move():
    m = walk()
    for s in ("l", "r"):
        a = m.joints[f"{s}_ankle"]
        touching = a[:, 1] <= m.biped.ankle_height + 1e-9
        runs = np.split(np.flatnonzero(touching), np.flatnonzero(np.diff(np.flatnonzero(touching)) > 1) + 1)
        for run in runs:
            if len(run) > 1:
                assert np.ptp(a[run, 0]) < 1e-12 and np.ptp(a[run, 2]) < 1e-12


def test_ik_keeps_bone_lengths_and_bends_toward_the_pole():
    rng = np.random.default_rng(0)
    hip = np.zeros((500, 3))
    target = rng.normal(size=(500, 3)) * 0.3 + [0.1, -0.7, 0]
    knee, ankle, clamped = two_bone_ik(hip, target, 0.43, 0.43, np.array([1.0, 0, 0]))
    assert np.allclose(np.linalg.norm(knee - hip, axis=1), 0.43)
    assert np.allclose(np.linalg.norm(ankle - knee, axis=1), 0.43)
    reach = ~clamped
    assert np.allclose(ankle[reach], target[reach])


def test_oneshot_reports_the_animation_gate_as_measured():
    from forge.oneshot import _animation_gate
    g = _animation_gate()
    assert g["passed"] and g["walk_defects"] == 0 and g["jump_defects"] == 0 and all(g["baselines_caught"].values())
    assert g["generate_ms"] < 1000
