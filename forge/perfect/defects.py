"""Reference-free defect detectors.

An arbitrary shot has no captured reference, so the perfection gate can't only
compare against ground truth. These checks measure what is wrong with a shot on
its own terms: physical impossibility, bad framing, bad exposure, noise. Each
defect names what is wrong and how bad, so the repair step and the report can
act on it. All tolerances are module constants: changing them is a protocol change.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..render.camera import primary_rays
from ..render.scene import Scene

CONTACT_TOL = 1e-6          # metres: overlap or gap beyond this is a defect
ALBEDO_RANGE = (0.03, 0.90)  # real diffuse materials: charcoal ~0.04 to fresh snow ~0.9
METAL_RANGE = (0.03, 0.98)   # real metal reflectance (glTF base colour): iron ~0.53 to silver ~0.97


def albedo_range(m) -> tuple:
    """Plausible base-colour range for a material: metals reflect more than any diffuse surface."""
    return METAL_RANGE if (m.metallic or 0.0) >= 0.5 else ALBEDO_RANGE
FILL_RANGE = (0.35, 0.90)    # subject height as a fraction of frame height
EXPOSURE_RANGE = (0.12, 0.30)  # subject mean linear luminance; 0.18 is photographic mid-grey
CLIP_MAX = 0.01              # at most 1% of subject pixels blown out
NOISE_MAX = 0.02             # relative RMS Monte Carlo noise of the final image

LUMA = np.array([0.2126, 0.7152, 0.0722])


@dataclass
class Defect:
    kind: str        # e.g. "interpenetration", "floating", "off_frame"
    detail: str      # plain words for the report
    amount: float    # how bad, in the unit the detail names
    target: int | None = None  # object index, when the defect belongs to one

    def to_dict(self) -> dict:
        return {"kind": self.kind, "detail": self.detail, "amount": self.amount, "target": self.target}


def ground_y(scene: Scene) -> float | None:
    """Height of the upward-facing ground plane, if the scene has one."""
    for p in scene.planes:
        n = np.asarray(p.normal, dtype=np.float64)
        n = n / np.linalg.norm(n)
        if np.allclose(n, [0, 1, 0]):
            return float(p.point[1])
    return None


def support_contacts(scene: Scene, k: int, tol: float = 1e-5) -> list:
    """What holds sphere k up: 'ground' and/or indices of spheres it rests on."""
    s = scene.spheres[k]
    c = np.asarray(s.center, dtype=np.float64)
    out = []
    gy = ground_y(scene)
    if gy is not None and abs(c[1] - s.radius - gy) <= tol:
        out.append("ground")
    for j, o in enumerate(scene.spheres):
        if j == k:
            continue
        oc = np.asarray(o.center, dtype=np.float64)
        if oc[1] < c[1] and abs(np.linalg.norm(c - oc) - (s.radius + o.radius)) <= tol:
            out.append(j)
    return out


def is_statically_stable(scene: Scene, k: int) -> bool:
    """Sphere k can stay where it is under gravity with no friction tricks:
    on the ground, balanced exactly on one sphere, or cradled by three or more
    whose contact points surround its centre."""
    sup = support_contacts(scene, k)
    if "ground" in sup:
        return True
    c = np.asarray(scene.spheres[k].center, dtype=np.float64)
    pts = [np.asarray(scene.spheres[j].center, dtype=np.float64) for j in sup]
    if len(pts) == 1:
        return bool(np.hypot(*(c - pts[0])[[0, 2]]) < 1e-6)
    if len(pts) >= 3:
        p = c[[0, 2]]
        xz = [q[[0, 2]] for q in pts]
        for a in range(len(xz)):
            for b in range(a + 1, len(xz)):
                for d in range(b + 1, len(xz)):
                    if _in_triangle(p, xz[a], xz[b], xz[d]):
                        return True
    return False


def _in_triangle(p, a, b, c) -> bool:
    def cross(o, u, v):
        return (u[0] - o[0]) * (v[1] - o[1]) - (u[1] - o[1]) * (v[0] - o[0])
    d1, d2, d3 = cross(a, b, p), cross(b, c, p), cross(c, a, p)
    neg = (d1 < 0) or (d2 < 0) or (d3 < 0)
    pos = (d1 > 0) or (d2 > 0) or (d3 > 0)
    return not (neg and pos)


def detect_geometry(scene: Scene) -> list[Defect]:
    out = []
    gy = ground_y(scene)
    if gy is None and has_subject(scene):
        out.append(Defect("no_ground", "nothing for the objects to stand on", 1.0))
    for k, s in enumerate(scene.spheres):
        c = np.asarray(s.center, dtype=np.float64)
        if gy is not None:
            depth = gy + s.radius - c[1]
            if depth > CONTACT_TOL:
                out.append(Defect("interpenetration", f"object {k} sinks {depth:.4g} m into the ground", depth, k))
        for j in range(k + 1, len(scene.spheres)):
            o = scene.spheres[j]
            ov = s.radius + o.radius - np.linalg.norm(c - np.asarray(o.center))
            if ov > CONTACT_TOL:
                out.append(Defect("interpenetration", f"objects {k} and {j} overlap by {ov:.4g} m", ov, k))
    if gy is not None and not any(d.kind == "interpenetration" for d in out):
        for k, s in enumerate(scene.spheres):
            if not support_contacts(scene, k):
                gap = float(np.asarray(s.center)[1] - s.radius - gy)
                out.append(Defect("floating", f"object {k} hangs in the air with nothing under it", gap, k))
            elif not is_statically_stable(scene, k):
                out.append(Defect("unstable", f"object {k} is balanced where gravity would roll it off", 1.0, k))
    return out


def detect_materials(scene: Scene) -> list[Defect]:
    out = []
    for i, m in enumerate(scene.materials):
        lo, hi = albedo_range(m)
        a = np.asarray(m.albedo, dtype=np.float64)
        if (a < lo).any() or (a > hi).any():
            out.append(Defect("impossible_material",
                              f"material {i} albedo ({', '.join(f'{v:.3g}' for v in a)}) is outside the {lo}-{hi} of real surfaces",
                              float(max(lo - a.min(), a.max() - hi)), i))
    return out


def object_extents(scene: Scene) -> list[tuple[np.ndarray, np.ndarray]]:
    """Axis-aligned (lo, hi) of every object that isn't a plane."""
    ext = [(np.asarray(s.center) - s.radius, np.asarray(s.center) + s.radius) for s in scene.spheres]
    ext += [(np.asarray(b.center) - np.asarray(b.half), np.asarray(b.center) + np.asarray(b.half)) for b in scene.boxes]
    ext += [(m.vertices.min(0), m.vertices.max(0)) for m in scene.meshes]
    return ext


