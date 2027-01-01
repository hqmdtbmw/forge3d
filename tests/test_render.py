import numpy as np
import pytest

from forge.reference import furnace_reference
from forge.render import Camera, Material, Plane, Scene, Sphere, render


def small_cam():
    return Camera(position=(0, 1.2, 4), look_at=(0, 0.4, 0), width=32, height=24)


def test_white_furnace_conserves_energy_with_interreflection():
    sc = Scene(camera=small_cam(), materials=[Material((1, 1, 1))],
               spheres=[Sphere((0, 0.5, 0), 0.5), Sphere((0.8, 0.3, 0.3), 0.3)], planes=[Plane()])
    img = render(sc, spp=64, seed=3, pixel_centres=True)
    ref = furnace_reference(sc)
    assert np.allclose(ref, 1.0)
    assert img.mean() == pytest.approx(1.0, abs=0.01)   # unbiased: no energy lost or gained


def test_grey_sphere_furnace_is_exact():
    sc = Scene(camera=Camera(position=(0, 0, 3), look_at=(0, 0, 0), width=32, height=24),
               materials=[Material((0.5, 0.25, 0.75))], spheres=[Sphere((0, 0, 0), 0.7)])
    img = render(sc, spp=4, pixel_centres=True)
    ref = furnace_reference(sc)
    assert np.abs(img - ref).max() < 1e-12
    assert (ref == [0.5, 0.25, 0.75]).all(axis=-1).any()  # sphere visible


def test_truncated_paths_are_caught():
    """A renderer that stops after one bounce loses energy; the furnace must see it."""
    sc = Scene(camera=small_cam(), materials=[Material((1, 1, 1))],
               spheres=[Sphere((0, 0.5, 0), 0.5)], planes=[Plane()])
    biased = render(sc, spp=32, pixel_centres=True, max_depth=1)
    assert biased.mean() < 0.9


def test_furnace_reference_refuses_inexact_scenes():
    sc = Scene(materials=[Material((0.5, 0.5, 0.5))], spheres=[Sphere((0, 0.5, 0), 0.5)], planes=[Plane()])
    with pytest.raises(ValueError):
        furnace_reference(sc)


def test_bad_albedo_rejected():
    with pytest.raises(ValueError):
        Scene(materials=[Material((1.2, 0.5, 0.5))])
