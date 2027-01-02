"""Gates for the metallic-roughness material model."""

import numpy as np
import pytest

from forge.render import pbr
from forge.render.camera import primary_rays
from forge.render.pathtracer import render
from forge.render.scene import Camera, Material, Plane, Scene, Sphere

GRID = [(m, r) for m in (0.0, 0.5, 1.0) for r in (0.1, 0.4, 0.7, 1.0)]


def _dirs(mu, n):
    return np.tile([0, 0, 1.0], (n, 1)), np.tile([np.sqrt(1 - mu * mu), 0, mu], (n, 1))


@pytest.mark.parametrize("metal,rough", GRID)
def test_white_material_reflects_all_light_at_every_angle(metal, rough):
    """Energy conservation: directional albedo of a white material is 1."""
    rng = np.random.default_rng(0)
    N = 100_000
    for mu in (0.1, 0.4, 0.8, 1.0):
        nrm, wo = _dirs(mu, N)
        _, w = pbr.sample(nrm, wo, np.ones((N, 3)), np.full(N, metal), np.full(N, rough), rng)
        assert abs(w.mean() - 1) < 0.008, (metal, rough, mu, w.mean())


@pytest.mark.parametrize("metal,rough", [(0.0, 0.5), (0.5, 0.4), (1.0, 0.7), (1.0, 1.0)])
def test_importance_sampling_matches_brute_force_integration(metal, rough):
    """The sampler is unbiased: same reflectance as uniform-hemisphere integration of the BRDF."""
    rng = np.random.default_rng(1)
    N = 400_000
    base = np.tile([0.9, 0.5, 0.2], (N, 1))
    for mu in (0.4, 0.9):
        nrm, wo = _dirs(mu, N)
        est = pbr.sample(nrm, wo, base, np.full(N, metal), np.full(N, rough), rng)[1].mean(0)
        z, ph = rng.random(N), 2 * np.pi * rng.random(N)
        s = np.sqrt(1 - z * z)
        wi = np.stack([s * np.cos(ph), s * np.sin(ph), z], 1)
        ref = pbr.eval_world(nrm, wo, wi, base, np.full(N, metal), np.full(N, rough)).mean(0) * 2 * np.pi
        assert np.allclose(est, ref, rtol=0.02, atol=0.004), (metal, rough, mu, est, ref)


def test_brdf_is_reciprocal():
    rng = np.random.default_rng(2)
    N = 2000
    v = lambda: (lambda x: x / np.linalg.norm(x, axis=1, keepdims=True))(rng.normal(size=(N, 3)) * [1, 1, 0] + [0, 0, 1.2])
    a, b = v(), v()
    nrm = np.tile([0, 0, 1.0], (N, 1))
    base, m, r = rng.random((N, 3)), rng.random(N), rng.uniform(0.05, 1, N)
    fab = pbr.eval_world(nrm, a, b, base, m, r) / b[:, 2:]
    fba = pbr.eval_world(nrm, b, a, base, m, r) / a[:, 2:]
    assert np.allclose(fab, fba, rtol=1e-6, atol=1e-9)


@pytest.mark.parametrize("metal,rough", [(1.0, 0.2), (1.0, 1.0), (0.0, 0.3), (0.5, 0.8)])
def test_white_pbr_sphere_vanishes_in_the_white_furnace(metal, rough):
    """The path tracer end to end: any white PBR sphere in a uniform environment
    looks exactly like the environment (no energy lost or gained)."""
    sc = Scene(camera=Camera(position=(0, 0, 3), look_at=(0, 0, 0), width=24, height=24, fov_deg=40),
               materials=[Material((1.0, 1.0, 1.0), metal, rough)], spheres=[Sphere((0, 0, 0), 1.0, 0)],
               environment=(0.5, 0.5, 0.5))
    assert sc.is_furnace_exact()
    img = render(sc, spp=64, seed=3, pixel_centres=True)
    o, d = primary_rays(sc.camera, jitter=None)
    hit = (sc.intersect(o, d)[1] >= 0).reshape(24, 24)
    assert abs(img[hit].mean() / 0.5 - 1) < 0.01


def test_lambertian_materials_are_unchanged():
    """No metallic/roughness: the exact Lambertian path, not PBR at roughness 1."""
    sc = Scene(camera=Camera(width=16, height=12), materials=[Material((0.6, 0.6, 0.6)), Material((0.4, 0.5, 0.6))],
               spheres=[Sphere((0, 0.5, 0), 0.5, 0)], planes=[Plane(material=1)], environment=(1, 1, 1))
    assert not any(m.is_pbr for m in sc.materials)
    a = render(sc, spp=8, seed=5)
    sc.materials[0] = Material((0.6, 0.6, 0.6), 0.0, 1.0)
    b = render(sc, spp=8, seed=5)
    assert not np.allclose(a, b)   # a dielectric PBR layer is a different material


def test_rough_metal_keeps_its_brightness():
    """What the multiple-scattering lobe buys: without it a rough white metal
    loses a large share of its light (single-scattering GGX alone)."""
    T = pbr.tables()
    i = len(T.r) - 1   # roughness 1
    assert T.E1avg[i] < 0.75             # single scattering alone loses > 25%
    rng = np.random.default_rng(4)
    N = 200_000
    nrm, wo = _dirs(0.7, N)
    w = pbr.sample(nrm, wo, np.ones((N, 3)), np.ones(N), np.ones(N), rng)[1]
    assert w.mean() > 0.99


def test_material_round_trips_through_scene_json_and_glb():
    from forge.export import _gltf_material, material_from_gltf
    for m in (Material((0.2, 0.3, 0.4)), Material((0.9, 0.6, 0.2), 1.0, 0.35), Material((0.5, 0.5, 0.5), None, 0.6)):
        assert Material.from_dict(m.to_dict()) == m
        back = material_from_gltf(_gltf_material(m))
        assert back.albedo == m.albedo and back.is_pbr == m.is_pbr
        if m.is_pbr:
            assert back.metallic == (m.metallic or 0.0) and back.roughness == m.roughness
    with pytest.raises(ValueError):
        Scene(materials=[Material((0.5, 0.5, 0.5), 1.5, 0.5)])
