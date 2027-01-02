"""The render-vs-reference loop: it must recover what it can see, from a
reference made by a different renderer (the path tracer), and never report a
worse result than it started with. Synthetic references only; a real photo is
the photo-match challenge, which stays FAIL until one is scored."""

import numpy as np
import pytest

from forge.fit import _read_png, fit, read_image
from forge.imageio import write_png
from forge.render.pathtracer import render
from forge.render.scene import Camera, Material, Plane, Scene, Sphere


def truth(w=96, h=54):
    return Scene(camera=Camera(position=(1.8, 1.1, 2.8), look_at=(0, 0.4, 0), width=w, height=h),
                 materials=[Material((0.75, 0.2, 0.15)), Material((0.15, 0.55, 0.3)), Material((0.6, 0.58, 0.55))],
                 spheres=[Sphere((0, 0.5, 0), 0.5, 0), Sphere((0.9, 0.25, 0.4), 0.25, 1)],
                 planes=[Plane(material=2)], environment=(0.9, 0.95, 1.1))


def test_fit_recovers_sky_and_albedo_from_a_path_traced_reference():
    t = truth()
    ref = render(t, spp=512, seed=3)
    guess = Scene(camera=t.camera, materials=[Material((0.5, 0.5, 0.5))] * 3, spheres=t.spheres,
                  planes=t.planes, environment=(1.0, 1.0, 1.0))
    r = fit(guess, ref, rounds=6)
    got = np.array(r["after"]["albedo"])
    want = np.array([m.albedo for m in t.materials])
    assert np.abs(got - want).max() < 0.03, (got, want)
    assert np.allclose(r["after"]["sky"], t.environment, rtol=0.01)
    assert r["after"]["delta_e2000"] < 1.0 < r["before"]["delta_e2000"]
    assert r["after"]["score"] > r["before"]["score"] + 20


def test_fit_never_reports_worse_than_the_start():
    t = truth(64, 36)
    ref = render(t, spp=64, seed=1)
    r = fit(t, ref, rounds=3)                 # already right: the loop may not make it worse
    assert r["after"]["score"] >= r["before"]["score"]


def test_png_round_trip(tmp_path):
    img = np.random.default_rng(0).random((7, 9, 3))
    write_png(tmp_path / "a.png", img)
    back = read_image(tmp_path / "a.png")
    from forge.fit import srgb_to_linear
    from forge.score.image import linear_to_srgb
    want = srgb_to_linear(np.round(linear_to_srgb(img) * 255) / 255)
    assert back.shape == (7, 9, 3) and np.abs(back - want).max() < 1e-12


def test_png_reader_handles_every_filter(tmp_path):
    pil = pytest.importorskip("PIL.Image")
    rng = np.random.default_rng(2)
    yy, xx = np.mgrid[0:20, 0:30]
    px = np.stack([xx * 8, yy * 12, (xx + yy) * 5], -1).astype(np.uint8)
    px[5:9, 5:12] = rng.integers(0, 256, (4, 7, 3))
    pil.fromarray(px).save(tmp_path / "b.png", optimize=True)      # PIL picks filters per row
    assert np.array_equal(_read_png((tmp_path / "b.png").read_bytes()), px)
    rgba = np.concatenate([px, np.full((20, 30, 1), 200, np.uint8)], -1)
    pil.fromarray(rgba).save(tmp_path / "c.png")
    assert np.array_equal(_read_png((tmp_path / "c.png").read_bytes()), px)
