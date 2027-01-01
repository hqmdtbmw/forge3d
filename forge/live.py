"""A living world: one state, simulated continuously, viewed from anywhere instantly.

- One source of truth. The World holds the scene; physics writes into it,
  typed edits replace it, and every frame is drawn from it as it is at that
  moment. Nothing is baked into a separate copy that could go stale.
- Alive. `step(dt)` advances the simulation (exact event-driven contact), so
  the world keeps moving whether or not anyone is looking.
- Instant camera. A frame needs only the state and a camera: no per-view
  preparation, no loading. The same state and camera always give the same
  pixels, so a cut or teleport arrives at exactly the state a fresh start would.
- Infinite zoom. Surfaces are analytic and the light is computed per pixel in
  closed form (no textures or baked grids), so there is no level-of-detail
  switch to pop and no resolution limit on the lighting as the camera closes in.

Lighting (live shading): uniform sky light of radiance L. At each visible point
the sky is blocked by other spheres (the cosine-weighted share of each sphere's
solid angle, exact when the sphere is above the horizon, horizon-clipped in
closed form otherwise) and, for points above the ground, by the ground in the
lower hemisphere. Blocked directions don't go dark: they see the blocker's
facing side, lit by the sky as much as that side faces up and by the ground
for the rest (one bounce). It is an approximation of the path-traced film,
measured against it in tests and in the PR.
"""

from __future__ import annotations

import numpy as np

from .render.camera import primary_rays
from .render.scene import Scene

GROUND_LIGHT = 0.9      # the ground's share of sky light as seen from above it
OCCLUDER_LIGHT = GROUND_LIGHT   # kept for the native call: the ground-bounce share on a blocker's underside


def _cap_share(h, sin_a):
    """Cosine-weighted share of the hemisphere covered by a cap of half-angle a whose
    centre is at cos(theta) = h from the normal; clipped smoothly at the horizon."""
    full = h * sin_a ** 2
    part = (h + sin_a) ** 2 * sin_a / 4
    return np.where(h >= sin_a, full, np.where(h > -sin_a, part, 0.0))


def irradiance(scene: Scene, x: np.ndarray, n: np.ndarray, own: np.ndarray) -> np.ndarray:
    """Irradiance / pi (so a white surface with nothing nearby returns the sky radiance)."""
    L = np.asarray(scene.environment, dtype=np.float64)
    alb = np.array([m.albedo for m in scene.materials], dtype=np.float64)
    E = np.tile(L, (len(x), 1))
    if scene.planes:
        p = scene.planes[0]
        gy = float(p.point[1])
        ga = alb[p.material]
        above = x[:, 1] > gy + 1e-9
        down = np.where(above, (1 - n[:, 1]) / 2, 0.0)      # share of the lobe below the horizon
        E += down[:, None] * (ga * L * GROUND_LIGHT - L)
    for k, s in enumerate(scene.spheres):
        d = np.asarray(s.center) - x
        l = np.linalg.norm(d, axis=1)
        sin_a = np.clip(s.radius / np.maximum(l, 1e-12), 0, 1)
        h = np.sum(n * d, axis=1) / np.maximum(l, 1e-12)
        share = np.where(own == k, 0.0, _cap_share(h, sin_a))
        # the blocker's side that faces this point is lit by the sky in proportion to how
        # much it faces up, and by the ground for the rest (one bounce)
        uy = -d[:, 1] / np.maximum(l, 1e-12)
        ga = alb[scene.planes[0].material] if scene.planes else np.zeros(3)
        lit = (1 + uy)[:, None] / 2 + (1 - uy)[:, None] / 2 * ga * GROUND_LIGHT
        E += share[:, None] * (alb[s.material] * L * lit - L)
    return np.maximum(E, 0.0)