def has_subject(scene: Scene) -> bool:
    return bool(scene.spheres or scene.boxes or scene.meshes)


def subject_bounds(scene: Scene) -> tuple[np.ndarray, float] | None:
    """Centre and radius of a sphere enclosing every object (planes excluded)."""
    ext = object_extents(scene)
    if not ext:
        return None
    lo = np.min([e[0] for e in ext], axis=0)
    hi = np.max([e[1] for e in ext], axis=0)
    centre = (lo + hi) / 2
    return centre, float(np.linalg.norm(hi - lo) / 2)


def subject_mask(scene: Scene) -> np.ndarray:
    """(H, W) bool: pixels whose primary ray hits an object (not the ground)."""
    o, d = primary_rays(scene.camera, jitter=None)
    _, idx = scene.intersect(o, d)
    lo, hi = scene.plane_range
    return ((idx >= 0) & ~((idx >= lo) & (idx < hi))).reshape(scene.camera.height, scene.camera.width)


def detect_camera(scene: Scene) -> list[Defect]:
    out = []
    eye = np.asarray(scene.camera.position, dtype=np.float64)
    for k, s in enumerate(scene.spheres):
        if np.linalg.norm(eye - np.asarray(s.center)) <= s.radius:
            out.append(Defect("camera_inside", f"camera is inside object {k}", 1.0, k))
    gy = ground_y(scene)
    if gy is not None and eye[1] <= gy:
        out.append(Defect("camera_inside", "camera is below the ground", float(gy - eye[1])))
    if out or not has_subject(scene):
        return out
    mask = subject_mask(scene)
    if not mask.any():
        return [Defect("off_frame", "no object is visible in the frame", 1.0)]
    edge = mask[0].any() or mask[-1].any() or mask[:, 0].any() or mask[:, -1].any()
    if edge:
        out.append(Defect("off_frame", "objects are cut off by the frame edge", 1.0))
    rows = np.where(mask.any(axis=1))[0]
    fill = (rows[-1] - rows[0] + 1) / mask.shape[0]
    if fill < FILL_RANGE[0]:
        out.append(Defect("too_small", f"subject fills {fill:.0%} of the frame height", float(fill)))
    elif fill > FILL_RANGE[1] and not edge:
        out.append(Defect("too_tight", f"subject fills {fill:.0%} of the frame height", float(fill)))
    o, dirs = primary_rays(scene.camera, jitter=None)
    _, idx = scene.intersect(o, dirs)
    seen = set(np.unique(idx).tolist())
    hidden = [k for k in range(len(scene.spheres)) if k not in seen]
    if hidden:
        out.append(Defect("hidden_object", f"object(s) {hidden} are completely hidden", float(len(hidden))))
    return out


