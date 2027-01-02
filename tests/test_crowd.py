"""Many characters in one scene: persistent records, no body contact, defect-free walks."""

import numpy as np
import pytest

from forge.animate.crowd import JOINTS, Character, Crowd, _capsules_local, scene
from forge.animate.defects import detect
from forge.animate.drape import _bone_for
from forge.animate.motion import walk
from forge.animate.skin import body_capsules, bone_transforms, rest_joints


@pytest.fixture(scope="module")
def planned():
    c = scene(50, seed=3)
    before = c.touches(every=4)
    r = c.plan()
    return c, before, r


def test_a_pose_is_the_characters_own_walk_placed_on_its_lane():
    c = scene(6, seed=1, seconds=4.0)
    i = 2
    ch = c.chars[i]
    m = walk(ch.body, speed=ch.speed, step=ch.step, seconds=4.0, fps=c.fps)
    R = c._rot[i]
    for f in (40, 200, 400):
        want = np.stack([m.joints[k][f] for k in JOINTS]) @ R.T + np.array([ch.origin[0], 0, ch.origin[1]])
        assert np.abs(c.pose(f, [i])[0] - want).max() < 1e-9


def test_capsules_follow_the_bodys_own_bones():
    # in the character's own frame (bone_transforms fixes each bone's twist by +x, the
    # way a character faces before it is placed on its lane)
    c = scene(3, seed=2, seconds=2.0)
    ch = c.chars[0]
    b = ch.body
    m = walk(b, speed=ch.speed, step=ch.step, seconds=2.0, fps=c.fps)
    rest = rest_joints(b)
    for f in (30, 111):
        now = {k: m.joints[k][f] for k in JOINTS}
        tr = bone_transforms(now, rest, b)
        ends, _ = _capsules_local(np.stack([now[k] for k in JOINTS]), b)
        for k, (name, a, cc, r0, r1) in enumerate(body_capsules(b)):
            R, p0, p1 = tr[_bone_for(name)]
            assert np.abs(ends[k, 0] - ((a - p0) @ R.T + p1)).max() < 1e-9
            assert np.abs(ends[k, 1] - ((cc - p0) @ R.T + p1)).max() < 1e-9


def test_planning_removes_every_body_contact(planned):
    c, before, r = planned
    assert before["touching_pairs"] > 5
    assert r["unplaced"] == []
    after = c.touches(every=1)
    assert after["touching_pairs"] == 0 and after["frames_with_contact"] == 0


def test_every_character_keeps_a_walk_with_no_defects(planned):
    c, _, _ = planned
    for i in range(0, 50, 10):
        assert detect(c.motion(i)) == []


def test_the_same_scene_gives_the_same_poses_and_records_its_decisions(planned):
    c, _, _ = planned
    again = scene(50, seed=3)
    again.plan()
    assert again.digest() == c.digest()
    assert [h["decision"] for h in c.chars[0].history] == ["go"]
    assert any(h["decision"] == "yield" and h["yields_to"] for ch in c.chars for h in ch.history)


def test_a_character_can_be_taken_out_alone(planned):
    c, _, _ = planned
    i = 17
    alone = Crowd([c.chars[i]], seconds=c.seconds, fps=c.fps)
    for f in (0, 333, 1200):
        assert np.abs(alone.pose(f)[0] - c.pose(f, [i])[0]).max() < 1e-12
