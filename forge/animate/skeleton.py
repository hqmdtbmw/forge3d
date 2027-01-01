"""Procedural biped and analytic two-bone IK.

Proportions follow standard anthropometric ratios of standing height H
(leg ~0.53 H split between thigh and shin, foot ~0.15 H). Y is up, the
character faces +X, and +Z is its left.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

UP = np.array([0.0, 1.0, 0.0])
FORWARD = np.array([1.0, 0.0, 0.0])
LEFT = np.array([0.0, 0.0, 1.0])


@dataclass
class Biped:
    height: float = 1.75

    @property
    def thigh(self): return 0.245 * self.height

    @property
    def shin(self): return 0.246 * self.height

    @property
    def leg(self): return self.thigh + self.shin

    @property
    def foot(self): return 0.15 * self.height

    @property
    def ankle_height(self): return 0.039 * self.height

    @property
    def hip_half_width(self): return 0.05 * self.height

    @property
    def spine(self): return 0.30 * self.height

    @property
    def neck_head(self): return 0.13 * self.height

    def bones(self):
        """(parent joint, child joint, rest length)."""
        out = [("pelvis", "chest", self.spine), ("chest", "head", self.neck_head)]
        for s in ("l", "r"):
            out += [(f"{s}_hip", f"{s}_knee", self.thigh), (f"{s}_knee", f"{s}_ankle", self.shin),
                    (f"{s}_ankle", f"{s}_toe", np.hypot(self.foot * 0.75, self.ankle_height))]
        return out

    contacts = ("l_ankle", "r_ankle", "l_toe", "r_toe")
    # joint radii for ground penetration (ankle and toe sit on their joint height)
    def radius(self, joint: str) -> float:
        return {"ankle": self.ankle_height, "toe": 0.0}.get(joint.split("_")[-1], 0.0)


def two_bone_ik(hip: np.ndarray, target: np.ndarray, l1: float, l2: float, pole: np.ndarray):
    """Knee and (possibly clamped) ankle for a leg reaching `target`.
    The knee bends toward `pole` (a direction, not a point). Vectorised over
    rows. Returns (knee, ankle, clamped) where clamped marks unreachable targets
    pulled back onto the reach sphere (a motion bug the caller should avoid)."""
    hip, target = np.atleast_2d(hip).astype(float), np.atleast_2d(target).astype(float)
    d = target - hip
    dist = np.linalg.norm(d, axis=1)
    reach = (l1 + l2) * (1 - 1e-9)
    clamped = dist > reach
    dist_c = np.clip(dist, abs(l1 - l2) + 1e-9, reach)
    u = d / np.maximum(dist, 1e-12)[:, None]
    ankle = hip + u * dist_c[:, None]
    # knee: law of cosines in the plane of u and the pole
    a = (l1 * l1 - l2 * l2 + dist_c * dist_c) / (2 * dist_c)
    hgt = np.sqrt(np.maximum(l1 * l1 - a * a, 0.0))
    p = np.broadcast_to(np.asarray(pole, dtype=float), u.shape)
    pv = p - (np.sum(p * u, axis=1))[:, None] * u
    norm = np.linalg.norm(pv, axis=1)
    flat = norm < 1e-9
    if flat.any():   # pole along the leg: bend toward any axis perpendicular to it
        alt = np.where(np.abs(u[flat, 1:2]) < 0.9, np.array([0.0, 1.0, 0.0]), np.array([1.0, 0.0, 0.0]))
        alt = alt - np.sum(alt * u[flat], axis=1)[:, None] * u[flat]
        pv = pv.copy()
        pv[flat] = alt
        norm = np.linalg.norm(pv, axis=1)
    pv /= norm[:, None]
    knee = hip + u * a[:, None] + pv * hgt[:, None]
    return knee, ankle, clamped
