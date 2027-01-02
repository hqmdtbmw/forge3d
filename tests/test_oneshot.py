import runpy
from pathlib import Path

import numpy as np
import pytest

from forge.act import ActionError, apply, timed_apply
from forge.export import read_glb, round_trip, to_glb
from forge.oneshot import run
from forge.perfect import defects as D
from forge.render.scene import Box, Camera, Material, Plane, Scene, Sphere

ROOT = Path(__file__).resolve().parent.parent
ASSETS = runpy.run_path(str(ROOT / "examples/distill/make_assets.py"))


def scene():
    return Scene(camera=Camera(position=(1.6, 0.9, 2.6), look_at=(0, 0.4, 0), width=64, height=48),
                 materials=[Material((0.7, 0.3, 0.2)), Material((0.5, 0.5, 0.5)), Material((0.1, 0.2, 0.7))],
                 spheres=[Sphere((0, 0.5, 0), 0.5, 0), Sphere((0.9, 0.2, 0.3), 0.2, 2)],
                 planes=[Plane(material=1)], environment=(0.4, 0.4, 0.4))


def test_glb_is_a_valid_container_and_round_trips():
    sc = scene()
    glb = to_glb(sc)
    gltf, prims = read_glb(glb)
    assert gltf["asset"]["version"] == "2.0" and len(prims) == 3
    q = round_trip(sc, glb, width=64, height=48)
    assert q["passed"], q
    with pytest.raises(ValueError):
        read_glb(glb[:-4])   # truncated file is refused, not half-read


def test_glb_keeps_boxes_and_colours():
    sc = Scene(camera=Camera(position=(2, 1.5, 2.5), look_at=(0, 0.3, 0), width=48, height=36),
               materials=[Material((0.2, 0.6, 0.3))], boxes=[Box((0, 0.3, 0), (0.3, 0.3, 0.3))])
    assert round_trip(sc, to_glb(sc), width=48, height=36)["passed"]


@pytest.mark.parametrize("cmd, check", [
    ("make the big ball blue", lambda s: np.allclose(s.materials[s.spheres[0].material].albedo, (0.10, 0.25, 0.70))),
    ("ball 2 bigger", lambda s: s.spheres[1].radius == pytest.approx(0.25)),
    ("move the small ball left 0.3", lambda s: s.spheres[1].center[0] == pytest.approx(0.6)),
    ("add a yellow ball", lambda s: len(s.spheres) == 3),
    ("remove the small ball", lambda s: len(s.spheres) == 1),
    ("brighter", lambda s: s.environment[0] == pytest.approx(0.56)),
    ("make the big ball gold", lambda s: s.materials[s.spheres[0].material].metallic == 1.0),
    ("make the small ball shiny", lambda s: s.materials[s.spheres[1].material].roughness == pytest.approx(0.12)),
    ("make the big ball matte", lambda s: not s.materials[s.spheres[0].material].is_pbr),
])
def test_typed_adjustments_apply_and_stay_physically_valid(cmd, check):
    out, msg = apply(scene(), cmd)
    assert check(out), msg
    assert D.detect_geometry(out) == []      # the engine re-settles after every edit


def test_enlarging_a_ball_lifts_it_out_of_the_floor():
    out, _ = apply(scene(), "ball 1 bigger by 2")
    s = out.spheres[0]
    assert s.radius == pytest.approx(1.0) and s.center[1] == pytest.approx(1.0)


def test_unclear_or_unknown_edits_are_refused_not_guessed():
    with pytest.raises(ActionError):
        apply(scene(), "make it red")          # two balls: which one?
    with pytest.raises(ActionError):
        apply(scene(), "do a backflip")
    with pytest.raises(ActionError):
        apply(scene(), "ball 7 bigger")


def test_typing_latency_is_instant():
    ms = [timed_apply(scene(), c)[3] for c in ["make the big ball red", "ball 2 bigger", "brighter"]]
    assert max(ms) < 100


def test_oneshot_report_measures_what_exists_and_fails_closed_on_the_rest(tmp_path):
    ASSETS["write_obj"](tmp_path / "props.obj", [
        ("ball", *ASSETS["uv_sphere"]((0, 0.5, 0), 0.5, 96, 48)),
        ("marble", *ASSETS["uv_sphere"]((-0.8, 0.2, 0.5), 0.2, 48, 24)),
    ])
    rep = run(tmp_path / "props.obj", width=64, height=48)
    g = rep["gates"]
    assert g["time_to_alive"]["passed"] and g["typing_latency"]["passed"] and g["export_fidelity"]["passed"]
    assert g["animation_defects"]["passed"]            # measured on the engine's biped
    for k in ("identity_vs_reference", "character_rig_binding", "weak_model_one_shot"):
        assert g[k]["status"] == "UNVERIFIED" and not g[k]["passed"]
    assert rep["one_shot_passed"] is False


def test_the_last_colour_or_finish_word_is_the_one_asked_for():
    s = scene()
    s, _ = apply(s, "make the big ball gold")
    s, msg = apply(s, "make the gold ball red")            # 'gold' names the ball, 'red' is the ask
    m = s.materials[s.spheres[0].material]
    assert m.albedo == (0.75, 0.12, 0.10) and m.metallic == 1.0, msg   # colour changed, finish kept
    s, _ = apply(s, "make the small ball shiny")
    s, msg = apply(s, "make the shiny ball matte")
    assert not s.materials[s.spheres[1].material].is_pbr, msg


def test_bake_ignores_materials_no_object_uses():
    from forge.runtime import bake
    s = scene()
    s, _ = apply(s, "make the big ball gold")
    s, _ = apply(s, "make the big ball matte")             # the gold material is left unused
    bake(s, samples=4)                                     # must not refuse the scene
