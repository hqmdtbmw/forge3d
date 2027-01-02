"""Repairs for each defect kind. Every repair returns a new Scene plus plain
words for what it changed, so the loop's report reads like a fix log."""

from __future__ import annotations

import copy
import dataclasses

import numpy as np

from ..render.scene import Camera, Material, Plane, Scene, Sphere
from . import defects as D


def rebuild(scene: Scene, **changes) -> Scene:
    """Fresh Scene (re-runs validation and the material table) with changes."""
    parts = dict(camera=copy.deepcopy(scene.camera), materials=copy.deepcopy(scene.materials),
                 spheres=copy.deepcopy(scene.spheres), planes=copy.deepcopy(scene.planes),
                 environment=tuple(scene.environment), boxes=copy.deepcopy(scene.boxes),
                 meshes=list(scene.meshes))
    parts.update(changes)
    return Scene(**parts)


def add_ground(scene: Scene) -> tuple[Scene, list[str]]:
    if D.ground_y(scene) is not None or not D.has_subject(scene):
        return scene, []
    lowest = min(float(lo[1]) for lo, _ in D.object_extents(scene))
    mats = copy.deepcopy(scene.materials) + [Material((0.5, 0.5, 0.5))]
    planes = copy.deepcopy(scene.planes) + [Plane((0.0, min(0.0, lowest), 0.0), (0, 1, 0), len(mats) - 1)]
    return rebuild(scene, materials=mats, planes=planes), ["added a neutral grey ground for the objects to stand on"]


def fix_materials(scene: Scene) -> tuple[Scene, list[str]]:
    mats, log = [], []
    for i, m in enumerate(scene.materials):
        lo, hi = D.albedo_range(m)
        a = np.clip(np.asarray(m.albedo, dtype=np.float64), lo, hi)
        if not np.array_equal(a, np.asarray(m.albedo, dtype=np.float64)):
            log.append(f"material {i}: albedo {_fmt(m.albedo)} -> {_fmt(a)}, inside the range real surfaces have")
        mats.append(dataclasses.replace(m, albedo=tuple(float(v) for v in a)))   # keeps metallic/roughness
    return (rebuild(scene, materials=mats), log) if log else (scene, [])


def _rest_height(s: Sphere, x: float, z: float, placed: list[Sphere], gy: float, start_y: float = np.inf):
    """Where a sphere at (x, start_y, z) comes to rest falling straight down, and
    which placed spheres it lands on. Objects above its starting height don't
    stop it, unless it starts inside one, in which case it is lifted out."""
    heights = [(gy + s.radius, None)]
    inside = False
    for j, o in placed:
        dx, dz = x - o.center[0], z - o.center[2]
        reach = s.radius + o.radius
        d2 = dx * dx + dz * dz
        if d2 < reach * reach:
            y = o.center[1] + np.sqrt(reach * reach - d2)
            dy = start_y - o.center[1] if np.isfinite(start_y) else np.inf
            if d2 + dy * dy < reach * reach - 1e-12:
                inside = True
            heights.append((y, j))
    if not inside and np.isfinite(start_y):
        heights = [(h, j) for h, j in heights if j is None or h <= start_y + 1e-9]
    best = max(h for h, _ in heights)
    on = [j for h, j in heights if j is not None and best - h <= 1e-7]
    return best, on


