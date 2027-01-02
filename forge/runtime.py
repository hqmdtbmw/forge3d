"""Device-invariant runtime: light baked into the recipe at compile time.

For a static scene of diffuse surfaces, the light leaving any point doesn't
depend on where you look from. So the expensive part of path tracing (all the
bounces) can be computed once, on the build machine, and stored as a small
function on each surface. The runtime then needs one ray per pixel and a table
lookup: the same converged image the path tracer would give, from any
viewpoint, at a cost a cheap CPU can afford. No GPU.

Bake layout (float16):
- each sphere: a latitude-longitude grid of incoming cosine-weighted radiance
- the ground: a square grid around the objects; beyond it, the open sky value
Outgoing radiance = albedo x baked value (Lambertian).

Scope v0: spheres on one ground plane, uniform sky, Lambertian. Moving objects
or lights, glossy materials, boxes and meshes are not baked yet and the
compiler refuses them for this target rather than faking it.
"""

from __future__ import annotations

import io

import numpy as np

from .render.camera import primary_rays
from .render.pathtracer import _cosine_sample, _trace
from .render.scene import Scene


class BakeUnsupported(ValueError):
    pass


def _check(scene: Scene):
    if scene.boxes or scene.meshes or len(scene.planes) > 1:
        raise BakeUnsupported("runtime bake v0 supports spheres on at most one ground plane")
    if scene.planes and not np.allclose(np.asarray(scene.planes[0].normal) / np.linalg.norm(scene.planes[0].normal), [0, 1, 0]):
        raise BakeUnsupported("runtime bake v0 needs an upward-facing ground plane")
    used = set(int(i) for i in np.unique(scene.object_material)) if len(scene.object_material) else set()
    if any(scene.materials[i].is_pbr for i in used):   # only materials some object actually uses
        # a bake stores light per surface point, which is right only for matte surfaces;
        # reflections change with the view, so these scenes go to the film target for now
        raise BakeUnsupported("runtime bake v0 stores view-independent light; metallic/roughness "
                              "materials need view-dependent reflections (next: prefiltered reflections)")


def _irradiance(scene, pts, nrm, samples, rng):
    """Mean incoming radiance over cosine-weighted directions at each point."""
    acc = np.zeros((len(pts), 3))
    o = np.repeat(pts + nrm * 1e-5, 1, axis=0)
    for _ in range(samples):
        d = _cosine_sample(nrm, rng)
        acc += _trace(scene, o, d, rng, rr_start=3, max_depth=64)
    return acc / samples


def bake(scene: Scene, sphere_res=(24, 48), ground_res=96, samples=256, seed=0) -> dict:
    _check(scene)
    rng = np.random.default_rng(seed)
    nt, nphi = sphere_res
    th = (np.arange(nt) + 0.5) / nt * np.pi
    ph = (np.arange(nphi) + 0.5) / nphi * 2 * np.pi
    T, P = np.meshgrid(th, ph, indexing="ij")
    dirs = np.stack([np.sin(T) * np.cos(P), np.cos(T), np.sin(T) * np.sin(P)], -1).reshape(-1, 3)
    spheres = []
    for s in scene.spheres:
        pts = np.asarray(s.center) + s.radius * dirs
        spheres.append(_irradiance(scene, pts, dirs, samples, rng).reshape(nt, nphi, 3).astype(np.float16))
    ground = None
    if scene.planes:
        gy = float(scene.planes[0].point[1])
        if scene.spheres:
            cs = np.array([s.center for s in scene.spheres]); rs = np.array([s.radius for s in scene.spheres])
            lo = (cs - rs[:, None]).min(0); hi = (cs + rs[:, None]).max(0)
            mid = (lo + hi) / 2; half = max(hi[0] - lo[0], hi[2] - lo[2]) * 1.5 + rs.max()
        else:
            mid, half = np.zeros(3), 1.0
        u = (np.arange(ground_res) + 0.5) / ground_res * 2 - 1
        X, Z = np.meshgrid(mid[0] + u * half, mid[2] + u * half, indexing="ij")
        pts = np.stack([X, np.full_like(X, gy), Z], -1).reshape(-1, 3)
        up = np.tile([0.0, 1.0, 0.0], (len(pts), 1))
        g = _irradiance(scene, pts, up, samples, rng).reshape(ground_res, ground_res, 3).astype(np.float16)
        ground = {"grid": g, "centre": [float(mid[0]), float(mid[2])], "half": float(half), "y": gy}
    return {"spheres": spheres, "ground": ground, "sky": np.asarray(scene.environment, dtype=np.float64)}


