"""Physics-axis metrics on sampled trajectories.

A trajectory is an array shaped (N, 1 + 3*K): column 0 is time in seconds,
then x, y, z for each of K bodies. y is up. This is the same layout the CLI reads
from CSV, so any solver in any language can be scored.
"""

from __future__ import annotations

import numpy as np


def _split(traj: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    traj = np.asarray(traj, dtype=np.float64)
    if traj.ndim != 2 or traj.shape[1] < 4 or (traj.shape[1] - 1) % 3:
        raise ValueError(f"trajectory must be (N, 1+3K), got {traj.shape}")
    if not np.isfinite(traj).all():
        raise ValueError("trajectory contains NaN or Inf")
    t = traj[:, 0]
    if np.any(np.diff(t) <= 0):
        raise ValueError("trajectory time column must be strictly increasing")
    pos = traj[:, 1:].reshape(len(t), -1, 3)
    return t, pos


def trajectory_rmse(candidate: np.ndarray, reference: np.ndarray) -> float:
    """RMS position error (metres) at the reference sample times.

    The candidate is linearly resampled onto the reference timeline, so solvers
    may use any step size. Reference times outside the candidate's span are an error.
    """
    tc, pc = _split(candidate)
    tr, pr = _split(reference)
    if pc.shape[1] != pr.shape[1]:
        raise ValueError("candidate and reference track a different number of bodies")
    if tr[0] < tc[0] - 1e-9 or tr[-1] > tc[-1] + 1e-9:
        raise ValueError("candidate does not cover the reference time span")
    res = np.empty_like(pr)
    for k in range(pr.shape[1]):
        for d in range(3):
            res[:, k, d] = np.interp(tr, tc, pc[:, k, d])
    return float(np.sqrt(np.mean(np.sum((res - pr) ** 2, axis=-1))))


def max_penetration_plane(trajectory: np.ndarray, radii: list[float], plane_y: float = 0.0) -> float:
    """Deepest a sphere ever sinks below a ground plane, in metres (0 = never)."""
    _, pos = _split(trajectory)
    r = np.asarray(radii, dtype=np.float64)
    if r.shape != (pos.shape[1],):
        raise ValueError("need one radius per body")
    depth = (plane_y + r)[None, :] - pos[:, :, 1]
    return float(max(0.0, depth.max()))


def max_penetration_pairs(trajectory: np.ndarray, radii: list[float]) -> float:
    """Deepest sphere-sphere overlap over the trajectory, in metres (0 = never)."""
    _, pos = _split(trajectory)
    r = np.asarray(radii, dtype=np.float64)
    worst = 0.0
    for i in range(pos.shape[1]):
        for j in range(i + 1, pos.shape[1]):
            d = np.linalg.norm(pos[:, i] - pos[:, j], axis=-1)
            worst = max(worst, float(np.max(r[i] + r[j] - d)))
    return worst


def rest_position_error(candidate: np.ndarray, reference: np.ndarray) -> float:
    """Distance between final resting positions (metres): catches slow sinking/drift."""
    _, pc = _split(candidate)
    _, pr = _split(reference)
    return float(np.max(np.linalg.norm(pc[-1] - pr[-1], axis=-1)))