def settle(scene: Scene) -> tuple[Scene, list[str]]:
    """Drop every object straight down under gravity onto the ground or onto
    objects already placed, lowest first. An object that would balance where it
    would really roll off is slid sideways until it lands somewhere stable.
    Result: no interpenetration, nothing floating, everything supported."""
    gy = D.ground_y(scene)
    if gy is None or not D.has_subject(scene):
        return scene, []
    scene, log0 = _rest_rigid(scene, gy)
    if not scene.spheres:
        return scene, log0
    order = sorted(range(len(scene.spheres)), key=lambda k: scene.spheres[k].center[1] - scene.spheres[k].radius)
    placed: list[tuple[int, Sphere]] = []
    new = [None] * len(scene.spheres)
    log = []
    for k in order:
        s = scene.spheres[k]
        x, z = float(s.center[0]), float(s.center[2])
        start = float(s.center[1])
        for _ in range(64):
            y, on = _rest_height(s, x, z, placed, gy, start)
            if len(on) != 1:
                break  # ground, or cradled by several (checked below)
            o = dict(placed)[on[0]]
            dx, dz = x - o.center[0], z - o.center[2]
            if np.hypot(dx, dz) < 1e-9:
                break  # balanced exactly on top: statically stable
            step = (s.radius + o.radius) / np.hypot(dx, dz)
            x, z = o.center[0] + dx * step * 1.0001, o.center[2] + dz * step * 1.0001  # roll off
        cand = Sphere((x, float(y), z), s.radius, s.material)
        trial = rebuild(scene, spheres=[p for _, p in placed] + [cand])
        if not D.is_statically_stable(trial, len(placed)):
            # two-point cradle or similar: roll it clear of everything and drop to the ground
            far = max((np.hypot(x - p.center[0], z - p.center[2]) + s.radius + p.radius) for _, p in placed)
            ang = np.arctan2(z - scene.spheres[k].center[2] + 1e-9, x - scene.spheres[k].center[0] + 1e-9)
            x, z = x + far * np.cos(ang), z + far * np.sin(ang)
            y, _ = _rest_height(s, x, z, placed, gy, start)
            cand = Sphere((x, float(y), z), s.radius, s.material)
        if not np.allclose(cand.center, s.center, atol=1e-9):
            log.append(f"object {k}: moved from {_fmt(s.center)} to {_fmt(cand.center)}, "
                       "where gravity would bring it to rest")
        placed.append((k, cand))
        new[k] = cand
    return rebuild(scene, spheres=new), log0 + log


def _rest_rigid(scene: Scene, gy: float) -> tuple[Scene, list[str]]:
    """Boxes and meshes v0: rest each on the ground (lowest point at ground
    height), so nothing floats or sinks. Stacking them is the contact kernel's
    job (next PR); for now they are only ever set down on the floor."""
    from ..render.scene import Box, Mesh
    log, boxes, meshes = [], [], []
    for i, b in enumerate(scene.boxes):
        y = gy + b.half[1]
        if abs(b.center[1] - y) > 1e-9:
            log.append(f"box {i}: set down on the ground")
        boxes.append(Box((b.center[0], y, b.center[2]), b.half, b.material))
    for i, m in enumerate(scene.meshes):
        dy = gy - float(m.vertices[:, 1].min())
        if abs(dy) > 1e-9:
            log.append(f"mesh {i}: set down on the ground")
            m = Mesh(m.vertices + np.array([0.0, dy, 0.0]), m.faces, m.material)
        meshes.append(m)
    if not log:
        return scene, []
    return rebuild(scene, boxes=boxes, meshes=meshes), log


def _fmt(v) -> str:
    return "(" + ", ".join(f"{float(x):.3g}" for x in v) + ")"


def _frame_extent(scene: Scene):
    """(vertical fill, touches edge) of the subject in the current frame."""
    m = D.subject_mask(scene)
    if not m.any():
        return 0.0, False
    rows = np.where(m.any(axis=1))[0]
    cols = np.where(m.any(axis=0))[0]
    fill = max((rows[-1] - rows[0] + 1) / m.shape[0], (cols[-1] - cols[0] + 1) / m.shape[1] * 0.9)
    edge = bool(m[0].any() or m[-1].any() or m[:, 0].any() or m[:, -1].any())
    return fill, edge