def bake_bytes(b: dict) -> int:
    """Size of the bake as shipped (float16 arrays, compressed npz)."""
    buf = io.BytesIO()
    arrays = {f"s{i}": a for i, a in enumerate(b["spheres"])}
    if b["ground"] is not None:
        arrays["g"] = b["ground"]["grid"]
    np.savez_compressed(buf, **arrays)
    return buf.tell()


def _bilinear(grid, a, b, wrap_b=False):
    """Sample grid (Na, Nb, 3) at continuous texel coords a, b."""
    na, nb = grid.shape[:2]
    a = np.clip(a - 0.5, 0, na - 1)
    b = b - 0.5
    b = np.mod(b, nb) if wrap_b else np.clip(b, 0, nb - 1)
    a0 = np.floor(a).astype(int); b0 = np.floor(b).astype(int)
    a1 = np.minimum(a0 + 1, na - 1)
    b1 = (b0 + 1) % nb if wrap_b else np.minimum(b0 + 1, nb - 1)
    fa = (a - a0)[:, None]; fb = (b - b0)[:, None]
    g = grid.astype(np.float64)
    return ((1 - fa) * (1 - fb) * g[a0, b0] + (1 - fa) * fb * g[a0, b1]
            + fa * (1 - fb) * g[a1, b0] + fa * fb * g[a1, b1])


def render_baked(scene: Scene, b: dict, camera=None, scale: float = 1.0) -> np.ndarray:
    """One ray per pixel plus a lookup. `scale` < 1 renders fewer pixels and
    upsamples (the degradation a weaker device would use)."""
    cam = camera or scene.camera
    from dataclasses import replace
    w, h = cam.width, cam.height
    lw, lh = max(1, int(round(w * scale))), max(1, int(round(h * scale)))
    low = replace(cam, width=lw, height=lh)
    o, d = primary_rays(low, jitter=None)
    t, idx = scene.intersect(o, d)
    img = np.broadcast_to(b["sky"], d.shape).copy()
    albedo = np.array([m.albedo for m in scene.materials])
    ns = len(scene.spheres)
    for k, s in enumerate(scene.spheres):
        m = idx == k
        if m.any():
            n = (o[m] + t[m, None] * d[m] - np.asarray(s.center)) / s.radius
            grid = b["spheres"][k]
            theta = np.arccos(np.clip(n[:, 1], -1, 1))
            phi = np.mod(np.arctan2(n[:, 2], n[:, 0]), 2 * np.pi)
            L = _bilinear(grid, theta / np.pi * grid.shape[0], phi / (2 * np.pi) * grid.shape[1], wrap_b=True)
            img[m] = albedo[scene.object_material[k]] * L
    if b["ground"] is not None:
        m = idx == ns
        if m.any():
            x = o[m] + t[m, None] * d[m]
            g = b["ground"]
            n = g["grid"].shape[0]
            a = (x[:, 0] - g["centre"][0]) / g["half"]
            c = (x[:, 2] - g["centre"][1]) / g["half"]
            inside = (np.abs(a) <= 1) & (np.abs(c) <= 1)
            L = np.broadcast_to(b["sky"], (m.sum(), 3)).copy()
            if inside.any():
                L[inside] = _bilinear(g["grid"], (a[inside] + 1) / 2 * n, (c[inside] + 1) / 2 * n)
            img[m] = albedo[scene.object_material[ns]] * L
    img = img.reshape(lh, lw, 3)
    if (lw, lh) != (w, h):
        img = _upsample(img, w, h)
    return img


def _upsample(img, w, h):
    """Bilinear upsample to (h, w)."""
    lh, lw = img.shape[:2]
    ys = (np.arange(h) + 0.5) * lh / h - 0.5
    xs = (np.arange(w) + 0.5) * lw / w - 0.5
    y0 = np.clip(np.floor(ys).astype(int), 0, lh - 1); y1 = np.clip(y0 + 1, 0, lh - 1)
    x0 = np.clip(np.floor(xs).astype(int), 0, lw - 1); x1 = np.clip(x0 + 1, 0, lw - 1)
    fy = np.clip(ys - y0, 0, 1)[:, None, None]; fx = np.clip(xs - x0, 0, 1)[None, :, None]
    top = (1 - fx) * img[y0][:, x0] + fx * img[y0][:, x1]
    bot = (1 - fx) * img[y1][:, x0] + fx * img[y1][:, x1]
    return (1 - fy) * top + fy * bot


