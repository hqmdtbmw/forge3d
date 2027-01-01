"""Bridge typed engine actions to stable, atomic semantic graph patches.

The legacy text action engine operates on native sphere scenes. This bridge
supports edits to existing spheres; structural changes use explicit graph
patches so identity is never guessed from shifted array indices.
"""
from __future__ import annotations
import re
import copy
from dataclasses import asdict
import json

from .engine_scene import to_engine_scene, UnsupportedScene
from .scenegraph import digest
from .scenegraph_edits import apply_patches


def _add_content_node(graph, patches, reserved, kind, params):
    spec = {"kind": kind, "params": params, "inputs": []}
    key = ("mat." if kind == "material" else "geom.") + digest(spec)[:24]
    spec["id"] = key
    if key in reserved:
        if reserved[key] != spec:
            raise ValueError("content node ID collision: " + key)
    else:
        reserved[key] = spec
        patches.append({"op": "add", "node": key, "path": [], "value": spec})
    return key


def scene_delta(graph, before, after, object_ids):
    """Translate an observed sphere edit, including any repair movement, by ID."""
    if len(before.spheres) != len(object_ids) or len(after.spheres) != len(object_ids):
        raise UnsupportedScene("structural edits require explicit graph add/remove patches")
    if before.planes != after.planes or before.environment != after.environment:
        raise UnsupportedScene("this graph version cannot encode plane or environment edits")
    if getattr(before, "boxes", []) or getattr(before, "meshes", []):
        raise UnsupportedScene("legacy actions only support sphere-only graphs")
    if getattr(after, "boxes", []) or getattr(after, "meshes", []):
        raise UnsupportedScene("legacy actions cannot introduce boxes or meshes")
    patches = []
    reserved = {k: n.spec() for k, n in graph.nodes.items()}
    for old, new, key in zip(before.spheres, after.spheres, object_ids):
        inst = graph.nodes[key].spec()
        geometry_id, material_id = inst["inputs"]
        geom = graph.nodes[geometry_id].spec()
        if geom["kind"] != "sphere":
            raise UnsupportedScene("legacy action requires sphere geometry")
        params = geom["params"]
        if new.radius != old.radius:
            geometry_id = _add_content_node(graph, patches, reserved, "sphere",
                {"center": params["center"], "radius": float(new.radius)})
        old_rgb = tuple(before.materials[old.material].albedo)
        new_rgb = tuple(after.materials[new.material].albedo)
        if new_rgb != old_rgb:
            material_id = _add_content_node(graph, patches, reserved, "material",
                                          {"albedo": list(new_rgb)})
        if (geometry_id, material_id) != tuple(inst["inputs"]):
            patches.append({"op": "set", "node": key, "path": ["inputs"],
                            "value": [geometry_id, material_id]})
        if tuple(new.center) != tuple(old.center):
            center = params["center"]
            translation = [float(new.center[i] - center[i]) for i in range(3)]
            patches.append({"op": "set", "node": key, "path": ["params", "translation"],
                            "value": translation})
    return patches


def settings_patches(before, after, graph=None):
    """Route scene settings to canonical world nodes when a world is present."""
    patches=[]
    world=graph.world_ids() if graph is not None else None
    if before.camera!=after.camera:
        camera=json.loads(json.dumps(asdict(after.camera),allow_nan=False))
        if world:
            for field,value in camera.items():
                patches.append({"op":"set","node":world["camera"],"path":["params",field],"value":value})
        else:
            patches.append({"op":"set","node":"$scene","path":["camera"],"value":camera})
    if tuple(before.environment)!=tuple(after.environment):
        if world:
            patches.append({"op":"set","node":world["environment"],"path":["params","radiance"],
                            "value":[float(x) for x in after.environment]})
        else:
            patches.append({"op":"set","node":"$scene","path":["environment"],
                            "value":[float(x) for x in after.environment]})
    return patches


def apply_graph(graph, text, *, expected_source_hash, action=None):
    """Run the actual legacy action and emit an atomic, replayable graph delta.

    Unsupported actions fail explicitly. Passing action is useful for testing
    the bridge; production defaults to forge.act.apply on the integrated tree.
    """
    if expected_source_hash != graph.source_hash:
        raise ValueError("stale action: source hash changed")
    if re.search(r"\b(add|remove|delete)\b", text, re.I):
        raise UnsupportedScene("use typed graph patches for structural edits")
    scene, ids = to_engine_scene(graph, native_only=True, authoring=True)
    if getattr(scene,"boxes",[]) or getattr(scene,"meshes",[]):
        raise UnsupportedScene("legacy action requires spheres and optional planes")
    if action is None:
        from .act import apply as action
    updated, message = action(scene, text)
    normalized=copy.copy(updated)
    normalized.camera,normalized.environment=scene.camera,scene.environment
    patches = settings_patches(scene,updated,graph)
    patches += scene_delta(graph, scene, normalized, ids[:len(scene.spheres)])
    result = apply_patches(graph, patches, expected_source_hash=expected_source_hash)
    return result, message
