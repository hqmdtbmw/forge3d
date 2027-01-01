"""Bind engine diagnostics and primitive repairs to stable semantic identities.

The engine owns detection/repair. This adapter does not infer IDs from human
messages or silently discard unsupported camera, lighting or ground changes.
"""
from __future__ import annotations
from dataclasses import dataclass, asdict
from numbers import Integral
import copy

from .engine_scene import to_engine_scene, UnsupportedScene
from .graph_actions import scene_delta, settings_patches, _add_content_node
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
    root: str | None = None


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
    scene, ids=to_engine_scene(graph,root,native_only=native_only,authoring=True)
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
    return SceneBinding(scene,tuple(ids),tuple(mats),graph.source_hash,_snapshot(scene),root)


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


def _verify_native_result(expected, actual):
    """Verify ordered primitive geometry, effective materials and settings.

    Native repair APIs must retain order within each primitive type. Structural
    identity changes require explicit graph patches, not positional inference.
    """
    import math
    def equal(a,b):
        if isinstance(a,dict) and isinstance(b,dict):
            return a.keys()==b.keys() and all(equal(a[k],b[k]) for k in a)
        if isinstance(a,(tuple,list)) and isinstance(b,(tuple,list)):
            return len(a)==len(b) and all(equal(x,y) for x,y in zip(a,b))
        if isinstance(a,(int,float)) and isinstance(b,(int,float)):
            return math.isclose(a,b,rel_tol=1e-12,abs_tol=1e-12)
        return a==b
    if not equal(asdict(expected.camera),asdict(actual.camera)) or not equal(
            list(expected.environment),list(actual.environment)):
        raise ValueError("reconciled scene settings differ from engine result")
    for kind,fields in (("spheres",("center","radius")),
                        ("planes",("point","normal")),
                        ("boxes",("center","half"))):
        left,right=getattr(expected,kind,[]),getattr(actual,kind,[])
        if len(left)!=len(right):
            raise ValueError("reconciled "+kind+" count differs")
        for i,(a,b) in enumerate(zip(left,right)):
            for field in fields:
                x,y=getattr(a,field),getattr(b,field)
                if not equal(list(x) if hasattr(x,"__iter__") else x,
                             list(y) if hasattr(y,"__iter__") else y):
                    raise ValueError(f"reconciled {kind}[{i}].{field} differs")
            if not (0<=int(a.material)<len(expected.materials) and
                    0<=int(b.material)<len(actual.materials)):
                raise ValueError("invalid material index")
            if not equal(list(expected.materials[a.material].albedo),
                         list(actual.materials[b.material].albedo)):
                raise ValueError(f"reconciled {kind}[{i}] material differs")


