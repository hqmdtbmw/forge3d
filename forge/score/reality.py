"""Combine per-axis metrics into one Reality Score (0-100) with hard gates.

Each axis maps raw metrics to a 0..1 sub-score with a fixed, documented curve,
so scores are comparable across runs, machines and models. Gates are pass/fail
physical laws (e.g. "never interpenetrate"): failing any gate makes the scene
fail regardless of how good the other numbers look.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, asdict

import numpy as np

from . import image as im
from . import physics as ph


def _lin(x: float, lo: float, hi: float) -> float:
    """0 at lo, 1 at hi, clamped."""
    if math.isinf(x):
        return 1.0 if (x > 0) == (hi > lo) else 0.0
    return float(np.clip((x - lo) / (hi - lo), 0.0, 1.0))


@dataclass
class AxisResult:
    axis: str
    score: float                      # 0..1
    metrics: dict = field(default_factory=dict)
    gates: dict = field(default_factory=dict)  # name -> bool

    @property
    def passed(self) -> bool:
        return all(self.gates.values())


@dataclass
class RealityReport:
    scene: str
    reality_score: float              # 0..100, 0 if any gate fails
    passed: bool
    axes: list

    def to_dict(self) -> dict:
        return {
            "scene": self.scene,
            "reality_score": round(self.reality_score, 2),
            "passed": self.passed,
            "axes": [dict(asdict(a), passed=a.passed) for a in self.axes],
        }


def score_image(candidate: np.ndarray, reference: np.ndarray, gates: dict | None = None) -> AxisResult:
    """Image axis. Curves: PSNR 20->50 dB, SSIM 0.5->1.0, Delta E 10->0."""
    gates = gates or {}
    p = im.psnr(candidate, reference)
    s = im.ssim(candidate, reference)
    de = im.delta_e2000(candidate, reference)
    sub = (_lin(p, 20, 50) + _lin(s, 0.5, 1.0) + _lin(de, 10, 0)) / 3
    g = {}
    if "psnr_min" in gates:
        g["psnr_min"] = p >= gates["psnr_min"]
    if "delta_e_max" in gates:
        g["delta_e_max"] = de <= gates["delta_e_max"]
    return AxisResult("image", sub, {"psnr_db": p, "ssim": s, "delta_e2000": de}, g)


def score_trajectory(candidate: np.ndarray, reference: np.ndarray, radii: list[float],
                     length_scale: float, gates: dict | None = None,
                     plane_y: float | None = 0.0) -> AxisResult:
    """Physics axis. RMSE and rest error are judged relative to `length_scale`
    (e.g. object radius): sub-score = exp(-err / length_scale)."""
    gates = gates or {}
    rmse = ph.trajectory_rmse(candidate, reference)
    rest = ph.rest_position_error(candidate, reference)
    pen = ph.max_penetration_plane(candidate, radii, plane_y) if plane_y is not None else 0.0
    pen = max(pen, ph.max_penetration_pairs(candidate, radii))
    sub = 0.5 * math.exp(-rmse / length_scale) + 0.5 * math.exp(-rest / length_scale)
    g = {"no_interpenetration": pen <= gates.get("penetration_max", 1e-6)}
    if "rmse_max" in gates:
        g["rmse_max"] = rmse <= gates["rmse_max"]
    return AxisResult("physics", sub, {"rmse_m": rmse, "rest_error_m": rest,
                                       "max_penetration_m": pen}, g)


def score_cost(seconds: float | None, budget_seconds: float) -> AxisResult:
    """Cost axis: 1.0 at or under budget, halving for every doubling over it.
    Over budget is a gate failure: FORGE's promise is minutes on a small laptop.

    seconds=None means the time was never measured. That is not a pass: the
    axis scores 0 and the `timing_verified` gate fails, so an unmeasured
    candidate can never claim to be within budget."""
    if seconds is None:
        return AxisResult("cost", 0.0, {"seconds": None, "budget_seconds": budget_seconds},
                          {"timing_verified": False})
    if not math.isfinite(seconds) or seconds < 0:
        raise ValueError(f"seconds must be a finite, non-negative number, got {seconds!r}")
    sub = 1.0 if seconds <= budget_seconds else budget_seconds / seconds
    return AxisResult("cost", sub, {"seconds": seconds, "budget_seconds": budget_seconds},
                      {"timing_verified": True, "within_budget": seconds <= budget_seconds})


def combine(scene: str, axes: list[AxisResult], weights: dict | None = None) -> RealityReport:
    """Weighted geometric mean of axis scores, x100. A geometric mean means one
    terrible axis cannot be hidden by excellent others."""
    weights = weights or {}
    tot = sum(weights.get(a.axis, 1.0) for a in axes)
    logsum = sum(weights.get(a.axis, 1.0) * math.log(max(a.score, 1e-9)) for a in axes)
    value = 100.0 * math.exp(logsum / tot)
    passed = all(a.passed for a in axes)
    return RealityReport(scene, value if passed else 0.0, passed, axes)
