"""Metal and glossy spheres in the baked runtime and the movie path: a view-dependent
bake, checked against the path tracer (the reference with the same BRDF)."""

import numpy as np
import pytest

from forge.compile import _with_camera, orbit_camera
from forge.render.pathtracer import render
from forge.render.scene import Camera, Material, Plane, Scene, Sphere
from forge.runtime import BakeUnsupported, FastRuntime, bake, load_package, render_baked, save_package
from forge.score import delta_e2000, ssim


def scene(w=64, h=36, metal=1.0, rough=0.4, base=(1.0, 0.77, 0.34)):
    return Scene(camera=Camera(position=(1.6, 0.9, 2.6), look_at=(0, 0.45, 0), width=w, height=h),
                 materials=[Material(base, metal, rough), Material((0.5, 0.5, 0.5)), Material((0.7, 0.25, 0.2))],
                 spheres=[Sphere((0, 0.5, 0), 0.5, 0), Sphere((0.85, 0.22, 0.45), 0.22, 2)],
                 planes=[Plane(material=1)], environment=(0.9, 0.93, 1.0))


@pytest.fixture(scope="module")
def gold():
    sc = scene()
    return sc, bake(sc, samples=32, view_samples=16, view_res=((12, 24), (6, 12)))


def test_gold_matches_the_path_tracer_from_several_views(gold):
    sc, b = gold
    rt = FastRuntime(sc, b)
    for ang in (0, 150):
        cam = orbit_camera(sc, ang)
        ref = render(_with_camera(sc, cam), spp=256, seed=2, pixel_centres=True)
        img = rt.render(cam)
        assert delta_e2000(img, ref) < 1.0
        assert ssim(img, render_baked(sc, b, camera=cam)) > 0.999      # fast path = reference runtime


def test_native_runtime_matches_python_on_gold(gold):
    from forge.runtime_native import NativeRuntime, load
    if load() is None:
        pytest.skip("no C compiler on this machine")
    sc, b = gold
    fr = FastRuntime(sc, b)
    nr = NativeRuntime(fr, threads=2)
    for ang in (30, 200):
        cam = orbit_camera(sc, ang)
        a = fr.render_srgb8(cam).astype(float) / 255
        n = nr.render_srgb8(cam).astype(float) / 255
        assert ssim(a, n) > 0.999
        assert np.mean(np.abs(a - n) > 2 / 255) < 5e-3


def test_view_tables_survive_the_package(gold, tmp_path):
    sc, b = gold
    save_package(tmp_path / "pkg", sc, b)
    sc2, b2 = load_package(tmp_path / "pkg")
    assert b2["views"][0] is not None and b2["views"][1] is None
    assert np.array_equal(b2["views"][0], b["views"][0])


def test_a_metal_ground_is_still_refused():
    sc = scene()
    sc.materials[1] = Material((0.9, 0.9, 0.9), 1.0, 0.2)
    with pytest.raises(BakeUnsupported):
        bake(sc, samples=4)
