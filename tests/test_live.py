"""The living world: one state, alive, instant camera, infinite zoom."""

from dataclasses import replace

import numpy as np
import pytest

import forge.live as L
from forge.reference.drop import bouncing_sphere_height
from forge.render.scene import Camera, Material, Plane, Scene, Sphere


def test_white_ball_alone_in_the_sky_is_lit_exactly_by_the_sky():
    sc = Scene(camera=Camera(position=(0, 0, 3), look_at=(0, 0, 0), width=24, height=24),
               materials=[Material((1.0, 1.0, 1.0))], spheres=[Sphere((0, 0, 0), 1.0, 0)], environment=(0.6, 0.6, 0.6))
    img = L.render_live(sc)
    assert np.allclose(img, 0.6)


def test_native_view_matches_the_numpy_reference():
    view = L.LiveView()
    if view.backend != "native":
        pytest.skip("no C compiler")
    w = L._demo_world(160, 90)
    for _ in range(30):
        w.step(1 / 60)
    a = L.to_srgb8(L.render_live(w.scene)).astype(int)
    b = view.srgb8(w.scene).astype(int)
    assert np.abs(a - b).max() <= 1


def test_live_physics_matches_the_closed_form_bounce():
    sc = Scene(materials=[Material((0.5, 0.5, 0.5))], spheres=[Sphere((0, 1.0, 0), 0.1, 0)], planes=[Plane(material=0)])
    w = L.World(sc, restitution=0.7)
    ys, ts = [], []
    for _ in range(180):
        w.step(1 / 60)
        ys.append(w.scene.spheres[0].center[1]); ts.append(w.t)
    ref = bouncing_sphere_height(np.array(ts), 1.0, 0.1, 0.7, 9.81)
    assert np.abs(np.array(ys) - ref).max() < 1e-9


def test_world_is_alive_and_replays_identically():
    g = L.gate_alive(seconds=1.0)
    assert g["passed"], g


def test_teleport_arrives_at_exactly_the_fresh_start_state():
    view = L.LiveView()
    g = L.gate_instant_camera(view, n=21, width=160, height=90)
    assert g["arrivals_identical_to_fresh_start"] == "2/2", g


def test_zoom_from_100_m_to_1_cm_has_no_pops():
    g = L.gate_infinite_zoom(L.LiveView(), frames=120, width=96, height=54)
    assert g["passed"], g


def test_an_edit_shows_on_the_next_frame():
    g = L.gate_edit_propagates(L.LiveView())
    assert g["passed"], g


def test_live_shading_is_invisible_against_the_film():
    g = L.gate_quality_vs_film(spp=256)
    assert g["delta_e2000"] < 1.0 and g["ssim"] > 0.98, g


def test_a_ball_starting_on_the_ground_stays_on_it():
    sc = Scene(materials=[Material((0.5, 0.5, 0.5))], spheres=[Sphere((0, 0.2, 0), 0.2, 0)], planes=[Plane(material=0)])
    w = L.World(sc)
    for _ in range(120):
        w.step(1 / 60)
    assert w.scene.spheres[0].center[1] == pytest.approx(0.2, abs=1e-12)


def test_removing_a_ball_keeps_each_survivor_its_own_motion():
    sc = Scene(materials=[Material((0.5, 0.5, 0.5)), Material((0.6, 0.2, 0.2))],
               spheres=[Sphere((-1, 0.3, 0), 0.3, 1), Sphere((1, 2.0, 0), 0.2, 0), Sphere((0, 0.25, 1), 0.25, 0)],
               planes=[Plane(material=0)])
    w = L.World(sc)
    w.step(0.2)                              # ball 2 is falling, balls 1 and 3 rest
    v2 = w.vel[1].copy()
    w.edit("remove ball 1")
    assert np.allclose(w.vel[0], v2) and not w.resting[0]      # the falling ball is still falling
    assert w.resting[1]


def test_a_geometry_edit_does_not_teleport_other_falling_balls():
    sc = Scene(materials=[Material((0.5, 0.5, 0.5))],
               spheres=[Sphere((0, 0.3, 0), 0.3, 0), Sphere((1.5, 3.0, 0), 0.2, 0)], planes=[Plane(material=0)])
    w = L.World(sc)
    w.step(0.1)
    y = w.scene.spheres[1].center[1]
    w.edit("move ball 1 right 0.3")
    assert w.scene.spheres[1].center[1] == pytest.approx(y)      # still in the air, where it was