def render_live(scene: Scene, camera=None) -> np.ndarray:
    """Linear radiance (H, W, 3) straight from the current state (numpy reference)."""
    cam = camera or scene.camera
    o, d = primary_rays(cam, jitter=None)
    t, idx = scene.intersect(o, d)
    img = np.tile(np.asarray(scene.environment, dtype=np.float64), (len(d), 1))
    hit = idx >= 0
    if hit.any():
        x = o[hit] + t[hit, None] * d[hit]
        n = scene.normal(x, idx[hit], d[hit])
        alb = np.array([m.albedo for m in scene.materials])[scene.object_material[idx[hit]]]
        img[hit] = alb * irradiance(scene, x, n, idx[hit])
    return img.reshape(cam.height, cam.width, 3)


# --- sRGB output ---------------------------------------------------------------

_LUT = None


def _lut():
    global _LUT
    if _LUT is None:
        x = np.arange(4096) / 4095.0
        s = np.where(x <= 0.0031308, 12.92 * x, 1.055 * np.power(x, 1 / 2.4) - 0.055)
        _LUT = np.clip(np.round(s * 255), 0, 255).astype(np.uint8)
    return _LUT


def to_srgb8(linear: np.ndarray) -> np.ndarray:
    q = (np.clip(linear, 0, 1) * 4095.0).astype(np.int32)
    return _lut()[q]


def _basis(cam):
    eye = np.asarray(cam.position, dtype=np.float64)
    fwd = np.asarray(cam.look_at, dtype=np.float64) - eye
    fwd /= np.linalg.norm(fwd)
    right = np.cross(fwd, np.asarray(cam.up, dtype=np.float64)); right /= np.linalg.norm(right)
    up = np.cross(right, fwd)
    return eye, fwd, right, up, float(np.tan(np.radians(cam.fov_deg) / 2))


class LiveView:
    """Draws the current state in native code when a C compiler is available,
    else with the numpy reference (same formula)."""

    def __init__(self, threads: int | None = None, native: bool = True):
        import os
        self.threads = int(threads or os.cpu_count() or 1)
        self.lib = None
        if native:
            from .runtime_native import load
            self.lib = load()

    @property
    def backend(self) -> str:
        return "native" if self.lib is not None else "numpy"

    def srgb8(self, scene: Scene, camera=None) -> np.ndarray:
        cam = camera or scene.camera
        if self.lib is None:
            return to_srgb8(render_live(scene, cam))
        eye, fwd, right, up, half = _basis(cam)
        f32 = lambda a: np.ascontiguousarray(a, dtype=np.float32)
        alb = np.array([m.albedo for m in scene.materials], dtype=np.float64)
        C = f32([s.center for s in scene.spheres] or np.zeros((0, 3)))
        R = f32([s.radius for s in scene.spheres] or np.zeros(0))
        A = f32([alb[s.material] for s in scene.spheres] or np.zeros((0, 3)))
        g = scene.planes[0] if scene.planes else None
        galb = f32(alb[g.material] if g else np.zeros(3))
        sky = f32(scene.environment)
        keep = [f32(v) for v in (eye, fwd, right, up)]
        out = np.empty((cam.height, cam.width, 3), dtype=np.uint8)
        lut = np.ascontiguousarray(_lut())
        self.lib.forge_render_live(cam.width, cam.height, *[k.ctypes.data for k in keep], half, cam.width / cam.height,
                                   len(R), C.ctypes.data, R.ctypes.data, A.ctypes.data,
                                   int(g is not None), float(g.point[1]) if g else 0.0, galb.ctypes.data, sky.ctypes.data,
                                   OCCLUDER_LIGHT, GROUND_LIGHT, lut.ctypes.data, out.ctypes.data, self.threads)
        return out


# --- the world ------------------------------------------------------------------

