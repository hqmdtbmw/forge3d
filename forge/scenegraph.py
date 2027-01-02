"""Typed semantic scene DAG with deterministic, incremental compilation.

IDs are author-assigned and survive edits. Digests identify *versions* of a
node, including its transitive inputs. This module is independent of render
backends; geometry can be lowered into the existing CRR v1 solid compiler.
"""
from __future__ import annotations

import argparse
import hashlib
import heapq
import json
import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from types import MappingProxyType
from typing import Mapping

from .crr import Boundary, Solid, combine_solids, compile_recipe
from . import semantic_domains as domains

_ID = re.compile(r"[A-Za-z][A-Za-z0-9_.:/-]{0,127}\Z")
_PRIMITIVES = {"sphere", "box", "cylinder"}
_CSG = {"union", "intersection", "difference"}
_PBR = {"texture","pbr_material"}
_GEOMETRY = _PRIMITIVES | _CSG | {"plane","mesh","surface","paged_mesh"}
_MAX_NODES = 20_000
_MAX_EDGES = 100_000
_MAX_CRR_NODES = 4096
_MAX_DEPTH = 64


def canonical(value) -> bytes:
    """Stable UTF-8 JSON for this protocol (not a general JCS implementation)."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False).encode("utf-8")


def digest(value) -> str:
    return hashlib.sha256(canonical(value)).hexdigest()


def _pairs(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate JSON field")
    return obj


def _fields(obj, fields, where):
    if not isinstance(obj, dict) or set(obj) != set(fields):
        raise ValueError(f"{where}: expected fields {sorted(fields)}")


def _id(value):
    if not isinstance(value, str) or not _ID.fullmatch(value):
        raise ValueError(f"invalid semantic id: {value!r}")
    return value


def _vec(value, where, unit_interval=False):
    if not isinstance(value, list) or len(value) != 3:
        raise ValueError(f"{where}: expected three numbers")
    for x in value:
        try:
            good = type(x) in (int, float) and math.isfinite(x)
        except OverflowError:
            good = False
        if not good or (unit_interval and not 0 <= x <= 1):
            raise ValueError(f"{where}: invalid component {x!r}")


def _settings(value):
    """Validate optional scene-level camera and linear environment settings."""
    if not isinstance(value, dict) or set(value) - {"camera", "environment"}:
        raise ValueError("unknown scene settings")
    if "environment" in value:
        _vec(value["environment"], "environment")
        if any(v < 0 for v in value["environment"]):
            raise ValueError("environment radiance must be nonnegative")
    if "camera" in value:
        c = value["camera"]
        _fields(c, ("position", "look_at", "up", "fov_deg", "width", "height"), "camera")
        for k in ("position", "look_at", "up"):
            _vec(c[k], "camera." + k)
        if (type(c["fov_deg"]) not in (int, float) or not 0 < c["fov_deg"] < 179
                or any(type(c[k]) is not int or c[k] < 1 for k in ("width", "height"))):
            raise ValueError("invalid camera field of view or dimensions")
        f = [a-b for a,b in zip(c["look_at"],c["position"])]
        u = c["up"]
        cross = [f[1]*u[2]-f[2]*u[1], f[2]*u[0]-f[0]*u[2], f[0]*u[1]-f[1]*u[0]]
        norm = math.hypot(*cross)
        if not all(math.isfinite(x) for x in cross) or not math.isfinite(norm) or norm == 0:
            raise ValueError("camera direction and up must be independent")


def _validate_spec(node):
    _fields(node, ("id", "kind", "params", "inputs"), "node")
    name, kind, p, inputs = node["id"], node["kind"], node["params"], node["inputs"]
    _id(name)
    if not isinstance(kind, str) or kind not in _GEOMETRY | {"material", "instance", "group"} | domains.KINDS | _PBR:
        raise ValueError(f"{name}: unknown kind {kind!r}")
    if not isinstance(inputs, list):
        raise ValueError(f"{name}: inputs must be a list")
    for child in inputs:
        _id(child)
    if not isinstance(p, dict):
        raise ValueError(f"{name}: params must be an object")
    if kind in domains.KINDS:
        domains.validate_spec(node, _settings)
    elif kind in _PRIMITIVES:
        if inputs:
            raise ValueError(f"{name}: primitive cannot have inputs")
        # Reuse CRR's strict numeric and field validation; no separate geometry semantics.
        compile_recipe(json.dumps({"version": 1, "solid": {"op": kind, **p}},
                                  allow_nan=False))
        if "op" in p:
            raise ValueError(f"{name}: op is not a parameter")
    elif kind == "paged_mesh":
        if inputs or set(p)!={"descriptor"}:raise ValueError(f"{name}: invalid paged mesh")
        from .mesh_pages import descriptor
        descriptor(p["descriptor"])
    elif kind in ("mesh","surface"):
        if inputs:raise ValueError(f"{name}: mesh cannot have inputs")
        from .mesh_solid import validate
        validate(p,closed=kind=="mesh")
    elif kind == "plane":
        _fields(p, ("point", "normal"), name)
        if inputs:
            raise ValueError(f"{name}: plane cannot have inputs")
        _vec(p["point"], f"{name}.point")
        _vec(p["normal"], f"{name}.normal")
        norm = math.hypot(*p["normal"])
        if not math.isfinite(norm) or norm == 0:
            raise ValueError(f"{name}: plane normal must have finite nonzero magnitude")
    elif kind in _CSG:
        _fields(p, (), name)
        if len(inputs) != 2:
            raise ValueError(f"{name}: CSG requires two ordered inputs")
    elif kind in _PBR:
        from . import pbr_kernel
        if kind=="texture":
            pbr_kernel.texture(p)
            if inputs:raise ValueError("texture cannot have inputs")
        else:pbr_kernel.material(p)
    elif kind == "material":
        _fields(p, ("albedo",), name)
        if inputs:
            raise ValueError(f"{name}: material cannot have inputs")
        _vec(p["albedo"], f"{name}.albedo", True)
    elif kind == "instance":
        _fields(p, ("translation",), name)
        if len(inputs) != 2:
            raise ValueError(f"{name}: instance requires geometry then material")
        _vec(p["translation"], f"{name}.translation")
    else:
        _fields(p, (), name)
        if not inputs or len(set(inputs)) != len(inputs):
            raise ValueError(f"{name}: group requires distinct, nonempty children")


def _validate_edges(node, specs):
    kind, refs = node["kind"], node["inputs"]
    for ref in refs:
        if ref not in specs:
            raise ValueError(f"{node['id']}: missing input {ref}")
    kinds = [specs[ref]["kind"] for ref in refs]
    if kind in domains.KINDS:
        domains.validate_edges(node, specs)
    if kind=="pbr_material":
        from .pbr_kernel import check_edges
        check_edges(node,specs)
    if kind in _CSG and any(k not in _GEOMETRY or k in ("plane","surface","paged_mesh") for k in kinds):
        raise ValueError(f"{node['id']}: CSG inputs must be finite solid geometry")
    if kind == "instance" and (kinds[0] not in _GEOMETRY or kinds[1] not in ("material","pbr_material")):
        raise ValueError(f"{node['id']}: expected geometry, material")
    if kind=="instance" and kinds[1]=="pbr_material" and "streams" in specs[refs[0]]["params"]:
        streams=specs[refs[0]]["params"]["streams"]
        for slot in specs[refs[1]]["params"]["slots"]:
            if "TEXCOORD_"+str(slot["texcoord"]) not in streams:
                raise ValueError(f"{node['id']}: PBR slot requires missing UV stream")
    if kind == "group" and any(k not in ("instance", "group") for k in kinds):
        raise ValueError(f"{node['id']}: group inputs must be instances or groups")


@dataclass(frozen=True)
class MaterialArtifact:
    id: str
    albedo: tuple[float, float, float]


@dataclass(frozen=True)
class PBRMaterialArtifact:
    id: str
    texture_ids: tuple[str,...]

    @property
    def albedo(self):
        raise ValueError("PBR material requires a compatible texture-aware renderer")


@dataclass(frozen=True)
class TextureArtifact:
    object: str
    bytes: int
    mime: str


@dataclass(frozen=True)
class PlaneSurface:
    """An unbounded, two-sided surface, not a CSG volume."""
    point: tuple
    normal: tuple
    unbounded: bool = True

    def boundaries(self, origin, direction):
        _vec(list(origin), "origin")
        _vec(list(direction), "direction")
        norm = math.hypot(*self.normal)
        n = tuple(v / norm for v in self.normal)
        denom = sum(a*b for a,b in zip(direction,n))
        if abs(denom) <= 1e-12 * math.hypot(*direction):
            return ()
        t = sum((p-o)*v for p,o,v in zip(self.point,origin,n)) / denom
        return (Boundary(t,n),) if math.isfinite(t) else ()

    def hit(self, origin, direction, minimum=1e-6):
        return next((b for b in self.boundaries(origin,direction) if b.t > minimum), None)


@dataclass(frozen=True)
class InstanceArtifact:
    id: str
    geometry_id: str
    material_id: str
    solid: Solid
    material: MaterialArtifact
    translation: tuple[float, float, float]

    def hit(self, origin, direction, minimum=1e-6) -> Boundary | None:
        """Query in world coordinates; translation preserves ray t and normals."""
        origin = list(origin)
        _vec(origin, "origin")
        local = tuple(x - t for x, t in zip(origin, self.translation))
        return self.solid.hit(local, direction, minimum)


@dataclass(frozen=True)
class GroupArtifact:
    id: str
    children: tuple


def _build_artifact(spec, nodes):
    kind, p, refs = spec["kind"], spec["params"], spec["inputs"]
    if kind in domains.KINDS:
        return domains.DomainArtifact(spec["id"], kind, tuple(refs))
    if kind in _PRIMITIVES:
        return compile_recipe(json.dumps({"version": 1, "solid": {"op": kind, **p}},
                                         allow_nan=False))
    if kind in ("mesh","surface"):
        from .mesh_solid import compile_mesh
        return compile_mesh(p,closed=kind=="mesh")
    if kind == "paged_mesh":
        from .mesh_pages import PagedGeometry
        return PagedGeometry()
    if kind == "plane":
        norm = math.hypot(*p["normal"])
        return PlaneSurface(tuple(p["point"]), tuple(v / norm for v in p["normal"]))
    if kind in _CSG:
        return combine_solids(kind, nodes[refs[0]].artifact, nodes[refs[1]].artifact)
    if kind == "material":
        return MaterialArtifact(spec["id"], tuple(p["albedo"]))
    if kind == "pbr_material":
        return PBRMaterialArtifact(spec["id"],tuple(refs))
    if kind == "texture":
        return TextureArtifact(p["object"],p["bytes"],p["mime"])
    if kind == "instance":
        return InstanceArtifact(spec["id"], refs[0], refs[1], nodes[refs[0]].artifact,
                                nodes[refs[1]].artifact, tuple(p["translation"]))
    return GroupArtifact(spec["id"], tuple(nodes[i].artifact for i in refs))


@dataclass(frozen=True)
class CompiledNode:
    id: str
    kind: str
    inputs: tuple[str, ...]
    content_hash: str
    _spec: bytes
    artifact: object = field(repr=False, compare=False)

    def spec(self) -> dict:
        # Return a copy so callers cannot mutate a cached node behind its digest.
        return json.loads(self._spec)


@dataclass(frozen=True)
class CompiledGraph:
    nodes: Mapping[str, CompiledNode]
    order: tuple[str, ...]
    outputs: tuple[str, ...]
    source_hash: str
    rebuilt: tuple[str, ...]
    reused: tuple[str, ...]
    removed: tuple[str, ...]
    _settings: bytes = field(default=b"{}", repr=False)

    def settings(self):
        return json.loads(self._settings)

    def world_ids(self):
        if len(self.outputs) == 1 and self.nodes[self.outputs[0]].kind == "world":
            refs = self.nodes[self.outputs[0]].inputs
            return {"stage": refs[0], "camera": refs[1], "environment": refs[2],
                    "bindings": refs[3:]}
        return None

    def scene_settings(self):
        """Effective settings: world nodes are authoritative, legacy v1 otherwise."""
        world = self.world_ids()
        if world:
            env=self.nodes[world["environment"]].spec()["params"]
            return {"camera": self.nodes[world["camera"]].spec()["params"],
                    "environment": env["radiance"] if "radiance" in env else env}
        return self.settings()

    def reachable(self) -> frozenset[str]:
        seen = set()
        pending = list(self.outputs)
        while pending:
            key = pending.pop()
            if key not in seen:
                seen.add(key)
                pending.extend(self.nodes[key].inputs)
        return frozenset(seen)

    def all_bounds(self) -> Mapping[str, tuple[tuple, tuple] | None]:
        """Conservative world-space AABBs for all nodes in one topological pass.

        Difference keeps the left bound. Bounds are not proof that a CSG
        solid is nonempty or that two solids collide.
        """
        boxes = {}

        def union(values):
            values = [v for v in values if v is not None]
            if not values:
                return None
            return (tuple(min(v[0][i] for v in values) for i in range(3)),
                    tuple(max(v[1][i] for v in values) for i in range(3)))

        for key in self.order:
            n = self.nodes[key]
            p = n.spec()["params"]
            if n.kind in _PRIMITIVES:
                c = p["center"]
                if n.kind == "box":
                    half = [v / 2 for v in p["size"]]
                elif n.kind == "sphere":
                    half = [p["radius"]] * 3
                else:
                    half = [p["radius"], p["height"] / 2, p["radius"]]
                b = (tuple(c[i] - half[i] for i in range(3)),
                     tuple(c[i] + half[i] for i in range(3)))
            elif n.kind == "paged_mesh":
                raise ValueError("paged mesh bounds require explicit materialization")
            elif n.kind in ("mesh","surface"):
                vertices=p["vertices"]
                b=(tuple(min(v[i] for v in vertices) for i in range(3)),
                   tuple(max(v[i] for v in vertices) for i in range(3)))
            elif n.kind == "plane":
                # None means no finite bound; the renderer handles plane
                # instances separately from empty finite CSG.
                b = None
            elif n.kind == "world":
                b = boxes[n.inputs[0]]
            elif n.kind == "union" or n.kind == "group":
                b = union(boxes[i] for i in n.inputs)
            elif n.kind == "difference":
                b = boxes[n.inputs[0]]
            elif n.kind == "intersection":
                a, c = (boxes[i] for i in n.inputs)
                if a is None or c is None:
                    b = None
                else:
                    lo = tuple(max(a[0][i], c[0][i]) for i in range(3))
                    hi = tuple(min(a[1][i], c[1][i]) for i in range(3))
                    b = (lo, hi) if all(lo[i] < hi[i] for i in range(3)) else None
            elif n.kind == "instance":
                a = boxes[n.inputs[0]]
                b = (tuple(a[0][i] + p["translation"][i] for i in range(3)),
                     tuple(a[1][i] + p["translation"][i] for i in range(3))) if a else None
            else:
                b = None
            if b and not all(math.isfinite(v) for corner in b for v in corner):
                raise ValueError(f"{key}: bounds overflow")
            boxes[key] = b
        return MappingProxyType(boxes)

    def bounds(self, node_id: str) -> tuple[tuple, tuple] | None:
        if node_id not in self.nodes:
            raise ValueError("unknown bounds id")
        return self.all_bounds()[node_id]

    def as_crr(self, node_id: str, max_expanded_nodes: int = 4096) -> dict:
        """Lower a geometry subgraph to CRR v1, bounding DAG expansion first."""
        if node_id not in self.nodes or self.nodes[node_id].kind not in _GEOMETRY:
            raise ValueError("expected geometry node id")
        if any(n.kind=="paged_mesh" for n in self.nodes.values()):
            raise ValueError("paged meshes require explicit materialization before CRR lowering")
        if type(max_expanded_nodes) is not int or max_expanded_nodes < 1:
            raise ValueError("max_expanded_nodes must be positive")
        sizes, depths = {}, {}
        for key in self.order:
            node = self.nodes[key]
            if node.kind not in _GEOMETRY:
                continue
            sizes[key] = min(max_expanded_nodes + 1,
                             1 + sum(sizes[i] for i in node.inputs))
            depths[key] = 1 + max((depths[i] for i in node.inputs), default=-1)
        if sizes[node_id] > max_expanded_nodes or depths[node_id] > 64:
            raise ValueError("CRR expansion exceeds size or depth limit")

        uses_mesh=False
        def lower(key):
            nonlocal uses_mesh
            n = self.nodes[key]
            s = n.spec()
            if n.kind in _PRIMITIVES:
                return {"op": n.kind, **s["params"]}
            if n.kind == "surface":
                raise ValueError("open surfaces cannot be encoded as CRR solids")
            if n.kind == "mesh":
                if "streams" in s["params"]:
                    raise ValueError("CRR lowering cannot discard vertex streams")
                uses_mesh=True
                return {"op":"mesh",**s["params"]}
            if n.kind == "plane":
                raise ValueError("unbounded planes cannot be encoded as CRR solids")
            a, b = n.inputs
            return {"op": n.kind, "left": lower(a), "right": lower(b)}

        solid=lower(node_id)
        result = {"version": 2 if uses_mesh else 1, "solid": solid}
        # The backend remains the authority on the CRR grammar.
        compile_recipe(json.dumps(result, allow_nan=False))
        return result


def compile_graph(source: str | dict, previous: CompiledGraph | None = None) -> CompiledGraph:
    """Validate and compile atomically; reuse unchanged transitive node versions.

    A failed compile never mutates the previous graph. Reordering the node
    declarations does not change identity; ordered inputs and outputs do.
    """
    if isinstance(source, str):
        doc = json.loads(source, object_pairs_hook=_pairs)
    elif isinstance(source, dict):
        doc = json.loads(canonical(source), object_pairs_hook=_pairs)
    else:
        raise ValueError("expected JSON text or scene graph object")
    if not isinstance(doc, dict) or set(doc) - {"version", "nodes", "outputs", "settings"}:
        raise ValueError("unknown graph fields")
    if not {"version", "nodes", "outputs"} <= doc.keys():
        raise ValueError("missing graph fields")
    settings = doc.get("settings", {})
    _settings(settings)
    if type(doc["version"]) is not int or doc["version"] != 1:
        raise ValueError("expected semantic graph version 1")
    raw = doc["nodes"]
    if not isinstance(raw, list) or not 1 <= len(raw) <= _MAX_NODES:
        raise ValueError("invalid node count")
    specs = {}
    edge_count = 0
    for n in raw:
        _validate_spec(n)
        key = n["id"]
        if key in specs:
            raise ValueError(f"duplicate semantic id {key}")
        specs[key] = n
        edge_count += len(n["inputs"])
    if edge_count > _MAX_EDGES:
        raise ValueError("too many edges")
    outputs = doc["outputs"]
    if (not isinstance(outputs, list) or not outputs or
            any(not isinstance(o, str) or o not in specs for o in outputs) or
            len(set(outputs)) != len(outputs)):
        raise ValueError("outputs must be distinct existing ids")
    indegree = {}
    dependents = {key: [] for key in specs}
    for key, n in specs.items():
        _validate_edges(n, specs)
        indegree[key] = len(n["inputs"])
        for ref in n["inputs"]:
            dependents[ref].append(key)
    ready = [key for key, count in indegree.items() if count == 0]
    heapq.heapify(ready)
    order = []
    while ready:
        key = heapq.heappop(ready)
        order.append(key)
        for child in dependents[key]:
            indegree[child] -= 1
            if indegree[child] == 0:
                heapq.heappush(ready, child)
    if len(order) != len(specs):
        cyclic = sorted(k for k, degree in indegree.items() if degree)
        raise ValueError(f"dependency cycle: {cyclic[:8]}")

    domains.validate_worlds(specs, outputs, settings)

    # Bound expanded CSG cost before creating executable closures. A tiny DAG
    # can otherwise expand exponentially when an operand is referenced twice.
    sizes, depths = {}, {}
    for key in order:
        s = specs[key]
        if s["kind"] in _GEOMETRY:
            sizes[key] = min(_MAX_CRR_NODES + 1, 1 + sum(sizes[i] for i in s["inputs"]))
            depths[key] = 1 + max((depths[i] for i in s["inputs"]), default=-1)
            if sizes[key] > _MAX_CRR_NODES or depths[key] > _MAX_DEPTH:
                raise ValueError(f"{key}: expanded CSG exceeds {_MAX_CRR_NODES} nodes or depth {_MAX_DEPTH}")

    nodes, rebuilt, reused = {}, [], []
    for key in order:
        s = specs[key]
        h = digest({"spec": s, "dependencies": [nodes[i].content_hash for i in s["inputs"]]})
        old = previous.nodes.get(key) if previous else None
        if old is not None and old.content_hash == h:
            nodes[key] = old
            reused.append(key)
        else:
            nodes[key] = CompiledNode(key, s["kind"], tuple(s["inputs"]), h, canonical(s),
                                      _build_artifact(s, nodes))
            rebuilt.append(key)
    identity = {"version": 1, "nodes": [specs[k] for k in sorted(specs)], "outputs": outputs}
    if settings:
        identity["settings"] = settings
    source_hash = digest(identity)
    removed = sorted(set(previous.nodes) - set(nodes)) if previous else []
    return CompiledGraph(MappingProxyType(nodes), tuple(order), tuple(outputs), source_hash,
                         tuple(rebuilt), tuple(reused), tuple(removed), canonical(settings))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scene", type=Path)
    parser.add_argument("--previous", type=Path, help="previous source for incremental compilation")
    parser.add_argument("--solid", help="emit a CRR v1 recipe for this geometry id")
    args = parser.parse_args(argv)
    try:
        previous = compile_graph(args.previous.read_text()) if args.previous else None
        result = compile_graph(args.scene.read_text(), previous)
        if args.solid:
            out = result.as_crr(args.solid)
        else:
            out = {"source_hash": result.source_hash, "outputs": result.outputs,
                   "rebuilt": result.rebuilt, "reused": result.reused, "removed": result.removed,
                   "nodes": {k: result.nodes[k].content_hash for k in result.order}}
        print(json.dumps(out, indent=2))
    except (ValueError, OSError) as exc:
        parser.exit(2, f"scenegraph: {exc}\n")


if __name__ == "__main__":
    main()