def exposure_stats(image: np.ndarray, mask: np.ndarray) -> tuple[float, float]:
    """(mean subject luminance, fraction of subject pixels clipped above 1)."""
    lum = image @ LUMA
    sub = lum[mask] if mask.any() else lum.reshape(-1)
    return float(sub.mean()), float((image[mask] > 1.0).any(axis=-1).mean() if mask.any() else 0.0)


def detect_exposure(image: np.ndarray, mask: np.ndarray) -> list[Defect]:
    mean, clipped = exposure_stats(image, mask)
    out = []
    if not EXPOSURE_RANGE[0] <= mean <= EXPOSURE_RANGE[1]:
        word = "dark" if mean < EXPOSURE_RANGE[0] else "bright"
        out.append(Defect("exposure", f"subject is too {word} (mean luminance {mean:.3f})", mean))
    if clipped > CLIP_MAX:
        out.append(Defect("clipping", f"{clipped:.1%} of the subject is blown out", clipped))
    return out


def relative_noise(half_a: np.ndarray, half_b: np.ndarray) -> float:
    """Relative RMS noise of the mean of two independent renders of equal spp.
    Var(mean) = Var(a - b) / 4 for independent a, b with the same expectation."""
    mean = (half_a + half_b) / 2
    return float(np.sqrt(np.mean((half_a - half_b) ** 2) / 4) / max(float(np.mean(mean)), 1e-12))


def detect_noise(half_a: np.ndarray, half_b: np.ndarray) -> list[Defect]:
    n = relative_noise(half_a, half_b)
    return [Defect("noise", f"image noise is {n:.2%} (target {NOISE_MAX:.0%})", n)] if n > NOISE_MAX else []


def detect_all(scene: Scene, image: np.ndarray | None = None,
               halves: tuple[np.ndarray, np.ndarray] | None = None) -> list[Defect]:
    """Every defect the current protocol can see in this shot."""
    out = detect_geometry(scene) + detect_materials(scene) + detect_camera(scene)
    if image is not None:
        out += detect_exposure(image, subject_mask(scene))
    if halves is not None:
        out += detect_noise(*halves)
    return out
