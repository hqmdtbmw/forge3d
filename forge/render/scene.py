"""Minimal analytic scene: spheres and planes with Lambertian materials under a
uniform environment. Enough to run the furnace gate; the CRR evaluator from the
core track (#1) will feed richer geometry through the same intersect() contract."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

EPS = 1e-6


@dataclass
class Material:
    albedo: tuple = (0.8, 0.8, 0.8)   # linear RGB diffuse reflectance, each in [0, 1]


@dataclass
class Sphere:
    center: tuple
    radius: float
    material: int = 0


@dataclass
class Plane:
    point: tuple = (0.0, 0.0, 0.0)
    normal: tuple = (0.0, 1.0, 0.0)
    material: int = 0


@dataclass
class Camera:
    position: tuple = (0.0, 1.0, 4.0)
    look_at: tuple = (0.0, 0.5, 0.0)
    up: tuple = (0.0, 1.0, 0.0)
    fov_deg: float = 40.0
    width: int = 64
    height: int = 48


@dataclass
class Scene:
    camera: Camera = field(default_factory=Camera)
    materials: list = field(default_factory=lambda: [Material()])
    spheres: list = field(default_factory=list)
    planes: list = field(default_factory=list)
    environment: tuple = (1.0, 1.0, 1.0)  # uniform radiance from every direction

    def __post_init__(self):
        mats = [s.material for s in self.spheres] + [p.material for p in self.planes]
        self.object_material = np.array(mats, dtype=np.int64)
        for m in self.materials:
            a = np.asarray(m.albedo, dtype=np.float64)
            if a.shape != (3,) or (a < 0).any() or (a > 1).any():
                raise ValueError(f"albedo must be 3 values in [0, 1], got {m.albedo}")

    @classmethod
    def from_dict(cls, d: dict) -> "Scene":
        return cls(
            camera=Camera(**d.get("camera", {})),
            materials=[Material(tuple(m["albedo"])) for m in d.get("materials", [{"albedo": [0.8] * 3}])],
            spheres=[Sphere(tuple(s["center"]), s["radius"], s.get("material", 0)) for s in d.get("spheres", [])],
            planes=[Plane(tuple(p.get("point", (0, 0, 0))), tuple(p.get("normal", (0, 1, 0))), p.get("material", 0))
                    for p in d.get("planes", [])],
            environment=tuple(d.get("environment", (1.0, 1.0, 1.0))),
        )

    def is_furnace_exact(self) -> bool:
        all_white = all(np.allclose(m.albedo, 1.0) for m in self.materials)
        single_convex = len(self.spheres) == 1 and not self.planes
        return all_white or single_convex

    def intersect(self, o: np.ndarray, d: np.ndarray):
        """Nearest hit per ray. Returns (t, object_index); index -1 means miss.
        Objects are numbered spheres first, then planes."""
        n = o.shape[0]
        best_t = np.full(n, np.inf)
        best_i = np.full(n, -1, dtype=np.int64)
        k = 0
        for s in self.spheres:
            oc = o - np.asarray(s.center)
            b = np.einsum("ij,ij->i", oc, d)
            c = np.einsum("ij,ij->i", oc, oc) - s.radius ** 2
            disc = b * b - c
            ok = disc >= 0
            sq = np.sqrt(np.where(ok, disc, 0.0))
            t0, t1 = -b - sq, -b + sq
            t = np.where(t0 > EPS, t0, np.where(t1 > EPS, t1, np.inf))
            t = np.where(ok, t, np.inf)
            better = t < best_t
            best_t[better], best_i[better] = t[better], k
            k += 1
        for p in self.planes:
            nrm = np.asarray(p.normal, dtype=np.float64)
            nrm = nrm / np.linalg.norm(nrm)
            denom = d @ nrm
            with np.errstate(divide="ignore", invalid="ignore"):
                t = ((np.asarray(p.point) - o) @ nrm) / denom
            t = np.where((np.abs(denom) > 1e-12) & (t > EPS), t, np.inf)
            better = t < best_t
            best_t[better], best_i[better] = t[better], k
            k += 1
        return best_t, best_i

    def normal(self, x: np.ndarray, idx: np.ndarray, d: np.ndarray) -> np.ndarray:
        """Geometric normal at hit points, flipped to face the incoming ray."""
        nrm = np.zeros_like(x)
        ns = len(self.spheres)
        for k, s in enumerate(self.spheres):
            m = idx == k
            nrm[m] = (x[m] - np.asarray(s.center)) / s.radius
        for k, p in enumerate(self.planes):
            m = idx == ns + k
            v = np.asarray(p.normal, dtype=np.float64)
            nrm[m] = v / np.linalg.norm(v)
        flip = np.einsum("ij,ij->i", nrm, d) > 0
        nrm[flip] *= -1
        return nrm
