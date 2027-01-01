import json
from pathlib import Path

import numpy as np
import pytest

from forge.imageio import write_png
from forge.perfect import defects as D
from forge.perfect import perfect
from forge.perfect.repair import auto_camera, settle
from forge.render.scene import Camera, Material, Plane, Scene, Sphere

ROOT = Path(__file__).resolve().parent.parent


def small(scene_dict):
    scene_dict = json.loads(json.dumps(scene_dict))
    scene_dict["camera"].update(width=48, height=36)
    return Scene.from_dict(scene_dict)


def test_rubbish_scene_is_repaired_to_the_perfection_gate():
    data = json.loads((ROOT / "examples/perfect/rubbish.json").read_text())
    res = perfect(small(data), budget_seconds=60)
    kinds = {d.kind for d in res.defects_found}
    assert {"no_ground", "interpenetration", "impossible_material", "off_frame", "exposure"} <= kinds
    assert res.passed and res.shot_score == pytest.approx(100.0)
    assert res.remaining == []
    # the finished scene really is clean, checked independently of the loop
    assert D.detect_geometry(res.scene) == []
    assert D.detect_materials(res.scene) == []
    assert D.detect_camera(res.scene) == []


def test_settle_drops_floating_and_sunken_objects_to_rest():
    sc = Scene(materials=[Material((0.5, 0.5, 0.5))], planes=[Plane()],
               spheres=[Sphere((0, 3.0, 0), 0.3), Sphere((2, -0.2, 0), 0.3)])
    assert {d.kind for d in D.detect_geometry(sc)} == {"interpenetration"}
    out, log = settle(sc)
    assert len(log) == 2
    assert D.detect_geometry(out) == []
    assert [s.center[1] for s in out.spheres] == pytest.approx([0.3, 0.3])


def test_settle_rolls_an_off_centre_sphere_off_but_keeps_a_cradled_one():
    # three touching spheres in a triangle, a fourth dropped over the middle: cradled, stays on top
    r = 0.5
    tri = [Sphere((0, r, 0), r), Sphere((2 * r, r, 0), r), Sphere((r, r, r * np.sqrt(3)), r)]
    centre = (r, 3.0, r * np.sqrt(3) / 3)
    out, _ = settle(Scene(planes=[Plane()], spheres=tri + [Sphere(centre, r)]))
    assert out.spheres[3].center[1] > 2 * r          # rests on the three
    assert D.detect_geometry(out) == []
    # one sphere dropped slightly off-centre onto another: rolls off to the ground
    out2, _ = settle(Scene(planes=[Plane()], spheres=[Sphere((0, r, 0), r), Sphere((0.2, 3.0, 0), r)]))
    assert out2.spheres[1].center[1] == pytest.approx(r)
    assert D.detect_geometry(out2) == []


def test_auto_camera_finds_a_view_that_shows_every_object():
    sc = Scene(camera=Camera(width=48, height=36), materials=[Material((0.5, 0.5, 0.5))], planes=[Plane()],
               spheres=[Sphere((0, 0.6, 0), 0.6), Sphere((-0.9, 0.15, -0.9), 0.15)])
    out, log = auto_camera(sc)
    assert log and D.detect_camera(out) == []


def test_exposure_and_noise_are_brought_to_target():
    sc = Scene(camera=Camera(width=48, height=36), materials=[Material((0.6, 0.5, 0.4))], planes=[Plane()],
               spheres=[Sphere((0, 0.5, 0), 0.5)], environment=(0.02, 0.02, 0.02))
    res = perfect(sc, budget_seconds=60)
    assert res.passed
    mean, clipped = D.exposure_stats(res.image, D.subject_mask(res.scene))
    assert D.EXPOSURE_RANGE[0] <= mean <= D.EXPOSURE_RANGE[1] and clipped <= D.CLIP_MAX
    assert res.axes["noise"] == 1.0


def test_a_clean_shot_is_left_alone():
    sc = Scene(camera=Camera(position=(1.6, 0.9, 2.6), look_at=(0, 0.5, 0), width=48, height=36),
               materials=[Material((0.6, 0.5, 0.4))], planes=[Plane()], spheres=[Sphere((0, 0.5, 0), 0.5)],
               environment=(0.35, 0.35, 0.35))
    res = perfect(sc, keep_camera=True)
    assert res.passed
    assert not any(r.startswith(("camera", "object", "material", "added")) for r in res.repairs)


def test_an_impossible_budget_fails_honestly():
    data = json.loads((ROOT / "examples/perfect/rubbish.json").read_text())
    res = perfect(small(data), budget_seconds=0.01)
    assert not res.passed and res.shot_score == 0.0


def test_png_writer(tmp_path):
    p = tmp_path / "x.png"
    write_png(p, np.full((4, 5, 3), 0.18))
    b = p.read_bytes()
    assert b[:8] == b"\x89PNG\r\n\x1a\n" and b[16:24] == (5).to_bytes(4, "big") + (4).to_bytes(4, "big")


@pytest.mark.parametrize("env, albedo", [
    ((0.0, 0.0, 0.0), (0.5, 0.5, 0.5)),        # no light at all
    ((0.3, 0.3, 0.3), (0.900001, 0.5, 0.5)),   # albedo a hair over the limit
    ((0.3, 0.3, 0.3), (0.05, 0.1, 0.9)),       # saturated colour that clips in one channel
])
def test_edge_case_inputs_still_reach_the_gate(env, albedo):
    sc = Scene(camera=Camera(width=48, height=36), materials=[Material(albedo)], planes=[Plane()],
               spheres=[Sphere((0, 0.5, 0), 0.5)], environment=env)
    res = perfect(sc)
    assert res.passed, [d.detail for d in res.remaining]


@pytest.mark.parametrize("max_spp", [8, 24])
def test_max_spp_caps_every_render(monkeypatch, max_spp):
    import forge.perfect.loop as loop
    seen = []
    real = loop.render

    def spy(scene, spp=64, **kw):
        seen.append(spp)
        return real(scene, spp=spp, **kw)

    monkeypatch.setattr(loop, "render", spy)
    sc = Scene(camera=Camera(width=32, height=24), materials=[Material((0.6, 0.5, 0.4))], planes=[Plane()],
               spheres=[Sphere((0, 0.5, 0), 0.5)])
    res = loop.perfect(sc, max_spp=max_spp)
    assert res.spp <= max_spp
    assert max(seen) <= max_spp
    # each progressive pass renders two halves; no pass may exceed the cap in total
    assert all(2 * s <= max_spp for s in seen[-2:])


def test_locked_camera_is_never_moved_and_infeasibility_is_reported():
    cam = Camera(position=(5, 1, 0), look_at=(10, 1, 0), width=48, height=36)   # looking away from everything
    sc = Scene(camera=cam, materials=[Material((0.6, 0.5, 0.4))], planes=[Plane()],
               spheres=[Sphere((0, 0.5, 0), 0.5)])
    res = perfect(sc, keep_camera=True)
    assert res.scene.camera.position == cam.position and res.scene.camera.look_at == cam.look_at
    assert not res.passed
    assert "locked_choice_infeasible" in {d.kind for d in res.remaining}
    assert res.to_dict()["locked"] == {"camera": True}
    # the same scene with an advisory camera is repaired
    assert perfect(sc, keep_camera=False).passed
