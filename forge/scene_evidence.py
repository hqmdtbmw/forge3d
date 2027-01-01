"""Bind engine diagnostics and sphere repairs to stable semantic identities.

The engine owns detection/repair. This adapter does not infer IDs from human
messages or silently discard unsupported camera, lighting or ground changes.
"""
from __future__ import annotations
from dataclasses import dataclass
from numbers import Integral

from .engine_scene import to_engine_scene, UnsupportedScene
from .graph_actions import scene_delta
from .scenegraph_edits import apply_patches
from .scenegraph import compile_graph, digest

OBJECT_KINDS={"interpenetration","floating","unstable","camera_inside"}
MATERIAL_KINDS={"impossible_material"}
GLOBAL_KINDS={"no_ground","off_frame","too_small","too_tight","hidden_object",
              "exposure","clipping","noise","locked_choice_infeasible"}


@dataclass(frozen=True)
class SceneBinding:
    scene: object
    object_ids: tuple[str, ...]
    material_ids: tuple[str, ...]
    source_hash: str
    snapshot_hash: str


def _snapshot(scene):
    def vec(x):return [float(v) for v in x]
    if getattr(scene,"meshes",[]):
        raise UnsupportedScene("graph v1 cannot bind mesh faces")
    data={"mode":getattr(scene,"geometry_mode",None),
          "camera":{k:vec(v) if isinstance(v,(tuple,list)) else v
                    for k,v in vars(scene.camera).items()},
          "environment":vec(scene.environment),
          "materials":[vec(m.albedo) for m in scene.materials],
          "spheres":[[vec(s.center),float(s.radius),int(s.material)] for s in scene.spheres],
          "planes":[[vec(p.point),vec(p.normal),int(p.material)] for p in scene.planes],
          "boxes":[[vec(b.center),vec(b.half),int(b.material)] for b in getattr(scene,"boxes",[])],
          "instances":[[i.id,i.geometry_id,i.material_id,vec(i.translation)]
                       for i in getattr(scene,"instances",[])],
          "hit_materials":[int(i) for i in scene.object_material]}
    return digest(data)


def _check_binding(binding):
    if _snapshot(binding.scene)!=binding.snapshot_hash:
        raise ValueError("bound scene was mutated; recompile and rebind before mapping")


def bind_scene(graph, root=None, *, native_only=False):
    scene, ids=to_engine_scene(graph,root,native_only=native_only)
    if len(scene.object_material)!=len(ids):
        raise UnsupportedScene("scene hit indices do not match semantic instances")
    mats=[None]*len(scene.materials)
    for index,ident in enumerate(ids):
        material=graph.nodes[ident].artifact.material_id
        slot=int(scene.object_material[index])
        if not 0<=slot<len(mats) or mats[slot] not in (None,material):
            raise UnsupportedScene("inconsistent semantic material mapping")
        mats[slot]=material
    if any(x is None for x in mats):
        raise UnsupportedScene("unbound material slot")
    return SceneBinding(scene,tuple(ids),tuple(mats),graph.source_hash,_snapshot(scene))


def _index(value, ids, domain):
    if isinstance(value,bool) or not isinstance(value,Integral) or not 0<=value<len(ids):
        raise ValueError("invalid "+domain+" index")
    return {"domain":domain,"id":ids[int(value)]}


def map_defects(binding, defects, *, related_indices=None):
    """Map structured targets; never parse the engine's human-readable detail.

    Legacy interpenetration/hidden-object reports omit structured related IDs.
    The caller can supply those by defect ordinal; otherwise the relation is
    explicitly incomplete and cannot authorize an identity-specific repair.
    """
    _check_binding(binding)
    related_indices=related_indices or {}
    out=[]
    for ordinal,d in enumerate(defects):
        if d.kind in OBJECT_KINDS:
            subject=None if d.target is None else _index(d.target,binding.object_ids,"object")
        elif d.kind in MATERIAL_KINDS:
            if d.target is None:raise ValueError("material defect lacks target")
            subject=_index(d.target,binding.material_ids,"material")
        elif d.kind in GLOBAL_KINDS:
            if d.target is not None:raise ValueError("unexpected target for global defect")
            subject=None
        else:
            raise ValueError("unknown defect kind: "+str(d.kind))
        related=[_index(i,binding.object_ids,"object") for i in related_indices.get(ordinal,())]
        if len({x["id"] for x in related})!=len(related):
            raise ValueError("duplicate related object")
        if subject and subject["domain"]=="object" and subject in related:
            raise ValueError("defect cannot be related to itself")
        complete=d.kind not in ("interpenetration","hidden_object") or bool(related)
        out.append({"kind":d.kind,"detail":d.detail,"amount":d.amount,
                    "subject":subject,"related":related,"relations_complete":complete,
                    "source_hash":binding.source_hash})
    if any(type(k) is not int or not 0<=k<len(out) for k in related_indices):
        raise ValueError("unknown defect ordinal")
    return out


def reconcile_sphere_repair(graph, binding, repaired, *, expected_source_hash):
    """Convert a real engine repair to patches; reject unrepresentable changes.

    A repair can move multiple dependent spheres. The returned patch includes
    all observed changes, not just the initially edited node.
    """
    if expected_source_hash!=graph.source_hash or binding.source_hash!=graph.source_hash:
        raise ValueError("stale repair binding")
    _check_binding(binding)
    if getattr(binding.scene,"geometry_mode",None)!="native":
        raise UnsupportedScene("analytic repairs need an exact backend implementation")
    if binding.scene.camera!=repaired.camera:
        raise UnsupportedScene("camera repair is not representable in graph v1")
    used={int(s.material) for s in repaired.spheres}
    for i,m in enumerate(repaired.materials):
        if i not in used and (i>=len(binding.scene.materials)
                              or m.albedo!=binding.scene.materials[i].albedo):
            raise UnsupportedScene("unused material repair cannot be mapped to an instance")
    patches=scene_delta(graph,binding.scene,repaired,binding.object_ids)
    result=apply_patches(graph,patches,expected_source_hash=expected_source_hash)
    clean=compile_graph(result.document)
    if result.graph.source_hash!=clean.source_hash or any(
            result.graph.nodes[k].content_hash!=clean.nodes[k].content_hash for k in clean.nodes):
        raise ValueError("repair differs from clean reconstruction")
    return result
