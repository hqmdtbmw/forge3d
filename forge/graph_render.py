"""Reference CPU render adapters for the executable semantic graph.

Both the interactive-style preview and the existing offline path tracer consume
the same compiled instances and material identities. This scalar CSG adapter is
a correctness baseline, not a realtime or photorealism performance claim.
"""
from __future__ import annotations

import argparse
import math
from pathlib import Path

import numpy as np

from .imageio import write_png
from .render import Camera, Material, render
from .render.camera import primary_rays
from .scenegraph import CompiledGraph, GroupArtifact, InstanceArtifact, PlaneSurface, compile_graph


def fit_camera(graph: CompiledGraph, width=64, height=48, fov_deg=40.) -> Camera:
    """Frame the conservative union of output bounds, including portrait views."""
    if (type(width) is not int or type(height) is not int or width < 1 or height < 1
            or not math.isfinite(fov_deg) or not 0 < fov_deg < 179):
        raise ValueError("invalid camera dimensions or field of view")
    bounds = graph.all_bounds()
    boxes = [bounds[key] for key in graph.outputs]
    boxes = [b for b in boxes if b is not None]
    if not boxes:
        raise ValueError("cannot frame an empty or nonspatial graph")
    lo = np.min([b[0] for b in boxes], axis=0)
    hi = np.max([b[1] for b in boxes], axis=0)
    center = (lo / 2 + hi / 2)
    radius = float(np.linalg.norm(hi - lo) / 2)
    if not math.isfinite(radius) or radius <= 0:
        raise ValueError("cannot frame degenerate or overflowing bounds")
    vertical = math.radians(fov_deg) / 2
    horizontal = math.atan(math.tan(vertical) * width / height)
    distance = radius * 1.12 / math.sin(min(vertical, horizontal))
    view = np.asarray((1.1, .85, 1.6))
    view = view / np.linalg.norm(view)
    eye = center + view * distance
    if not np.isfinite(eye).all():
        raise ValueError("camera position overflow")
    return Camera(position=tuple(eye), look_at=tuple(center), fov_deg=fov_deg,
                  width=width, height=height)