class World:
    """One state, always simulating. Spheres fall under gravity and bounce on the
    ground with exact event-driven contact; edits and views act on the same state."""

    def __init__(self, scene: Scene, g: float = 9.81, restitution: float = 0.6, rest_speed: float = 1e-3):
        self.scene, self.g, self.e, self.rest_speed = scene, g, restitution, rest_speed
        self.t = 0.0
        self.vel = np.zeros((len(scene.spheres), 3))
        self.resting = np.zeros(len(scene.spheres), dtype=bool)
        self.edits = []

    # state
    def _pos(self):
        return np.array([s.center for s in self.scene.spheres], dtype=np.float64).reshape(-1, 3)

    def _set_pos(self, pos):
        from dataclasses import replace
        self.scene.spheres[:] = [replace(s, center=tuple(float(v) for v in p)) for s, p in zip(self.scene.spheres, pos)]

    def state_hash(self) -> str:
        import hashlib
        h = hashlib.sha256()
        h.update(np.float64(self.t).tobytes())
        h.update(self._pos().tobytes())
        h.update(self.vel.tobytes())
        return h.hexdigest()

    def _ground(self):
        return float(self.scene.planes[0].point[1]) if self.scene.planes else -np.inf

    def _resolve_ground(self, pos, vel, rad, gy):
        """Bounce or settle every ball touching the ground and not moving away
        (including balls that start on it, or that an edit put on or into it)."""
        if not np.isfinite(gy):
            return
        below = pos[:, 1] < gy + rad
        pos[below, 1] = gy + rad[below]          # an edit can push a ball into the floor: lift it out
        touch = (~self.resting) & (pos[:, 1] - (gy + rad) <= 1e-9) & (vel[:, 1] <= 0)
        vel[touch, 1] *= -self.e
        settle = touch & (vel[:, 1] < self.rest_speed)
        vel[settle, 1] = 0.0
        self.resting |= settle

    def step(self, dt: float):
        """Advance the simulation by dt, exactly (impacts at their true times)."""
        from .physics.contact import _time_of_impact
        pos, vel = self._pos(), self.vel
        rad = np.array([s.radius for s in self.scene.spheres])
        gy = self._ground()
        left = dt
        self._resolve_ground(pos, vel, rad, gy)
        for _ in range(10_000):
            if left <= 0:
                break
            toi = np.array([np.inf if self.resting[k] or not np.isfinite(gy) else
                            _time_of_impact(pos[k, 1], vel[k, 1], rad[k], self.g, gy) for k in range(len(rad))])
            s = min(left, toi.min()) if len(toi) else left
            moving = ~self.resting
            pos += vel * s
            pos[moving, 1] -= 0.5 * self.g * s * s
            vel[moving, 1] -= self.g * s
            left -= s
            if len(toi) and toi.min() <= s + 1e-15:
                self._resolve_ground(pos, vel, rad, gy)
        self.t += dt
        self._set_pos(pos)

    def edit(self, text: str) -> str:
        """A typed edit on the one state (forge.act). Positions stay as edited (no
        still-scene settling: the simulation carries on from them), and every surviving
        ball keeps its own motion, matched by identity, not by list position."""
        from .act import apply
        old = list(self.scene.spheres)
        new, msg = apply(self.scene, text, settle_edits=False)
        n1 = len(new.spheres)
        vel = np.zeros((n1, 3)); rest = np.zeros(n1, dtype=bool)
        same_count = len(old) == n1
        for k, s in enumerate(new.spheres):
            i = next((i for i, o in enumerate(old) if o is s), None)
            if i is None and same_count:
                i = k                      # edited in place (moved, resized, recoloured)
            if i is not None:
                vel[k], rest[k] = self.vel[i], self.resting[i]
                if rest[k] and abs(s.center[1] - old[i].center[1]) > 1e-12:
                    rest[k] = False        # moved off its resting height: let it fall or be lifted
        self.scene, self.vel, self.resting = new, vel, rest
        self.edits.append((self.t, text))
        return msg


# --- gates ----------------------------------------------------------------------

