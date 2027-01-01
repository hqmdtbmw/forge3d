"""Perfection loop: the FORGE law in code (docs/architecture.md, invention 6).

The caller supplies intent, even a broken or "rubbish" scene. The engine finds
every defect it can measure, repairs it, and repeats until the perfection gate
passes: no arranging, checking, lighting or camera skill needed from the caller.
"""

from .defects import Defect, detect_all
from .loop import PerfectionResult, perfect

__all__ = ["Defect", "detect_all", "PerfectionResult", "perfect"]
