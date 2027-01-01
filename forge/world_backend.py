"""Typed handoff from the semantic compiler to a renderer-owned backend.

The renderer supplies its implementation. Missing capabilities are rejected,
not approximated. A backend's capability declaration is not visual evidence.
"""
from __future__ import annotations
from pathlib import Path
from typing import Any, Protocol, Iterable
import copy
import re
import numpy as np

from .world_graph import load_graph, target_manifest


class UnsupportedFeatures(ValueError):
    def __init__(self, manifest):
        self.manifest = manifest
        super().__init__("backend lacks: " + ", ".join(manifest["unsupported_features"]))


class WorldView:
    """Validated, read-only, lazy access to editable semantic node payloads."""
    def __init__(self, path):
        self.path = Path(path)
        self._graph = load_graph(self.path)
        self.root = self._graph["root"]

    @property
    def graph(self):
        return copy.deepcopy(self._graph)

    def node(self, ident):
        return copy.deepcopy(self._graph["nodes"][ident])

    def array(self, ident, name):
        desc = self.node(ident)["payload"][name]
        a = np.load(self.path / "objects" / (desc["object"] + ".npy"),
                    mmap_mode="r", allow_pickle=False)
        if a.flags.writeable:
            raise ValueError("backend payload must be read-only")
        return a

    def attributes(self, ident):
        # Do not hand out mutable references to the validated graph.
        return copy.deepcopy(self.node(ident)["attributes"])


class WorldBackend(Protocol):
    def capabilities(self) -> Iterable[str]: ...
    def transformations(self, world: WorldView, options: dict) -> list[dict]: ...
    def compile(self, world: WorldView, options: dict) -> Any: ...


def compile_for_backend(path, backend: WorldBackend, options=None, verified_enhancements=()):
    world = WorldView(path)
    options = dict(options or {})
    declared = set(backend.capabilities())
    manifest = target_manifest(world.graph, declared)
    manifest["backend_declared_capabilities"] = sorted(declared)
    if not manifest["supported"]:
        raise UnsupportedFeatures(manifest)
    changes = backend.transformations(world, options)
    if not isinstance(changes, list):
        raise ValueError("backend must explicitly enumerate target transformations")
    trusted = set(verified_enhancements)
    blocked = []
    for change in changes:
        if not isinstance(change, dict) or not {"feature", "kind", "detail"} <= set(change):
            raise ValueError("invalid target transformation")
        pin = change.get("evidence_sha256")
        if (change["kind"] != "enhancement" or not isinstance(pin, str)
                or not re.fullmatch(r"[0-9a-f]{64}", pin) or pin not in trusted):
            blocked.append(change)
    manifest["target_transformations"] = changes
    if blocked:
        manifest["supported"] = False
        manifest["blocked_transformations"] = blocked
        manifest["unsupported_features"] += ["transformation:" + c["feature"] for c in blocked]
        raise UnsupportedFeatures(manifest)
    result = backend.compile(world, options)
    return result, manifest