def _demo_world(width=640, height=360) -> World:
    """The repaired demo scene with its balls lifted, so the world has motion to show."""
    import json
    from dataclasses import replace
    from pathlib import Path
    from .perfect import perfect
    from .perfect.repair import rebuild
    src = Scene.from_dict(json.loads((Path(__file__).resolve().parents[1] / "examples/perfect/rubbish.json").read_text()))
    small = perfect(rebuild(src, camera=replace(src.camera, width=64, height=36))).scene
    sc = rebuild(small, camera=replace(small.camera, width=width, height=height))
    sc.spheres[:] = [replace(s, center=(s.center[0], s.center[1] + 0.4 + 0.3 * k, s.center[2]))
                     for k, s in enumerate(sc.spheres)]
    return World(sc)


def gate_alive(seconds=6.0, hz=60) -> dict:
    import time
    runs = []
    for _ in range(2):
        w = _demo_world()
        hashes, cost = [], []
        y0 = w._pos()[:, 1].copy()
        moved = 0
        for _ in range(int(seconds * hz)):
            t0 = time.perf_counter()
            w.step(1.0 / hz)
            cost.append(time.perf_counter() - t0)
            hashes.append(w.state_hash())
        moved = float(np.abs(w._pos()[:, 1] - y0).max())
        runs.append((hashes, cost, moved))
    same = runs[0][0] == runs[1][0]
    c = np.array(runs[0][1]) * 1000
    changes = len(set(runs[0][0]))
    return {"ticks": len(runs[0][0]), "distinct_states": changes, "max_drop_m": round(runs[0][2], 3),
            "step_ms_p50": round(float(np.median(c)), 4), "step_ms_p95": round(float(np.percentile(c, 95)), 4),
            "replay_identical": same, "passed": same and changes == len(runs[0][0]) and runs[0][2] > 0.1}


def gate_instant_camera(view: LiveView, n=120, width=1280, height=720, seed=0) -> dict:
    """Random cuts and teleports mid-simulation: time to the first correct frame, and
    whether it equals a fresh start at the same moment (deterministic arrival)."""
    import time
    from dataclasses import replace
    rng = np.random.default_rng(seed)
    w = _demo_world(width, height)
    lat, equal = [], 0
    view.srgb8(w.scene)   # first use builds nothing per camera; this only warms the caches of the OS
    for i in range(n):
        w.step(1 / 60)
        az, el, r = rng.uniform(0, 2 * np.pi), rng.uniform(0.05, 1.2), rng.uniform(1.0, 12.0)
        tgt = np.array(w.scene.camera.look_at)
        pos = tgt + r * np.array([np.cos(el) * np.cos(az), np.sin(el), np.cos(el) * np.sin(az)])
        cam = replace(w.scene.camera, position=tuple(pos), width=width, height=height,
                      fov_deg=float(rng.uniform(25, 75)))
        t0 = time.perf_counter()
        img = view.srgb8(w.scene, cam)
        lat.append((time.perf_counter() - t0) * 1000)
        if i % 20 == 0:        # fresh world stepped to the same tick, same camera
            fresh = _demo_world(width, height)
            for _ in range(i + 1):
                fresh.step(1 / 60)
            equal += int(np.array_equal(view.srgb8(fresh.scene, cam), img))
    checks = (n + 19) // 20
    lat = np.array(lat)
    return {"resolution": [width, height], "cuts": n, "first_frame_ms_p50": round(float(np.median(lat)), 2),
            "first_frame_ms_p95": round(float(np.percentile(lat, 95)), 2), "budget_ms": round(1000 / 60, 1),
            "arrivals_identical_to_fresh_start": f"{equal}/{checks}", "backend": view.backend,
            "passed": float(np.percentile(lat, 95)) <= 1000 / 60 and equal == checks}


