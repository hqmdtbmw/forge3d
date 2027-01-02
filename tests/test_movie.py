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
def test_fast_runtime_keeps_off_axis_spheres_whole():
    """Wide lens, sphere far off the optical axis: the screen bounds must not clip it."""
    sc = Scene(camera=Camera(position=(0, 0.5, 0), look_at=(0, 0.5, 1), fov_deg=100, width=160, height=90),
               materials=[Material((0.7, 0.3, 0.2)), Material((0.5, 0.5, 0.5))],
               spheres=[Sphere((2.0, 0.8, 2.0), 0.8, 0)], planes=[Plane(material=1)], environment=(0.4, 0.4, 0.4))
    b = bake(sc, samples=8)
    assert ssim(FastRuntime(sc, b).render(), render_baked(sc, b)) > 0.9999


def test_fast_runtime_renders_the_inside_of_a_sphere_like_the_reference():
    sc = scene()
    b = bake(sc, samples=8)
    cam = Camera(position=(0.0, 0.5, 0.1), look_at=(0, 0.5, 1), width=48, height=27)   # inside the big sphere
    assert ssim(FastRuntime(sc, b).render(cam), render_baked(sc, b, camera=cam)) > 0.999


def test_movie_export_streams_with_bounded_memory(tmp_path):
    """Frames are submitted a few at a time, not all at once."""
    import forge.movie as mv
    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg not installed")
    calls = {"max": 0, "live": 0}
    real_submit = mv.ProcessPoolExecutor.submit

    def counting(self, fn, *a, **k):
        fut = real_submit(self, fn, *a, **k)
        calls["live"] += 1
        calls["max"] = max(calls["max"], calls["live"])
        fut.add_done_callback(lambda f: calls.__setitem__("live", calls["live"] - 1))
        return fut
    mv.ProcessPoolExecutor.submit = counting
    try:
        sc = scene(64, 36)
        mv.export_movie(sc, bake(sc, samples=8), tmp_path / "m.mp4", seconds=4, fps=24, workers=2, use_native=False)
    finally:
        mv.ProcessPoolExecutor.submit = real_submit
    assert calls["max"] <= 2 * 2 + 1   # tasks in flight (each a batch of mv.BATCH frames)


def test_native_runtime_off_axis_inside_sphere_and_thread_limit():
    from forge.runtime_native import NativeRuntime, load
    if load() is None:
        pytest.skip("no C compiler on this machine")
    sc = scene()
    b = bake(sc, samples=8)
    fr = FastRuntime(sc, b)
    for threads in (1, 3):
        nr = NativeRuntime(fr, threads=threads)
        for cam in (Camera(position=(0.0, 0.5, 0.1), look_at=(0, 0.5, 1), width=48, height=27),
                    Camera(position=(-1.5, 0.5, -1.5), look_at=(1.5, 0.5, 1.5), fov_deg=100, width=64, height=36)):
            a = fr.render_srgb8(cam).astype(float) / 255
            n = nr.render_srgb8(cam).astype(float) / 255
            assert ssim(a, n) > 0.9999


def test_native_load_survives_an_unwritable_cache(tmp_path, monkeypatch):
    import forge.runtime_native as rn
    real_mkdir = Path.mkdir

    def refuse(self, *a, **k):
        if "runtime_native" in str(self):
            raise PermissionError("read-only cache")
        return real_mkdir(self, *a, **k)
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    monkeypatch.setattr(Path, "mkdir", refuse)
    monkeypatch.setattr(rn, "_LIB", None)
    monkeypatch.setattr(rn, "_TRIED", False)
    lib = rn.load()          # builds in a temporary folder, or returns None: never raises
    assert lib is None or hasattr(lib, "forge_render")


def test_socket_restricted_export_preserves_render_and_is_bounded(tmp_path, monkeypatch):
    """A host denying AF_UNIX must not force unsafe fork or lose frames."""
    import forge.movie as mv
    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg not installed")
    monkeypatch.setattr(mv, "_forkserver_available", lambda: False)
    real_submit = mv.ThreadPoolExecutor.submit
    counts = {"live": 0, "max": 0}
    def submit(self, fn, *args, **kwargs):
        fut = real_submit(self, fn, *args, **kwargs)
        counts["live"] += 1
        counts["max"] = max(counts["max"], counts["live"])
        fut.add_done_callback(lambda _: counts.__setitem__("live", counts["live"] - 1))
        return fut
    monkeypatch.setattr(mv.ThreadPoolExecutor, "submit", submit)
    sc = scene(64, 36)
    report = mv.export_movie(sc, bake(sc, samples=8), tmp_path / "thread.mp4",
                             seconds=1, fps=8, workers=2, use_native=False)
    assert report["renderer"] == "python-threads-socket-fallback"
    assert report["frames"] == 8 and report["bytes"] > 0
    assert counts["max"] <= 5
