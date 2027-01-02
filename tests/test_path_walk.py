"""Walking a curved path: planted feet never slide, and the skinned body stays whole."""

import pytest

from forge.animate.path import circle, root_following, s_curve, summary, walk_path
from forge.animate.skeleton import Biped
from forge.animate.skin import bind, mannequin, surface_report


@pytest.mark.parametrize("path", [circle(1.5, 0.5), s_curve()], ids=["tight circle", "S-curve"])
def test_planted_steps_follow_a_curve_without_defects(path):
    b = Biped()
    before = summary(root_following(b, path))
    after = summary(walk_path(b, path))
    assert before["defects"]["foot_slide"]["frames"] > 500
    assert after["passed"], after
    r = surface_report(bind(mannequin(b), b), walk_path(b, path), every=12)
    assert r["passed"], r["defect_frames"]


def test_a_stride_longer_than_the_legs_can_reach_is_refused():
    with pytest.raises(ValueError):
        walk_path(Biped(), s_curve(), step=1.6)
