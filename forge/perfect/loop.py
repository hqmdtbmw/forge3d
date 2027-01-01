"""The perfection loop.

    detect -> repair -> detect ... until nothing the protocol can see is wrong,
    then render progressively until noise is under target, then gate.

Shot score (0-100) is the geometric mean of the axes below. An axis is 1.0 when
it meets its target, so a shot scores 100 exactly when every check in this
protocol version passes. Any remaining defect is a hard gate failure. The score
is honest about scope: 100 means "nothing this version measures is wrong", and
each new detector raises the bar (see docs/blind-spots.md).
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass, field

import numpy as np

from ..render import render
from ..render.scene import Scene
from . import defects as D
from . import repair as R

GEOMETRY_KINDS = {"interpenetration", "floating", "unstable", "no_ground"}
CAMERA_KINDS = {"off_frame", "too_small", "too_tight", "camera_inside", "hidden_object"}


@dataclass
class PerfectionResult:
    scene: Scene
    image: np.ndarray
    passed: bool
    shot_score: float
    defects_found: list
    repairs: list
    remaining: list
    spp: int
    seconds: float
    axes: dict = field(default_factory=dict)
    locked: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {"passed": self.passed, "locked": self.locked, "shot_score": round(self.shot_score, 2), "axes": self.axes,
                "defects_found": [d.to_dict() for d in self.defects_found], "repairs": self.repairs,
                "remaining": [d.to_dict() for d in self.remaining], "spp": self.spp,
                "seconds": round(self.seconds, 3)}


def _render_halves(scene: Scene, spp: int, seed: int):
    a = render(scene, spp=max(1, spp // 2), seed=seed)
    b = render(scene, spp=max(1, spp // 2), seed=seed + 7919)
    return a, b


def perfect(scene: Scene, budget_seconds: float = 60.0, max_spp: int = 1024,
            seed: int = 0, keep_camera: bool = False) -> PerfectionResult:
    """Take any scene, however broken, and return the repaired, rendered, gated shot.

    keep_camera=True makes the camera a *locked creative choice*: the engine never
    moves it. If the locked camera can't meet the gate (say it shows nothing), the
    shot fails with a `locked_choice_infeasible` defect that says so, rather than
    the engine quietly overriding the choice. With keep_camera=False the camera is
    an advisory default the engine may replace.

    max_spp caps the samples per pixel of every render the loop makes, previews
    included, so the work never exceeds what the caller allowed."""
    if max_spp < 2:
        raise ValueError("max_spp must be at least 2 (the noise estimate needs two halves)")
    t0 = time.perf_counter()
    found, repairs = [], []

    def note(defs):
        for d in defs:
            if not any(f.kind == d.kind and f.target == d.target for f in found):
                found.append(d)

    # 1. Scene-level repairs until the scene is physically and photographically sane.
    #    Geometry first, so the camera frames where things really end up.
    for _ in range(8):
        defs = D.detect_geometry(scene) + D.detect_materials(scene) + D.detect_camera(scene)
        note(defs)
        kinds = {d.kind for d in defs}
        if not kinds:
            break
        if "no_ground" in kinds:
            scene, log = R.add_ground(scene); repairs += log
        if "impossible_material" in kinds:
            scene, log = R.fix_materials(scene); repairs += log
        if kinds & GEOMETRY_KINDS:
            scene, log = R.settle(scene); repairs += log
        if kinds & CAMERA_KINDS and not keep_camera:
            scene, log = R.auto_camera(scene)
            if log and log[0] not in repairs:
                repairs += log
        if kinds <= CAMERA_KINDS and keep_camera:
            break  # only the locked camera is left wrong; repairing it would override the choice
    if not keep_camera and not repairs_has_camera(repairs):
        scene, log = R.auto_camera(scene); repairs += log

    # 2. Exposure, from a cheap preview.
    for _ in range(3):
        preview = render(scene, spp=min(16, max_spp), seed=seed + 1)
        defs = D.detect_exposure(preview, D.subject_mask(scene))
        note(defs)
        if not defs:
            break
        scene, log = R.auto_exposure(scene, preview)
        repairs += log
        if not log:
            break

    # 3. Progressive render until noise is under target or the budget runs out.
    spp = min(16, max_spp)
    first = True
    while True:
        a, b = _render_halves(scene, spp, seed + 11)
        noise = D.relative_noise(a, b)
        if first:
            note(D.detect_noise(a, b))
            first = False
        elapsed = time.perf_counter() - t0
        if noise <= D.NOISE_MAX or spp >= max_spp:
            break
        per_spp = elapsed / max(spp, 1)
        nxt = min(spp * 2, max_spp)
        if elapsed + per_spp * nxt > budget_seconds:
            break
        spp = nxt
    spp = 2 * max(1, spp // 2)  # what was actually rendered: two equal halves
    if spp > 16 and noise <= D.NOISE_MAX:
        repairs.append(f"rendered {spp} samples per pixel to bring noise to {noise:.2%}")
    image = (a + b) / 2
    seconds = time.perf_counter() - t0

    # 4. Final gate: run every detector on the finished shot.
    remaining = D.detect_all(scene, image, (a, b))
    if keep_camera:
        cam = [d for d in remaining if d.kind in CAMERA_KINDS]
        if cam:
            remaining.append(D.Defect("locked_choice_infeasible",
                                      "the locked camera can't meet the gate: " + "; ".join(d.detail for d in cam),
                                      float(len(cam))))
    mean, clipped = D.exposure_stats(image, D.subject_mask(scene))
    axes = {
        "physics": 1.0 if not [d for d in remaining if d.kind in GEOMETRY_KINDS] else 0.0,
        "materials": 1.0 if not [d for d in remaining if d.kind == "impossible_material"] else 0.0,
        "framing": 1.0 if not [d for d in remaining if d.kind in CAMERA_KINDS] else 0.0,
        "exposure": 1.0 if D.EXPOSURE_RANGE[0] <= mean <= D.EXPOSURE_RANGE[1] and clipped <= D.CLIP_MAX
        else max(0.0, 1 - abs(math.log(max(mean, 1e-6) / 0.18))),
        "noise": min(1.0, D.NOISE_MAX / max(noise, 1e-12)),
        "cost": 1.0 if seconds <= budget_seconds else budget_seconds / seconds,
    }
    geo = math.exp(sum(math.log(max(v, 1e-9)) for v in axes.values()) / len(axes))
    passed = not remaining and seconds <= budget_seconds
    return PerfectionResult(scene, image, passed, 100.0 * geo if passed else 0.0, found, repairs,
                            remaining, spp, seconds, {k: round(v, 4) for k, v in axes.items()},
                            {"camera": keep_camera})


def repairs_has_camera(repairs: list[str]) -> bool:
    return any(r.startswith("camera placed") for r in repairs)

