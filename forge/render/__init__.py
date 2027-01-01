"""Baseline progressive path tracer (numpy, CPU). First renderer in the lane."""

from .scene import Scene, Sphere, Plane, Material, Camera
from .pathtracer import render

__all__ = ["Scene", "Sphere", "Plane", "Material", "Camera", "render"]
