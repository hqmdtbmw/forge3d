import json
from pathlib import Path

import numpy as np
import pytest

from forge.graph_render import GraphScene, fit_camera, preview
from forge.render import Camera, Material, Scene, Sphere, render
from forge.scenegraph import compile_graph

ROOT = Path(__file__).resolve().parents[1]


def n(id, kind, params=None, inputs=()):
    return dict(id=id, kind=kind, params=params or {}, inputs=list(inputs))


def sphere_graph():
    return compile_graph(dict(version=1, nodes=[
        n("ball", "sphere", dict(center=[0, 0, 0], radius=.5)),
        n("red", "material", dict(albedo=[.7, .2, .1])),
        n("placed", "instance", dict(translation=[.1, 0, 0]), ["ball", "red"]),
        n("root", "group", inputs=["placed"])], outputs=["root"]))


def test_broad_phase_matches_reference_for_random_and_edge_rays():
    g = compile_graph((ROOT / "examples/semantic-scene.json").read_text())
    scene = GraphScene(g)
    rng = np.random.default_rng(817)
    o = rng.uniform(-.2, .2, (1500, 3))
    d = rng.normal(size=(1500, 3))
    o = np.vstack([o, [[0, 1, 0], [.03, 1, 0], [0, 0, 0], [.1, 0, 0]]])
    d = np.vstack([d, [[0, -1, 0], [0, -1, 0], [1, 0, 0], [0, 1, 0]]])
    fast_t, fast_i = scene.intersect(o, d)
    ref_t, ref_i = scene.intersect_reference(o, d)
    np.testing.assert_array_equal(fast_i, ref_i)
    np.testing.assert_allclose(fast_t, ref_t, atol=1e-12, rtol=1e-12)


def test_pathtracer_uses_same_graph_as_preview_and_matches_native_sphere():
    g = sphere_graph()
    camera = Camera(position=(.1, 0., 2.), look_at=(.1, 0., 0.), width=24, height=18)
    graph_scene = GraphScene(g, camera)
    native = Scene(camera=camera, materials=[Material((.7, .2, .1))],
                   spheres=[Sphere((.1, 0, 0), .5)])
    np.testing.assert_allclose(render(graph_scene, spp=2, seed=5, pixel_centres=True),
                               render(native, spp=2, seed=5, pixel_centres=True), atol=1e-12)
    image = preview(graph_scene)
    assert image.shape == (18, 24, 3) and np.isfinite(image).all()
    assert np.ptp(image[:, :, 0]) > .1


def test_bounds_and_portrait_camera():
    g = sphere_graph()
    lo, hi = g.bounds("placed")
    np.testing.assert_allclose(lo, [-.4, -.5, -.5])
    np.testing.assert_allclose(hi, [.6, .5, .5])
    cam = fit_camera(g, width=20, height=80)
    np.testing.assert_allclose(cam.look_at, [.1, 0, 0])
    assert np.linalg.norm(np.array(cam.position) - cam.look_at) > 4
    with pytest.raises(ValueError):
        fit_camera(g, width=0)


def test_invalid_render_outputs_and_rays():
    g = sphere_graph()
    doc = dict(version=1, nodes=[n("a", "sphere", dict(center=[0, 0, 0], radius=1))], outputs=["a"])
    with pytest.raises(ValueError, match="outputs must"):
        GraphScene(compile_graph(doc))
    scene = GraphScene(g)
    with pytest.raises(ValueError):
        scene.intersect([[0, 0, 0]], [[0, 0, 0]])
    with pytest.raises(ValueError):
        scene.normal([[20, 20, 20]], [0], [[0, 1, 0]])


def test_preview_pixels_are_identical_with_reference_intersector():
    g = compile_graph((ROOT / "examples/semantic-scene.json").read_text())
    scene = GraphScene(g, fit_camera(g, 40, 30))
    optimized = preview(scene)
    scene.intersect = scene.intersect_reference
    np.testing.assert_array_equal(optimized, preview(scene))


def test_ray_benchmark_gate():
    from forge.measure_graph import measure
    report = measure((ROOT / "examples/semantic-scene.json").read_text(), 24, 18, 1)
    assert report["passed"] and report["mismatched_hit_ids"] == 0
    assert report["max_t_error"] == 0
    assert "not full frame time" in report["scope"]