def gate_infinite_zoom(view: LiveView, frames=300, width=320, height=180) -> dict:
    """Dolly from 100 m to 1 cm above a ball's surface on a log scale. A pop is a frame
    whose change from the previous frame is over 3x the typical change around it."""
    from dataclasses import replace
    w = _demo_world(width, height)
    for _ in range(240):
        w.step(1 / 60)                     # let the balls land
    s = max(w.scene.spheres, key=lambda q: q.radius)
    c = np.asarray(s.center)
    direction = np.array([0.6, 0.5, 0.62]); direction /= np.linalg.norm(direction)
    surf = c + s.radius * direction
    dist = np.geomspace(100.0, 0.01, frames)
    imgs = []
    for dd in dist:
        cam = replace(w.scene.camera, position=tuple(surf + dd * direction), look_at=tuple(c),
                      width=width, height=height, fov_deg=40)
        imgs.append(view.srgb8(w.scene, cam).astype(np.float64) / 255)
    imgs = np.array(imgs)
    change = np.abs(np.diff(imgs, axis=0)).mean(axis=(1, 2, 3))
    pops = 0
    for i in range(len(change)):
        lo, hi = max(0, i - 5), min(len(change), i + 6)
        around = np.median(np.delete(change[lo:hi], i - lo))
        if change[i] > 3 * max(around, 2 / 255 / 10):
            pops += 1
    finite = bool(np.isfinite(imgs).all())
    return {"range_m": [100.0, 0.01], "frames": frames, "pops": pops, "finite": finite,
            "max_frame_change": round(float(change.max()), 4), "median_frame_change": round(float(np.median(change)), 5),
            "passed": pops == 0 and finite}


def gate_edit_propagates(view: LiveView) -> dict:
    """A typed edit on the one state shows on the very next frame."""
    import time
    w = _demo_world(320, 180)
    for _ in range(120):
        w.step(1 / 60)
    before = view.srgb8(w.scene)
    t0 = time.perf_counter()
    msg = w.edit("make the big ball blue")
    after = view.srgb8(w.scene)
    ms = (time.perf_counter() - t0) * 1000
    changed = float((np.abs(after.astype(int) - before.astype(int)).sum(axis=2) > 30).mean())
    return {"edit": "make the big ball blue", "did": msg, "edit_to_visible_ms": round(ms, 2),
            "pixels_changed": round(changed, 4), "passed": changed > 0.001}


def gate_quality_vs_film(spp=1024) -> dict:
    """Live shading against the path-traced film on the same still scene."""
    from .render.pathtracer import render
    from .score import delta_e2000, ssim
    w = _demo_world(160, 90)
    for _ in range(300):
        w.step(1 / 60)
    live = render_live(w.scene)
    film = render(w.scene, spp=spp, seed=0)
    q = {"ssim": round(ssim(live, film), 4), "delta_e2000": round(delta_e2000(live, film), 3)}
    q["invisible"] = q["ssim"] >= 0.98 and q["delta_e2000"] <= 1.0
    q["passed"] = q["invisible"]
    return q


def main(argv=None) -> int:
    import argparse
    import json
    from pathlib import Path
    ap = argparse.ArgumentParser(prog="forge.live", description="Gates for the living world: alive, instant camera, "
                                 "infinite zoom, one source of truth, quality vs film.")
    ap.add_argument("--json", type=Path)
    ap.add_argument("--diagnostic", action="store_true",
                    help="exit on everything except first-frame time, which depends on the hardware (for CI)")
    a = ap.parse_args(argv)
    view = LiveView()
    rep = {"alive": gate_alive(), "instant_camera": gate_instant_camera(view),
           "infinite_zoom": gate_infinite_zoom(view), "one_source_edit": gate_edit_propagates(view),
           "quality_vs_film": gate_quality_vs_film()}
    for k, v in rep.items():
        print(f"{'PASS' if v['passed'] else 'FAIL'}  {k}: {({x: y for x, y in v.items() if x != 'passed'})}")
    if a.diagnostic:
        ic = rep["instant_camera"]
        ok = all(v["passed"] for k, v in rep.items() if k != "instant_camera") and \
            ic["arrivals_identical_to_fresh_start"].split("/")[0] == ic["arrivals_identical_to_fresh_start"].split("/")[1]
    else:
        ok = all(v["passed"] for v in rep.values())
    if a.json:
        a.json.write_text(json.dumps(rep, indent=2, default=float))
    return 0 if ok else 1


if __name__ == "__main__":
    import sys
    sys.exit(main())