class GraphScene:
    """Adapter for the path tracer's camera/intersect/normal/material contract."""
    def __init__(self, graph: CompiledGraph, camera=None, environment=None, *, evaluate=True):
        if any(graph.nodes[k].kind in ("mesh","surface") and
               "streams" in graph.nodes[k].spec()["params"] for k in graph.reachable()):
            raise ValueError("vertex streams require a compatible texture-aware renderer")
        self.evaluation = None
        world=graph.world_ids()
        if world and any(graph.nodes[k].kind in {"layer_set","composition"} for k in graph.reachable()):
            raise ValueError("content-addressed world layers require a compatible world backend")
        if world and ("lens_mm" in graph.scene_settings()["camera"] or
                      isinstance(graph.scene_settings()["environment"],dict)):
            raise ValueError("physical Z-up camera/sky requires a compatible world backend")
        if world and evaluate:
            from .world_runtime import evaluate_world
            self.evaluation = evaluate_world(graph)
            graph = self.evaluation.projection
        settings = graph.scene_settings()
        saved_camera = settings.get("camera")
        if saved_camera is not None:
            saved_camera = Camera(**{k: tuple(v) if k in ("position","look_at","up") else v
                                     for k,v in saved_camera.items()})
        self.camera = camera or saved_camera or fit_camera(graph)
        self.environment = tuple(environment if environment is not None else
                                 settings.get("environment", (1., 1., 1.)))
        if len(self.environment) != 3 or not all(np.isfinite(v) and v >= 0 for v in self.environment):
            raise ValueError("environment must contain three finite nonnegative radiances")
        self.instances = []
        bounds = graph.all_bounds()
        instance_bounds = []
        seen = set()
        pending = list(reversed(graph.outputs))
        while pending:
            key = pending.pop()
            if key in seen:
                continue
            seen.add(key)
            artifact = graph.nodes[key].artifact
            if graph.nodes[key].kind == "world":
                pending.append(graph.nodes[key].inputs[0])
            elif isinstance(artifact, InstanceArtifact):
                self.instances.append(artifact)
                instance_bounds.append(bounds[key])
            elif isinstance(artifact, GroupArtifact):
                pending.extend(reversed(graph.nodes[key].inputs))
            else:
                raise ValueError(f"{key}: render outputs must be groups or instances")
        if not self.instances:
            raise ValueError("render graph has no instances")
        # Pad outward at the coordinate scale to avoid culling a boundary hit
        # after several arithmetic operations. The narrow phase stays exact.
        def padded(b):
            if b is None:
                return None
            lo, hi = np.asarray(b[0], dtype=float), np.asarray(b[1], dtype=float)
            pad = 64 * np.finfo(float).eps * np.maximum(1., np.maximum(np.abs(lo), np.abs(hi)))
            return np.nextafter(lo - pad, -np.inf), np.nextafter(hi + pad, np.inf)
        self.bounds = [padded(b) for b in instance_bounds]
        material_ids = {}
        self.materials, indices = [], []
        for instance in self.instances:
            mid = instance.material_id
            if mid not in material_ids:
                material_ids[mid] = len(self.materials)
                self.materials.append(Material(instance.material.albedo))
            indices.append(material_ids[mid])
        self.object_material = np.asarray(indices, dtype=np.int64)

    @staticmethod
    def _rays(o, d):
        o, d = np.asarray(o, dtype=float), np.asarray(d, dtype=float)
        if (o.ndim != 2 or o.shape[1] != 3 or d.shape != o.shape or
                not np.isfinite(o).all() or not np.isfinite(d).all() or
                np.any(np.linalg.norm(d, axis=1) == 0)):
            raise ValueError("expected finite Nx3 ray origins and nonzero directions")
        return o, d

    def intersect_reference(self, o, d):
        """Brute-force oracle, used to test the broad phase."""
        o, d = self._rays(o, d)
        ts = np.full(len(o), np.inf)
        ids = np.full(len(o), -1, dtype=np.int64)
        for row, (origin, direction) in enumerate(zip(o.tolist(), d.tolist())):
            for i, instance in enumerate(self.instances):
                hit = instance.hit(origin, direction)
                if hit is not None and hit.t < ts[row]:
                    ts[row], ids[row] = hit.t, i
        return ts, ids

    def intersect(self, o, d):
        """Vectorized slab broad phase; exact analytic CSG remains the narrow phase."""
        o, d = self._rays(o, d)
        ts = np.full(len(o), np.inf)
        ids = np.full(len(o), -1, dtype=np.int64)
        parallel = d == 0
        for i, (instance, box) in enumerate(zip(self.instances, self.bounds)):
            if box is None:
                if isinstance(instance.solid, PlaneSurface):
                    plane = instance.solid
                    n = np.asarray(plane.normal, dtype=float)
                    n /= np.linalg.norm(n)
                    point = np.asarray(plane.point) + np.asarray(instance.translation)
                    denom = d @ n
                    # Match PlaneSurface.boundaries' scale-relative parallel test.
                    valid = np.abs(denom) > 1e-12 * np.linalg.norm(d, axis=1)
                    t = np.full(len(o), np.inf)
                    np.divide((point-o) @ n, denom, out=t, where=valid)
                    better = valid & (t > 1e-6) & (t < ts)
                    ts[better], ids[better] = t[better], i
                continue
            lo, hi = box
            outside = np.any(parallel & ((o < lo) | (o > hi)), axis=1)
            with np.errstate(divide="ignore", invalid="ignore", over="ignore"):
                a = np.divide(lo - o, d, out=np.full_like(o, -np.inf), where=~parallel)
                b = np.divide(hi - o, d, out=np.full_like(o, np.inf), where=~parallel)
            near = np.minimum(a, b).max(axis=1)
            far = np.maximum(a, b).min(axis=1)
            candidates = np.flatnonzero(~outside & (far >= 1e-6) & (near <= ts) & (far >= near))
            for row in candidates:
                hit = instance.hit(o[row].tolist(), d[row].tolist())
                # Equal-distance ties retain stable output traversal order.
                if hit is not None and hit.t < ts[row]:
                    ts[row], ids[row] = hit.t, i
        return ts, ids

    def normal(self, x, idx, d):
        x, d = self._rays(x, d)
        idx = np.asarray(idx)
        if (idx.shape != (len(x),) or not np.issubdtype(idx.dtype, np.integer)
                or np.any(idx < 0) or np.any(idx >= len(self.instances))):
            raise ValueError("normal requires valid hit indices")
        out = np.empty_like(x)
        for j, (point, direction, i) in enumerate(zip(x.tolist(), d.tolist(), idx)):
            inst = self.instances[int(i)]
            local = tuple(v - t for v, t in zip(point, inst.translation))
            bounds = inst.solid.boundaries(local, direction)
            if not bounds:
                raise ValueError("cannot recover normal at supplied hit")
            boundary = min(bounds, key=lambda b: abs(b.t))
            scale = max(1., *(abs(v) for v in point))
            if abs(boundary.t) > 1e-5 * scale:
                raise ValueError("normal point is not on the supplied instance")
            normal = np.asarray(boundary.normal)
            out[j] = -normal if normal @ np.asarray(direction) > 0 else normal
        return out


def to_engine_scene(graph, root=None, **options):
    """Lazy public lowering entry point; see forge.engine_scene for its modes."""
    from .engine_scene import to_engine_scene as lower
    return lower(graph, root, **options)


def preview(scene: GraphScene) -> np.ndarray:
    """Deterministic direct-light preview; intentionally not the path-traced look."""
    o, d = primary_rays(scene.camera)
    t, ids = scene.intersect(o, d)
    image = np.broadcast_to(np.asarray(scene.environment) * .08, (len(o), 3)).copy()
    mask = ids >= 0
    if np.any(mask):
        points = o[mask] + t[mask, None] * d[mask]
        normals = scene.normal(points, ids[mask], d[mask])
        key = np.asarray((-.45, .8, .4))
        key = key / np.linalg.norm(key)
        light = .2 + .8 * np.maximum(normals @ key, 0)
        albedo = np.asarray([m.albedo for m in scene.materials])
        image[mask] = albedo[scene.object_material[ids[mask]]] * light[:, None]
    return image.reshape(scene.camera.height, scene.camera.width, 3)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scene", type=Path)
    parser.add_argument("--renderer", choices=("preview", "path"), default="preview")
    parser.add_argument("--width", type=int, default=96)
    parser.add_argument("--height", type=int, default=72)
    parser.add_argument("--spp", type=int, default=8)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    if not 1 <= args.width <= 2048 or not 1 <= args.height <= 2048 or args.spp < 1:
        parser.error("invalid image dimensions or samples")
    try:
        graph = compile_graph(args.scene.read_text(encoding="utf-8"))
        camera = fit_camera(graph, width=args.width, height=args.height)
        scene = GraphScene(graph, camera=camera)
        img = preview(scene) if args.renderer == "preview" else render(scene, spp=args.spp, seed=args.seed)
        write_png(args.out, img)
    except (ValueError, OSError) as exc:
        parser.exit(2, f"graph-render: {exc}\n")


if __name__ == "__main__":
    main()