def save_package(path, scene: Scene, b: dict) -> int:
    """Write a loadable runtime package: the repaired scene recipe and its bake.
    Returns total bytes on disk. Load it anywhere with load_package()."""
    import json
    from pathlib import Path
    from .compile import _scene_to_dict
    d = Path(path)
    d.mkdir(parents=True, exist_ok=True)
    meta = {"format": "forge-runtime-v0", "n_spheres": len(b["spheres"]), "sky": [float(v) for v in b["sky"]],
            "ground": None if b["ground"] is None else
            {k: b["ground"][k] for k in ("centre", "half", "y")}}
    (d / "scene.json").write_text(json.dumps(_scene_to_dict(scene), separators=(",", ":")))
    (d / "meta.json").write_text(json.dumps(meta, separators=(",", ":")))
    arrays = {f"s{i}": a for i, a in enumerate(b["spheres"])}
    if b["ground"] is not None:
        arrays["g"] = b["ground"]["grid"]
    np.savez_compressed(d / "bake.npz", **arrays)
    return sum(f.stat().st_size for f in d.iterdir())


def load_package(path) -> tuple[Scene, dict]:
    import json
    from pathlib import Path
    d = Path(path)
    meta = json.loads((d / "meta.json").read_text())
    if meta.get("format") != "forge-runtime-v0":
        raise ValueError("not a FORGE runtime package")
    scene = Scene.from_dict(json.loads((d / "scene.json").read_text()))
    with np.load(d / "bake.npz", allow_pickle=False) as z:
        spheres = [z[f"s{i}"] for i in range(meta["n_spheres"])]
        ground = None
        if meta["ground"] is not None:
            ground = dict(meta["ground"], grid=z["g"])
    return scene, {"spheres": spheres, "ground": ground, "sky": np.asarray(meta["sky"], dtype=np.float64)}


# ---------------------------------------------------------------- fast path
# The movie and game targets draw many frames from one bake. This path does
# the same work as render_baked (one ray per pixel, then a bilinear lookup) in
# float32, with ray generation, grids and the sRGB curve prepared once, and
# each sphere tested only against the pixels inside its projected bounds.

