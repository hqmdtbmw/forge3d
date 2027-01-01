"""Analytic reference scenes: ground truth that is exact, not captured.

These let the Reality Score harness prove itself before real photo/video
references exist. Real captures plug into the same manifest format later.
"""

from .furnace import furnace_reference
from .drop import bouncing_sphere_reference

__all__ = ["furnace_reference", "bouncing_sphere_reference"]