def reconcile_engine_repair(graph, binding, repaired, *, expected_source_hash):
    """Convert a real sphere/plane/box repair to patches; reject unrepresentable changes.

    A repair can move multiple dependent spheres. The returned patch includes
    all observed changes, not just the initially edited node.
    """
    if expected_source_hash!=graph.source_hash or binding.source_hash!=graph.source_hash:
        raise ValueError("stale repair binding")
    _check_binding(binding)
    if getattr(binding.scene,"geometry_mode",None)!="native":
        raise UnsupportedScene("analytic repairs need an exact backend implementation")
    before=binding.scene
    if getattr(before,"meshes",[]) or getattr(repaired,"meshes",[]):
        raise UnsupportedScene("mesh repairs require a mesh-specific semantic contract")
    old_boxes,new_boxes=getattr(before,"boxes",[]),getattr(repaired,"boxes",[])
    if len(old_boxes)!=len(new_boxes):
        raise UnsupportedScene("box insertion/removal requires explicit structural patches")
    if len(repaired.planes)<len(before.planes):
        raise UnsupportedScene("plane removal requires an explicit structural patch")
    used={int(s.material) for s in repaired.spheres+repaired.planes+new_boxes}
    for i,m in enumerate(repaired.materials):
        if i not in used and (i>=len(before.materials)
                              or tuple(m.albedo)!=tuple(before.materials[i].albedo)):
            raise UnsupportedScene("unused material repair cannot be mapped to an instance")
    # The sphere delta is evaluated with the original plane list; plane edits
    # are handled separately below, with their own stable identities.
    sphere_before=copy.copy(before)
    sphere_before.boxes=[]
    sphere_result=copy.copy(repaired)
    sphere_result.boxes=[]
    sphere_result.planes=list(before.planes)
    sphere_result.camera,sphere_result.environment=before.camera,before.environment
    patches=settings_patches(before,repaired,graph)
    patches+=scene_delta(graph,sphere_before,sphere_result,binding.object_ids[:len(before.spheres)])
    reserved={k:n.spec() for k,n in graph.nodes.items()}
    reserved.update({p["node"]:p["value"] for p in patches if p["op"]=="add" and not p["path"]})
    def material_id(slot):
        rgb=tuple(repaired.materials[slot].albedo)
        for i,mid in enumerate(binding.material_ids):
            if tuple(before.materials[i].albedo)==rgb:
                return mid
        return _add_content_node(graph,patches,reserved,"material",{"albedo":list(rgb)})
    def plane_geometry(p):
        return _add_content_node(graph,patches,reserved,"plane",{
            "point":[float(x) for x in p.point],"normal":[float(x) for x in p.normal]})
    for i,old in enumerate(before.planes):
        new=repaired.planes[i]
        ident=binding.object_ids[len(before.spheres)+i]
        inst=graph.nodes[ident].spec()
        geom,mat=inst["inputs"]
        if tuple(old.point)!=tuple(new.point) or tuple(old.normal)!=tuple(new.normal):
            geom=plane_geometry(new)
            patches.append({"op":"set","node":ident,"path":["params","translation"],"value":[0.,0.,0.]})
        if tuple(before.materials[old.material].albedo)!=tuple(repaired.materials[new.material].albedo):
            mat=material_id(new.material)
        if [geom,mat]!=inst["inputs"]:
            patches.append({"op":"set","node":ident,"path":["inputs"],"value":[geom,mat]})
    for i,(old,new) in enumerate(zip(old_boxes,new_boxes)):
        ident=binding.object_ids[len(before.spheres)+len(before.planes)+i]
        inst=graph.nodes[ident].spec()
        geom,mat=inst["inputs"]
        spec=graph.nodes[geom].spec()
        if spec["kind"]!="box":
            raise UnsupportedScene("native box has no box geometry node")
        if tuple(old.half)!=tuple(new.half):
            geom=_add_content_node(graph,patches,reserved,"box",{
                "center":spec["params"]["center"],"size":[float(2*x) for x in new.half]})
        if tuple(old.center)!=tuple(new.center):
            center=spec["params"]["center"]
            patches.append({"op":"set","node":ident,"path":["params","translation"],
                            "value":[float(new.center[k]-center[k]) for k in range(3)]})
        if tuple(before.materials[old.material].albedo)!=tuple(repaired.materials[new.material].albedo):
            mat=material_id(new.material)
        if [geom,mat]!=inst["inputs"]:
            patches.append({"op":"set","node":ident,"path":["inputs"],"value":[geom,mat]})
    if len(repaired.planes)>len(before.planes):
        if len(graph.outputs)!=1 or graph.nodes[graph.outputs[0]].kind!="group":
            raise UnsupportedScene("adding a plane requires a single output group")
        root=graph.outputs[0]
        # A subtree binding must not add ground to a different graph root.
        _,full_ids=to_engine_scene(graph,native_only=True,authoring=True)
        if tuple(full_ids)!=binding.object_ids:
            raise UnsupportedScene("cannot add ground through a subtree binding")
        inputs=graph.nodes[root].spec()["inputs"]
        for i in range(len(before.planes),len(repaired.planes)):
            plane=repaired.planes[i]
            geom,mat=plane_geometry(plane),material_id(plane.material)
            ident="surface."+digest({"root":root,"ordinal":i,"geometry":geom,"material":mat})[:24]
            spec={"id":ident,"kind":"instance","params":{"translation":[0.,0.,0.]},"inputs":[geom,mat]}
            if ident in reserved:
                raise UnsupportedScene("new plane instance ID collision")
            reserved[ident]=spec
            patches.append({"op":"add","node":ident,"path":[],"value":spec})
            patches.append({"op":"add","node":root,"path":["inputs",len(inputs)],"value":ident})
            inputs.append(ident)
    result=apply_patches(graph,patches,expected_source_hash=expected_source_hash)
    clean=compile_graph(result.document)
    if result.graph.source_hash!=clean.source_hash or any(
            result.graph.nodes[k].content_hash!=clean.nodes[k].content_hash for k in clean.nodes):
        raise ValueError("repair differs from clean reconstruction")
    rebound=bind_scene(result.graph,root=binding.root,native_only=True)
    # An implicit fitted camera can change when geometry moves. Pin the actual
    # engine camera rather than silently accepting a different shot.
    if rebound.scene.camera != repaired.camera:
        if graph.world_ids():
            raise ValueError("canonical world camera differs from engine result")
        import json
        camera=json.loads(json.dumps(asdict(repaired.camera),allow_nan=False))
        patches=[p for p in patches if not (p["node"]=="$scene" and p["path"]==["camera"])]
        patches.append({"op":"set","node":"$scene","path":["camera"],"value":camera})
        result=apply_patches(graph,patches,expected_source_hash=expected_source_hash)
        rebound=bind_scene(result.graph,root=binding.root,native_only=True)
        if result.graph.source_hash!=compile_graph(result.document).source_hash:
            raise ValueError("camera lock differs from clean reconstruction")
    _verify_native_result(repaired,rebound.scene)
    return result


# Backwards-compatible name from the first evidence-binding draft.
reconcile_sphere_repair = reconcile_engine_repair
