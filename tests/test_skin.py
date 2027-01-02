"""Binding a separate-part character to the skeleton, and surface defects."""

import numpy as np
import pytest

from forge.animate.motion import jump, walk
from forge.animate.skeleton import Biped
from forge.animate.skin import BoundPart, bind, deform, mannequin, rest_joints, surface_report


@pytest.fixture(scope="module")
def bound():
    b = Biped()
    return b, bind(mannequin(b), b)


def test_parts_bind_to_the_right_bones(bound):
    b, bd = bound
    bones = {p.name: p.bone for p in bd}
    assert bones["body_torso"] == ("pelvis", "chest") and bones["shirt"] == ("pelvis", "chest")
    assert bones["body_l_shin"] == ("l_knee", "l_ankle") and bones["body_r_foot"] == ("r_ankle", "r_toe")
    assert bones["body_head"] == ("chest", "head")


@pytest.mark.parametrize("make", [walk, jump])
def test_walk_and_jump_move_the_character_with_zero_surface_defects(bound, make):
    b, bd = bound
    r = surface_report(bd, make(b))
    assert r["passed"], r


def test_rest_pose_is_reproduced_exactly(bound):
    b, bd = bound
    V = deform(bd, rest_joints(b), b)
    for p, v in zip(bd, V):
        assert np.allclose(v, p.vertices, atol=1e-12)


def _rebind(bd, name, bone):
    return [BoundPart(p.name, p.vertices, p.faces, bone if p.name == name else p.bone, p.garment) for p in bd]


def test_garment_on_the_wrong_bone_is_caught(bound):
    b, bd = bound
    r = surface_report(_rebind(bd, "shirt", ("l_hip", "l_knee")), walk(b, seconds=2.0))
    assert r["defect_frames"]["cloth_through_body"] > 0


def test_foot_following_the_shin_goes_through_the_floor(bound):
    b, bd = bound
    r = surface_report(_rebind(bd, "body_l_foot", ("l_knee", "l_ankle")), walk(b, seconds=2.0))
    assert r["defect_frames"]["ground_penetration"] > 0


def test_a_part_on_the_other_leg_tears_the_joint(bound):
    b, bd = bound
    r = surface_report(_rebind(bd, "body_l_foot", ("r_ankle", "r_toe")), walk(b, seconds=2.0))
    assert r["defect_frames"]["torn_joint"] > 0


def test_naive_blended_skinning_across_the_knee_changes_volume(bound):
    """Linear-blend weights smeared along the whole thigh (a common auto-weighting
    result) shrink the thigh when the knee bends; the volume check catches it."""
    b, bd = bound
    out = []
    j = rest_joints(b)
    for p in bd:
        if p.name == "body_l_thigh":
            s = np.clip((j["l_hip"][1] - p.vertices[:, 1]) / b.thigh, 0, 1)   # 0 at the hip, 1 at the knee
            W = np.column_stack([1 - 0.5 * s, 0.5 * s])
            p = BoundPart(p.name, p.vertices, p.faces, p.bone, p.garment,
                          blend=([("l_hip", "l_knee"), ("l_knee", "l_ankle")], W))
        out.append(p)
    r = surface_report(out, walk(b, seconds=2.0))
    assert r["defect_frames"]["volume_change"] > 0


def test_a_blended_part_following_the_other_leg_tears_the_joint(bound):
    b, bd = bound
    out = []
    for p in bd:
        if p.name == "body_l_foot":
            p = BoundPart(p.name, p.vertices, p.faces, p.bone, p.garment,
                          blend=([("r_ankle", "r_toe")], np.ones((len(p.vertices), 1))))
        out.append(p)
    r = surface_report(out, walk(b, seconds=2.0))
    assert r["defect_frames"]["torn_joint"] > 0


def test_garment_just_outside_a_coarse_body_is_not_called_inside():
    """An octahedron body with a point just outside a face centre: nearest-vertex normals
    would call it inside; the closest-face test does not."""
    from forge.animate.skin import _nearest_face, _signed_to_faces
    V = np.array([[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]], float)
    F = np.array([[0, 2, 4], [2, 1, 4], [1, 3, 4], [3, 0, 4], [2, 0, 5], [1, 2, 5], [3, 1, 5], [0, 3, 5]])
    P = np.array([[1, 1, 1]]) / 3 * 1.05
    f = _nearest_face(P, V, F)
    assert _signed_to_faces(P, V, F, f)[0] > 0
    assert _signed_to_faces(np.array([[0.1, 0.1, 0.1]]), V, F, _nearest_face(np.array([[0.1, 0.1, 0.1]]), V, F))[0] < 0
