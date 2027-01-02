"""Minimal analytic scene: spheres and planes with Lambertian materials under a
uniform environment. Enough to run the furnace gate; the CRR evaluator from the
core track (#1) will feed richer geometry through the same intersect() contract."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

EPS = 1e-6


@dataclass
class Material:
    albedo: tuple = (0.8, 0.8, 0.8)   # linear RGB base colour, each in [0, 1]
    # glTF metallic-roughness. Both None: pure Lambertian (the analytic baseline).
    # Either set: the energy-conserving PBR model in forge.render.pbr.
    metallic: float | None = None
    roughness: float | None = None

    @property
    def is_pbr(self) -> bool:
        return self.metallic is not None or self.roughness is not None

    def to_dict(self) -> dict:
        d = {"albedo": list(self.albedo)}
        if self.metallic is not None:
            d["metallic"] = self.metallic
        if self.roughness is not None:
            d["roughness"] = self.roughness
        return d

    @classmethod
    def from_dict(cls, m: dict) -> "Material":
        return cls(tuple(m["albedo"]), m.get("metallic"), m.get("roughness"))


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
class Box:
    """Axis-aligned box: centre and half-extents."""
    center: tuple
    half: tuple
    material: int = 0


@dataclass
class Mesh:
    """Triangle mesh, the form assets from other engines arrive in.
    Shaded with smooth (area-weighted vertex) normals, as those engines do."""
    vertices: np.ndarray          # (N, 3) float
    faces: np.ndarray             # (M, 3) int
    material: int = 0

    def __post_init__(self):
        self.vertices = np.asarray(self.vertices, dtype=np.float64)
        self.faces = np.asarray(self.faces, dtype=np.int64)
        v0, v1, v2 = (self.vertices[self.faces[:, i]] for i in range(3))
        fn = np.cross(v1 - v0, v2 - v0)                       # area-weighted
        vn = np.zeros_like(self.vertices)
        for i in range(3):
            np.add.at(vn, self.faces[:, i], fn)
        self.vertex_normals = vn / np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), 1e-300)
        self.center = self.vertices.mean(axis=0)
        self.radius = float(np.max(np.linalg.norm(self.vertices - self.center, axis=1)))


def _mesh_from_dict(m: dict) -> "Mesh":
    from .meshcodec import decode
    v, f = decode(m)
    return Mesh(v, f, m.get("material", 0))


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
    boxes: list = field(default_factory=list)
    meshes: list = field(default_factory=list)

    # Object numbering: spheres, planes, boxes, then every mesh *face*, so a hit
    # index names the exact triangle and object_material stays one flat lookup.
    def __post_init__(self):
        mats = ([s.material for s in self.spheres] + [p.material for p in self.planes]
                + [b.material for b in self.boxes])
        self.mesh_offsets = []
        for m in self.meshes:
            self.mesh_offsets.append(len(mats))
            mats += [m.material] * len(m.faces)
        self.object_material = np.array(mats, dtype=np.int64)
        self.plane_range = (len(self.spheres), len(self.spheres) + len(self.planes))
        for m in self.materials:
            a = np.asarray(m.albedo, dtype=np.float64)
            if a.shape != (3,) or (a < 0).any() or (a > 1).any():
                raise ValueError(f"albedo must be 3 values in [0, 1], got {m.albedo}")
            for name in ("metallic", "roughness"):
                v = getattr(m, name)
                if v is not None and not 0 <= v <= 1:
                    raise ValueError(f"{name} must be in [0, 1], got {v}")

    @classmethod
    def from_dict(cls, d: dict) -> "Scene":
        return cls(
            camera=Camera(**d.get("camera", {})),
            materials=[Material.from_dict(m) for m in d.get("materials", [{"albedo": [0.8] * 3}])],
            spheres=[Sphere(tuple(s["center"]), s["radius"], s.get("material", 0)) for s in d.get("spheres", [])],
            planes=[Plane(tuple(p.get("point", (0, 0, 0))), tuple(p.get("normal", (0, 1, 0))), p.get("material", 0))
                    for p in d.get("planes", [])],
            boxes=[Box(tuple(b["center"]), tuple(b["half"]), b.get("material", 0)) for b in d.get("boxes", [])],
            meshes=[_mesh_from_dict(m) for m in d.get("meshes", [])],
            environment=tuple(d.get("environment", (1.0, 1.0, 1.0))),
        )

    def is_furnace_exact(self) -> bool:
        all_white = all(np.allclose(m.albedo, 1.0) for m in self.materials)
        single_convex = (len(self.spheres) + len(self.boxes) == 1 and not self.planes and not self.meshes)
        # white reflects everything for any metallic/roughness (energy-conserving PBR); a
        # non-white PBR object has no closed form, because its reflectance varies with angle
        lambertian = not any(m.is_pbr for m in self.materials)
        return all_white or (single_convex and lambertian)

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
        for b in self.boxes:
            c, h = np.asarray(b.center, dtype=np.float64), np.asarray(b.half, dtype=np.float64)
            with np.errstate(divide="ignore", invalid="ignore"):
                inv = 1.0 / d
                t1, t2 = (c - h - o) * inv, (c + h - o) * inv
            t1, t2 = np.nan_to_num(t1, nan=-np.inf), np.nan_to_num(t2, nan=np.inf)
            tn = np.minimum(t1, t2).max(axis=1)
            tf = np.maximum(t1, t2).min(axis=1)
            t = np.where(tn > EPS, tn, tf)
            t = np.where((tf >= tn) & (t > EPS), t, np.inf)
            better = t < best_t
            best_t[better], best_i[better] = t[better], k
            k += 1
        for m, off in zip(self.meshes, self.mesh_offsets):
            self._intersect_mesh(m, off, o, d, best_t, best_i)
        return best_t, best_i

    @staticmethod
    def _intersect_mesh(m: "Mesh", off: int, o, d, best_t, best_i, chunk: int = 512):
        """Moller-Trumbore, vectorised over rays x triangles. Triangles are taken
        in chunks, and each chunk only tests rays that hit its bounding sphere,
        so cost tracks what the camera actually sees rather than triangle count."""
        V = m.vertices
        for s0 in range(0, len(m.faces), chunk):
            F = m.faces[s0:s0 + chunk]
            pts = V[F].reshape(-1, 3)
            cc = (pts.min(0) + pts.max(0)) / 2
            rr = float(np.max(np.linalg.norm(pts - cc, axis=1))) + 1e-9
            oc = o - cc
            b = np.einsum("ij,ij->i", oc, d)
            c = np.einsum("ij,ij->i", oc, oc) - rr * rr
            disc = b * b - c
            far = -b + np.sqrt(np.maximum(disc, 0))
            cand = np.where((disc >= 0) & (far > EPS) & (-b - np.sqrt(np.maximum(disc, 0)) < best_t))[0]
            if cand.size == 0:
                continue
            O, D = o[cand], d[cand]
            v0, e1, e2 = V[F[:, 0]], V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]
            with np.errstate(divide="ignore", invalid="ignore"):
                p = np.cross(D[:, None, :], e2[None, :, :])
                det = np.einsum("rfk,fk->rf", p, e1)
                inv = 1.0 / det
                tv = O[:, None, :] - v0[None, :, :]
                u = np.einsum("rfk,rfk->rf", tv, p) * inv
                q = np.cross(tv, e1[None, :, :])
                v = np.einsum("rk,rfk->rf", D, q) * inv
                t = np.einsum("fk,rfk->rf", e2, q) * inv
                ok = (np.abs(det) > 1e-14) & (u >= 0) & (v >= 0) & (u + v <= 1) & (t > EPS)
            t = np.where(ok, t, np.inf)
            j = np.argmin(t, axis=1)
            tj = t[np.arange(len(cand)), j]
            better = tj < best_t[cand]
            best_t[cand[better]] = tj[better]
            best_i[cand[better]] = off + s0 + j[better]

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
        nb0 = ns + len(self.planes)
        for k, b in enumerate(self.boxes):
            m = idx == nb0 + k
            if m.any():
                rel = (x[m] - np.asarray(b.center)) / np.asarray(b.half)
                ax = np.argmax(np.abs(rel), axis=1)
                n = np.zeros((m.sum(), 3))
                n[np.arange(len(ax)), ax] = np.sign(rel[np.arange(len(ax)), ax])
                nrm[m] = n
        for mesh, off in zip(self.meshes, self.mesh_offsets):
            m = (idx >= off) & (idx < off + len(mesh.faces))
            if m.any():
                f = mesh.faces[idx[m] - off]
                a, bb, cc = (mesh.vertices[f[:, i]] for i in range(3))
                # barycentric coordinates of the hit point, then smooth normal
                v0, v1, v2 = bb - a, cc - a, x[m] - a
                d00 = np.einsum("ij,ij->i", v0, v0); d01 = np.einsum("ij,ij->i", v0, v1)
                d11 = np.einsum("ij,ij->i", v1, v1); d20 = np.einsum("ij,ij->i", v2, v0)
                d21 = np.einsum("ij,ij->i", v2, v1)
                den = d00 * d11 - d01 * d01
                w1 = (d11 * d20 - d01 * d21) / den
                w2 = (d00 * d21 - d01 * d20) / den
                w0 = 1 - w1 - w2
                vn = mesh.vertex_normals
                n = w0[:, None] * vn[f[:, 0]] + w1[:, None] * vn[f[:, 1]] + w2[:, None] * vn[f[:, 2]]
                nrm[m] = n / np.linalg.norm(n, axis=1, keepdims=True)
        flip = np.einsum("ij,ij->i", nrm, d) > 0
        nrm[flip] *= -1
        return nrm
