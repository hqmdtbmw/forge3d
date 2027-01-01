"""Baseline progressive path tracer (numpy, CPU). First renderer in the lane."""

from .scene import Scene, Sphere, Plane, Box, Mesh, Material, Camera
from .pathtracer import render

__all__ = ["Scene", "Sphere", "Plane", "Box", "Mesh", "Material", "Camera", "render"]