def auto_camera(scene: Scene, target_fill: float = 0.62, probe_width: int = 48) -> tuple[Scene, list[str]]:
    """Try classic three-quarter views in turn and keep the first that shows
    every object, whole, at the target size. Falls back to the best framed.
    The search runs on a small probe image of the same aspect, then the chosen
    view is applied at full resolution (framing doesn't depend on pixel count)."""
    cam = scene.camera
    if cam.width > probe_width:
        from dataclasses import replace
        probe = rebuild(scene, camera=replace(cam, width=probe_width,
                                              height=max(2, round(probe_width * cam.height / cam.width))))
        found, log = auto_camera(probe, target_fill, probe_width)
        if found is probe:
            return scene, []
        return rebuild(found, camera=replace(found.camera, width=cam.width, height=cam.height)), log
    best = None
    for az, el in [(35, 18), (-35, 18), (145, 18), (-145, 18), (35, 35), (-35, 35),
                   (90, 25), (-90, 25), (0, 30), (180, 30), (35, 60)]:
        cand, log = _frame_from(scene, az, el, target_fill)
        if not D.has_subject(cand):
            return scene, []
        problems = [d for d in D.detect_camera(cand)]
        if not problems:
            return cand, log
        if best is None or len(problems) < best[2]:
            best = (cand, log, len(problems))
    return best[0], best[1]


def _frame_from(scene: Scene, azimuth_deg: float, elevation_deg: float,
                target_fill: float) -> tuple[Scene, list[str]]:
    """Three-quarter view a product photographer would start from: slightly
    above, turned off-axis. Starts from the bounding sphere, then dollies in or
    out by measuring the real frame until the subject fills ~60% of it."""
    b = D.subject_bounds(scene)
    if b is None:
        return scene, []
    centre, radius = b
    cam = scene.camera
    half_v = np.radians(cam.fov_deg) / 2
    half_h = np.arctan(np.tan(half_v) * cam.width / cam.height)
    dist = radius / np.sin(min(half_v, half_h) * target_fill)
    az, el = np.radians(azimuth_deg), np.radians(elevation_deg)
    direction = np.array([np.sin(az) * np.cos(el), np.sin(el), np.cos(az) * np.cos(el)])
    gy = D.ground_y(scene)

    def place(d):
        eye = centre + d * direction
        if gy is not None:
            eye[1] = max(eye[1], gy + 0.05 * radius)
        c = Camera(tuple(float(v) for v in eye), tuple(float(v) for v in centre), (0.0, 1.0, 0.0),
                   cam.fov_deg, cam.width, cam.height)
        return rebuild(scene, camera=c)

    out = place(dist)
    for _ in range(12):
        fill, edge = _frame_extent(out)
        if edge:
            dist *= 1.15
        elif fill <= 0:
            break
        elif abs(fill - target_fill) / target_fill > 0.05:
            dist *= fill / target_fill
        else:
            break
        out = place(dist)
    return out, [f"camera placed at {_fmt(out.camera.position)} (azimuth {azimuth_deg}, elevation {elevation_deg}), "
                 f"subject filling {_frame_extent(out)[0]:.0%} of the frame"]


def auto_exposure(scene: Scene, image: np.ndarray, target: float = 0.18) -> tuple[Scene, list[str]]:
    """Scale the light so the subject averages photographic mid-grey, then pull
    back if that would blow out highlights."""
    mask = D.subject_mask(scene)
    mean, _ = D.exposure_stats(image, mask)
    if mean <= 0:
        # no light at all: there is nothing to scale, so light the scene first
        return rebuild(scene, environment=(1.0, 1.0, 1.0)), ["the scene had no light, so a neutral sky was added"]
    gain = target / mean
    # highlight protection on the same per-channel criterion the clipping check uses
    px = image[mask] if mask.any() else image.reshape(-1, 3)
    brightest = float(np.quantile(px.max(axis=1), 1 - D.CLIP_MAX / 2))
    if brightest * gain > 1.0:
        gain = 1.0 / brightest
    if abs(gain - 1.0) < 0.02:
        return scene, []
    env = tuple(float(v * gain) for v in scene.environment)
    return rebuild(scene, environment=env), [f"light scaled x{gain:.3g} so the subject sits at mid-grey"]
