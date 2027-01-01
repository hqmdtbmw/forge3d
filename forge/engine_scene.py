"""Lower semantic instances into the engine's Scene contract without losing CSG.

Native spheres/axis-aligned boxes use the engine's primitive arrays. If any
instance cannot be represented there, use the exact analytic intersection
adapter instead. Consumers that require editable native primitive arrays must
request native_only=True and will get an explicit error rather than an
approximation or an empty scene.
"""
from __future__ import annotations

from dataclasses import replace
import numpy as np

from .graph_render import GraphScene
from .render import scene as engine


class UnsupportedScene(ValueError):
    pass


class NativeEngineScene(engine.Scene):
    """Native primitives with the graph's arbitrary nonzero ray contract."""
    geometry_mode = "native"

    def __init__(self, **kwargs):
        super().__init__(**kwargs)

    def intersect(self, o, d):
        o, d = GraphScene._rays(o, d)
        # Scene's sphere kernel assumes unit directions and a fixed t epsilon.
        # Shift the origin so its epsilon corresponds to the graph's epsilon
        # in the caller's *original* ray parameter, including near-surface
        # rays whose first boundary would otherwise be incorrectly skipped.
        length = np.linalg.norm(d, axis=1)
        if not np.isfinite(length).all():
            raise ValueError("ray direction magnitude overflow")
        unit = d / length[:, None]
        offset = engine.EPS * (length - 1.)
        shifted = o + unit * offset[:, None]
        if not np.isfinite(shifted).all():
            raise ValueError("shifted ray origin overflow")
        t, ids = super().intersect(shifted, unit)
        return (t + offset) / length, ids


class AnalyticEngineScene(GraphScene, engine.Scene):
    """Renderer-compatible Scene; analytic instances are NOT native primitives.

    The graph adapter owns intersection, normals and the hit-material table.
    Physics/export/rebuild code that reads primitive lists must reject this mode.
    """
    geometry_mode = "analytic"

    def __init__(self, graph, camera=None, environment=None):
        GraphScene.__init__(self, graph, camera, environment)
        self.spheres, self.planes, self.boxes, self.meshes = [], [], [], []
        self.mesh_offsets = []
        self.plane_range = (0, 0)

    def is_furnace_exact(self):
        # Never let an empty primitive inventory imply an analytic shortcut.
        return False


def to_engine_scene(graph, root=None, *, camera=None, environment=None,
                    native_only=False, authoring=False):
    """Return (Scene, hit-index -> stable instance ID).

    Root selects one output subtree. Native Scene order is spheres, planes,
    boxes, then mesh faces. Semantic v1 has no mesh faces. CSG and
    cylinders retain exact analytic intersections through the adapter, unless
    native_only requires a hard rejection.
    """
    if root is not None:
        if graph.world_ids() and root != graph.outputs[0]:
            raise UnsupportedScene("select the canonical world root, not an unevaluated subtree")
        if root not in graph.nodes:
            raise ValueError(f"unknown scene root {root!r}")
        graph = replace(graph, outputs=(root,))
    view = GraphScene(graph, camera, environment, evaluate=not authoring)
    spheres, planes, boxes, unsupported = [], [], [], []
    for i, inst in enumerate(view.instances):
        spec = graph.nodes[inst.geometry_id].spec()
        kind = spec["kind"]
        if kind == "sphere":
            spheres.append((i, spec, inst))
        elif kind == "plane":
            planes.append((i, spec, inst))
        elif kind == "box" and hasattr(engine, "Box"):
            boxes.append((i, spec, inst))
        else:
            unsupported.append((inst.id, kind))
    # Native Scene visits spheres before boxes. A coincident boundary could
    # otherwise change the winning semantic ID when traversal order differs.
    # Conservative AABB overlap is sufficient to reject this ambiguous case.
    if boxes and spheres:
        indices = np.asarray([i for i, _, _ in spheres])
        lo = np.asarray([view.bounds[i][0] for i in indices])
        hi = np.asarray([view.bounds[i][1] for i in indices])
        by_x = np.argsort(lo[:, 0], kind="stable")
        for bi, _, b in boxes:
            blo, bhi = view.bounds[bi]
            candidates = by_x[:np.searchsorted(lo[by_x, 0], bhi[0], side="right")]
            if len(candidates) and np.any(
                    (indices[candidates] > bi) &
                    np.all(lo[candidates] <= bhi, axis=1) &
                    np.all(hi[candidates] >= blo, axis=1)):
                unsupported.append((b.id, "overlapping native-order tie"))
    # A plane is unbounded, but can only tie a finite object if its surface
    # intersects that object's conservative AABB. Check only reordered pairs.
    sphere_indices = {i for i, _, _ in spheres}
    for pi, pspec, pinst in planes:
        p = pspec["params"]
        point = np.asarray(p["point"]) + np.asarray(pinst.translation)
        normal = np.asarray(pinst.solid.normal)
        for fi, _, finst in spheres + boxes:
            reordered = (fi > pi) if fi in sphere_indices else (fi < pi)
            if not reordered:
                continue
            lo, hi = map(np.asarray, view.bounds[fi])
            center = (lo + hi) / 2
            half = (hi - lo) / 2
            if abs((center-point) @ normal) <= np.abs(normal) @ half + 1e-12:
                unsupported.append((pinst.id, "overlapping native-order tie"))
                break
    if unsupported:
        if native_only:
            raise UnsupportedScene("native primitive lowering cannot represent " +
                                   ", ".join(f"{i}:{k}" for i, k in unsupported))
        result = AnalyticEngineScene(graph, camera, environment)
        return result, tuple(i.id for i in result.instances)
    native_spheres = []
    native_planes = []
    native_boxes = []
    order = []
    for i, spec, inst in spheres:
        p = spec["params"]
        center = tuple(np.asarray(p["center"]) + np.asarray(inst.translation))
        native_spheres.append(engine.Sphere(center, p["radius"], int(view.object_material[i])))
        order.append(i)
    for i, spec, inst in planes:
        p = spec["params"]
        point = tuple(np.asarray(p["point"]) + np.asarray(inst.translation))
        native_planes.append(engine.Plane(point, inst.solid.normal, int(view.object_material[i])))
        order.append(i)
    for i, spec, inst in boxes:
        p = spec["params"]
        center = tuple(np.asarray(p["center"]) + np.asarray(inst.translation))
        native_boxes.append(engine.Box(center, tuple(np.asarray(p["size"]) / 2),
                                       int(view.object_material[i])))
        order.append(i)
    kwargs = dict(camera=view.camera, materials=view.materials, spheres=native_spheres,
                  planes=native_planes, environment=view.environment)
    if hasattr(engine, "Box"):
        kwargs["boxes"] = native_boxes
    result = NativeEngineScene(**kwargs)
    return result, tuple(view.instances[i].id for i in order)