class FastRuntime:
    def __init__(self, scene: Scene, b: dict):
        _check(scene)
        self.scene, self.b = scene, b
        self.albedo = np.array([m.albedo for m in scene.materials], dtype=np.float32)
        self.grids = [g.astype(np.float32) for g in b["spheres"]]
        self.ground = None if b["ground"] is None else dict(b["ground"], grid=b["ground"]["grid"].astype(np.float32))
        self.sky = np.asarray(b["sky"], dtype=np.float32)
        self._lut = None

    def _rays(self, cam):
        w, h = cam.width, cam.height
        eye = np.asarray(cam.position, dtype=np.float64)
        fwd = np.asarray(cam.look_at, dtype=np.float64) - eye
        fwd /= np.linalg.norm(fwd)
        right = np.cross(fwd, np.asarray(cam.up, dtype=np.float64)); right /= np.linalg.norm(right)
        up = np.cross(right, fwd)
        half = np.tan(np.radians(cam.fov_deg) / 2)
        u = ((np.arange(w, dtype=np.float32) + 0.5) / w * 2 - 1) * half * (w / h)
        v = (1 - (np.arange(h, dtype=np.float32) + 0.5) / h * 2) * half
        d = (fwd.astype(np.float32)[None, None] + u[None, :, None] * right.astype(np.float32)
             + v[:, None, None] * up.astype(np.float32))
        d /= np.linalg.norm(d, axis=2, keepdims=True)
        return eye.astype(np.float32), d, (fwd, right, up, half, w / h)

    @staticmethod
    def _bilinear(grid, a, b, wrap_b=False):
        na, nb = grid.shape[:2]
        a = np.clip(a - 0.5, 0, na - 1)
        b = b - 0.5
        b = np.mod(b, nb) if wrap_b else np.clip(b, 0, nb - 1)
        a0 = a.astype(np.int32); b0 = np.floor(b).astype(np.int32)
        a1 = np.minimum(a0 + 1, na - 1)
        b1 = (b0 + 1) % nb if wrap_b else np.minimum(b0 + 1, nb - 1)
        b0 = b0 % nb if wrap_b else b0
        fa = (a - a0)[:, None]; fb = (b - b0)[:, None]
        return ((1 - fa) * ((1 - fb) * grid[a0, b0] + fb * grid[a0, b1])
                + fa * ((1 - fb) * grid[a1, b0] + fb * grid[a1, b1]))

    def render(self, camera=None, with_ids: bool = False):
        """Linear radiance (H, W, 3), float32; matches render_baked to rounding.
        with_ids=True also returns the object index hit at each pixel (-1 for sky)."""
        cam = camera or self.scene.camera
        eye, d, (fwd, right, up, half, aspect) = self._rays(cam)
        h, w = d.shape[:2]
        tbest = np.full((h, w), np.inf, dtype=np.float32)
        idx = np.full((h, w), -1, dtype=np.int32)
        sc = self.scene
        boxes = {}
        for k, s in enumerate(sc.spheres):
            c = np.asarray(s.center, dtype=np.float64)
            # conservative screen bounds: project the corners of the sphere's bounding box
            # (the sphere lies inside the box, so its silhouette lies inside the corners'
            # screen rectangle whenever every corner is in front of the camera)
            corners = c + s.radius * np.array([[i, j, k2] for i in (-1, 1) for j in (-1, 1) for k2 in (-1, 1)])
            rel = corners - eye
            z = rel @ fwd
            if (z <= 1e-6).any():
                y0, y1, x0, x1 = 0, h, 0, w
            else:
                px = (rel @ right) / (z * half * aspect); py = (rel @ up) / (z * half)
                x0 = max(0, int(np.floor((px.min() + 1) / 2 * w)) - 1)
                x1 = min(w, int(np.ceil((px.max() + 1) / 2 * w)) + 1)
                y0 = max(0, int(np.floor((1 - py.max()) / 2 * h)) - 1)
                y1 = min(h, int(np.ceil((1 - py.min()) / 2 * h)) + 1)
                if x0 >= x1 or y0 >= y1:
                    continue
            boxes[k] = (y0, y1, x0, x1)
            dd = d[y0:y1, x0:x1]
            oc = (eye - c).astype(np.float32)
            bq = dd @ oc
            cq = np.float32(oc @ oc - s.radius ** 2)
            disc = bq * bq - cq
            ok = disc >= 0
            sq = np.sqrt(np.where(ok, disc, 0))
            t = -bq - sq
            t = np.where(t > 1e-6, t, -bq + sq)   # camera inside the sphere: the exit hit, as Scene.intersect does
            t = np.where(ok & (t > 1e-6), t, np.inf)
            sub_t = tbest[y0:y1, x0:x1]
            better = t < sub_t
            sub_t[better] = t[better]
            idx[y0:y1, x0:x1][better] = k
        ns = len(sc.spheres)
        img = np.empty((h, w, 3), dtype=np.float32)
        img[:] = self.sky
        if sc.planes:
            gy = float(sc.planes[0].point[1])
            dy = d[..., 1]
            with np.errstate(divide="ignore", invalid="ignore"):
                tp = (gy - eye[1]) / dy
            tp = np.where((dy < 0) & (tp > 1e-6), tp, np.inf)
            better = tp < tbest
            tbest[better] = tp[better]
            idx[better] = ns
        for k, s in enumerate(sc.spheres):
            if k not in boxes:
                continue
            y0, y1, x0, x1 = boxes[k]
            m = idx[y0:y1, x0:x1] == k          # a sphere can only own pixels inside its bounds
            if m.any():
                sub_d, sub_t = d[y0:y1, x0:x1], tbest[y0:y1, x0:x1]
                x = eye + sub_t[m, None] * sub_d[m]
                n = (x - np.asarray(s.center, dtype=np.float32)) / np.float32(s.radius)
                g = self.grids[k]
                theta = np.arccos(np.clip(n[:, 1], -1, 1))
                phi = np.mod(np.arctan2(n[:, 2], n[:, 0]), 2 * np.pi)
                L = self._bilinear(g, theta / np.pi * g.shape[0], phi / (2 * np.pi) * g.shape[1], wrap_b=True)
                img[y0:y1, x0:x1][m] = self.albedo[sc.object_material[k]] * L
        if self.ground is not None:
            m = idx == ns
            if m.any():
                x = eye + tbest[m, None] * d[m]
                g = self.ground
                n = g["grid"].shape[0]
                a = (x[:, 0] - g["centre"][0]) / g["half"]
                c2 = (x[:, 2] - g["centre"][1]) / g["half"]
                inside = (np.abs(a) <= 1) & (np.abs(c2) <= 1)
                L = np.broadcast_to(self.sky, (int(m.sum()), 3)).copy()
                if inside.any():
                    L[inside] = self._bilinear(g["grid"], (a[inside] + 1) / 2 * n, (c2[inside] + 1) / 2 * n)
                img[m] = self.albedo[sc.object_material[ns]] * L
        return (img, idx) if with_ids else img

    def render_srgb8(self, camera=None) -> np.ndarray:
        """Display-ready 8-bit sRGB via a lookup table instead of a power curve."""
        if self._lut is None:
            from .score.image import linear_to_srgb
            self._lut = np.round(linear_to_srgb(np.linspace(0, 1, 4096)) * 255).astype(np.uint8)
        img = self.render(camera)
        q = np.clip(img * 4095, 0, 4095).astype(np.int32)
        return self._lut[q]
