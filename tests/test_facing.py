"""A character walking any direction skins exactly like one walking along +x."""

import numpy as np
import pytest

from forge.animate.motion import turned, walk
from forge.animate.skeleton import Biped
from forge.animate.skin import bind, deform, mannequin, surface_report


@pytest.fixture(scope="module")
def rig():
    b = Biped()
    return b, bind(mannequin(b), b), walk(b, seconds=1.5)


@pytest.mark.parametrize("yaw", [np.pi / 2, np.pi, 2.2, -0.7])
def test_a_turned_walk_deforms_the_mesh_as_the_same_walk_turned(rig, yaw):
    b, bound, m = rig
    mt = turned(m, yaw, offset=(3.0, -2.0))
    c, s = np.cos(yaw), np.sin(yaw)
    R = np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
    o = np.array([3.0, 0.0, -2.0])
    for f in (0, 60, 123):
        ref = [V @ R.T + o for V in deform(bound, {k: v[f] for k, v in m.joints.items()}, b)]
        got = deform(bound, {k: v[f] for k, v in mt.joints.items()}, b, mt.facing)
        assert max(np.abs(x - y).max() for x, y in zip(got, ref)) < 1e-9


def test_a_turned_walk_passes_the_surface_checks(rig):
    b, bound, m = rig
    r = surface_report(bound, turned(m, np.pi / 2), every=10)
    assert r["passed"], r["defect_frames"]


def test_facing_may_change_per_frame(rig):
    b, bound, m = rig
    mt = turned(m, 0.4)
    per = np.repeat(mt.facing[None], len(m.t), axis=0)
    one = deform(bound, {k: v[50] for k, v in mt.joints.items()}, b, mt.facing)
    from forge.animate.skin import facing_at
    mt.facing = per
    two = deform(bound, {k: v[50] for k, v in mt.joints.items()}, b, facing_at(mt, 50))
    assert max(np.abs(x - y).max() for x, y in zip(one, two)) == 0
