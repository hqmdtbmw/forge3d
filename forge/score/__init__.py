"""Reality Score Protocol v0: per-axis metrics combined into one gated score."""

from .image import psnr, ssim, delta_e2000, linear_to_srgb
from .physics import trajectory_rmse, max_penetration_plane, rest_position_error
from .reality import AxisResult, RealityReport, score_image, score_trajectory, score_cost, combine

__all__ = [
    "psnr", "ssim", "delta_e2000", "linear_to_srgb",
    "trajectory_rmse", "max_penetration_plane", "rest_position_error",
    "AxisResult", "RealityReport", "score_image", "score_trajectory", "score_cost", "combine",
]
