import json
import shutil
from pathlib import Path

import numpy as np
import pytest

from forge.compile import orbit_camera
from forge.render.scene import Camera, Material, Plane, Scene, Sphere
from forge.runtime import FastRuntime, bake, render_baked
from forge.score import ssim


def scene(w=96, h=54):
    return Scene(camera=Camera(position=(1.6, 0.9, 2.6), look_at=(0, 0.4, 0), width=w, height=h),
                 materials=[Material((0.7, 0.3, 0.2)), Material((0.5, 0.5, 0.5))],
                 spheres=[Sphere((0, 0.5, 0), 0.5, 0), Sphere((0.8, 0.2, 0.3), 0.2, 0)],
                 planes=[Plane(material=1)], environment=(0.4, 0.4, 0.4))


def test_fast_runtime_matches_reference_runtime_from_many_views():
    sc = scene()
    b = bake(sc, samples=16)
    fr = FastRuntime(sc, b)
    for ang in (0, 45, 135, 250):
        cam = orbit_camera(sc, ang)
        assert ssim(fr.render(cam), render_baked(sc, b, camera=cam)) > 0.9999


def test_fast_runtime_handles_camera_close_to_a_sphere():
    sc = scene()
    b = bake(sc, samples=8)
    cam = Camera(position=(0.3, 0.6, 0.62), look_at=(0, 0.5, 0), width=48, height=27)
    assert ssim(FastRuntime(sc, b).render(cam), render_baked(sc, b, camera=cam)) > 0.999


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg not installed")
def test_movie_export_is_encoded_invisibly(tmp_path):
    from forge.movie import export_movie
    sc = scene(160, 90)
    b = bake(sc, samples=16)
    r = export_movie(sc, b, tmp_path / "m.mp4", seconds=1.0, fps=24, workers=2)
    assert r["frames"] == 24 and (tmp_path / "m.mp4").stat().st_size > 0
    assert r["encode_check"]["invisible"], r["encode_check"]
    assert r["realtime_factor"] > 0


def test_native_runtime_matches_python_runtime():
    from forge.runtime_native import NativeRuntime, load
    if load() is None:
        pytest.skip("no C compiler on this machine")
    sc = scene(160, 90)
    b = bake(sc, samples=16)
    fr = FastRuntime(sc, b)
    nr = NativeRuntime(fr)
    for ang in (0, 75, 160, 250):
        cam = orbit_camera(sc, ang)
        a = fr.render_srgb8(cam).astype(float) / 255
        n = nr.render_srgb8(cam).astype(float) / 255
        assert ssim(a, n) > 0.9999
        assert np.mean(np.abs(a - n) > 2 / 255) < 1e-3   # a few silhouette pixels may round the other way
