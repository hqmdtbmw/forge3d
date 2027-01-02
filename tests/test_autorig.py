"""Auto-rig: fit a skeleton to an unlabelled body mesh, skin it, and walk it."""

import numpy as np
import pytest

from forge.animate.autorig import (body_mesh, check_motion, deformation_error, fit, joint_error, skin_weights,
                                   variant)
from forge.animate.motion import jump, walk
from forge.animate.skeleton import Biped


@pytest.fixture(scope="module")
def long_legs():
    truth = variant(leg=1.12, torso=0.9)
    V, F, parts = body_mesh(truth, noise=0.001, seed=1, with_parts=True)
    V[:, 1] -= V[:, 1].min()
    fitted, info = fit(V, samples=500)
    return truth, V, parts, fitted


def test_fit_finds_the_skeleton_of_a_body_with_other_proportions(long_legs):
    truth, V, parts, fitted = long_legs
    before = joint_error(Biped(truth.height), truth)
    after = joint_error(fitted, truth)
    assert before["max_cm"] > 8
    assert after["max_cm"] < 2.0 and after["mean_cm"] < 1.0


def test_the_fitted_rig_walks_and_jumps_without_defects(long_legs):
    truth, V, parts, fitted = long_legs
    for m in (walk(fitted, seconds=1.0), jump(fitted, seconds=2.5)):
        r = check_motion(V, fitted, m, every=4)
        assert r["joint_defects"] == 0 and r["mesh_through_floor_frames"] == 0, r


def test_the_fitted_rig_moves_the_mesh_closer_to_where_the_body_goes(long_legs):
    truth, V, parts, fitted = long_legs
    m = walk(truth, seconds=1.0)
    before = deformation_error(V, parts, truth, Biped(truth.height), m, every=8)
    after = deformation_error(V, parts, truth, fitted, m, every=8)
    assert after["p95_cm"] < 0.6 * before["p95_cm"], (before, after)


def test_weights_are_normalised_sparse_and_never_cross_the_legs(long_legs):
    truth, V, parts, fitted = long_legs
    bones, W = skin_weights(V, fitted)
    assert np.allclose(W.sum(1), 1) and ((W > 0).sum(1) <= 4).all()
    from forge.animate.skin import rest_joints
    j = rest_joints(fitted)
    low_left = (V[:, 1] < j["pelvis"][1]) & (V[:, 2] > j["pelvis"][2])
    right_bones = [k for k, (p, _) in enumerate(bones) if p.startswith("r_")]
    assert W[np.ix_(low_left, right_bones)].max() == 0
