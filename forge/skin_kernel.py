"""Canonical skin bindings, deterministic linear-blend projection and strain gates.

No cloth dynamics, anatomical correctness or automatic skeleton discovery is
implied. Source meshes, rigs and motions remain independent kernel nodes.
"""
from __future__ import annotations

import math
import numpy as np

MAX_INFLUENCES=4


def _rotation(q):
    x,y,z,w=q
    return np.array([
        [1-2*(y*y+z*z),2*(x*y-z*w),2*(x*z+y*w)],
        [2*(x*y+z*w),1-2*(x*x+z*z),2*(y*z-x*w)],
        [2*(x*z-y*w),2*(y*z+x*w),1-2*(x*x+y*y)]],dtype=float)


def matrices(joints,pose=None):
    out={}
    for j in joints:
        p=pose[j["id"]] if pose is not None else j
        m=np.eye(4);m[:3,:3]=_rotation(p["rotation"]);m[:3,3]=p["translation"]
        if j["parent"] is not None:m=out[j["parent"]]@m
        out[j["id"]]=m
    return out


def validate_params(p,where):
    if not isinstance(p,dict) or set(p)!={"method","provenance","weights"}:
        raise ValueError(f"{where}: invalid skin fields")
    if p["method"]!="linear-blend.v1" or p["provenance"] not in ("authored","nearest-bone.v1"):
        raise ValueError(f"{where}: unsupported skin method or provenance")
    weights=p["weights"]
    if not isinstance(weights,dict) or not 3<=len(weights)<=100_000:
        raise ValueError(f"{where}: invalid skin weights")
    from .semantic_domains import name,number
    for vid,items in weights.items():
        name(vid,where)
        if not isinstance(items,list) or not 1<=len(items)<=MAX_INFLUENCES:
            raise ValueError(f"{where}: invalid influence count")
        ids=[];total=0.
        for item in items:
            if not isinstance(item,dict) or set(item)!={"joint","weight"}:
                raise ValueError(f"{where}: invalid influence")
            name(item["joint"],where)
            w=item["weight"]
            if not number(w) or not 0<w<=1:raise ValueError(f"{where}: invalid weight")
            ids.append(item["joint"]);total+=w
        if ids!=sorted(set(ids)) or abs(total-1)>1e-6:
            raise ValueError(f"{where}: weights must be unique, sorted and normalized")


def validate_binding(skin, specs):
    instance,rig=(specs[i] for i in skin["inputs"])
    geom=specs[instance["inputs"][0]]
    if geom["kind"] not in ("mesh","surface"):
        raise ValueError("skin requires a direct identified mesh or surface")
    ids=set(geom["params"]["vertex_ids"]);joints={j["id"] for j in rig["params"]["joints"]}
    weights=skin["params"]["weights"]
    if set(weights)!=ids or any(x["joint"] not in joints for row in weights.values() for x in row):
        raise ValueError("skin must cover every vertex exactly and reference existing joints")


def auto_bind(graph,instance_id,rig_id,skin_id,*,influences=4,power=2.):
    """Deterministic nearest-bone weight seed; skeleton is supplied, not inferred."""
    if type(influences) is not int or not 1<=influences<=MAX_INFLUENCES:
        raise ValueError("invalid influence budget")
    if type(power) not in (int,float) or not math.isfinite(power) or not 0<power<=8:
        raise ValueError("invalid distance exponent")
    inst,rig=graph.nodes[instance_id],graph.nodes[rig_id]
    if inst.kind!="instance" or rig.kind!="rig":
        raise ValueError("expected instance and rig")
    geom=graph.nodes[inst.inputs[0]]
    if geom.kind not in ("mesh","surface"):
        raise ValueError("automatic binding requires identified vertices")
    joints=rig.spec()["params"]["joints"];rest=matrices(joints)
    children={j["id"]:[] for j in joints}
    for j in joints:
        if j["parent"] is not None:children[j["parent"]].append(j["id"])
    segments=[]
    for j in joints:
        jid=j["id"];a=rest[jid][:3,3]
        ends=[rest[c][:3,3] for c in children[jid]] or [a]
        segments.extend((jid,a,b) for b in ends)
    p=geom.spec()["params"];weights={}
    for vid,vertex in zip(p["vertex_ids"],p["vertices"]):
        v=np.asarray(vertex,float);dist={}
        for jid,a,b in segments:
            d=b-a;den=float(d@d)
            u=0. if den==0 else float(np.clip((v-a)@d/den,0,1))
            distance=float(np.linalg.norm(v-(a+u*d)))
            dist[jid]=min(dist.get(jid,float("inf")),distance)
        ranked=sorted(dist,key=lambda j:(dist[j],j))[:influences]
        # Normalize relative distances before exponentiation to avoid overflow.
        best=max(dist[ranked[0]],1e-8)
        raw=[(j,max(1e-12,(best/max(dist[j],1e-8))**power)) for j in ranked]
        total=sum(w for _,w in raw)
        weights[vid]=[{"joint":j,"weight":w/total} for j,w in sorted(raw)]
    return {"id":skin_id,"kind":"skin","inputs":[instance_id,rig_id],
            "params":{"method":"linear-blend.v1","provenance":"nearest-bone.v1","weights":weights}}


def deform(graph,skin_id,pose):
    skin=graph.nodes[skin_id]
    if skin.kind!="skin":raise ValueError("expected skin node")
    instance,rig=(graph.nodes[k] for k in skin.inputs)
    geom=graph.nodes[instance.inputs[0]].spec()
    joints=rig.spec()["params"]["joints"]
    if set(pose)!={j["id"] for j in joints}:raise ValueError("pose joint set differs from rig")
    p=geom["params"]
    from .semantic_domains import fields,vec,quat
    for joint in pose.values():
        fields(joint,{"translation","rotation"},"pose")
        vec(joint["translation"],3,"pose");quat(joint["rotation"],"pose")
    if all(pose[j["id"]]["translation"]==j["translation"] and
           pose[j["id"]]["rotation"]==j["rotation"] for j in joints):
        return [list(v) for v in p["vertices"]]
    rest=matrices(joints);posed=matrices(joints,pose)
    transform={k:posed[k]@np.linalg.inv(rest[k]) for k in rest}
    weights=skin.spec()["params"]["weights"];p=geom["params"]
    if all(np.array_equal(transform[k],np.eye(4)) for k in transform):
        return [list(v) for v in p["vertices"]]
    out=[]
    for vid,v in zip(p["vertex_ids"],p["vertices"]):
        x=np.asarray([*v,1.]);y=np.zeros(4)
        for item in weights[vid]:y+=item["weight"]*(transform[item["joint"]]@x)
        out.append([float(t) for t in y[:3]/y[3]])
    if not np.isfinite(out).all():raise ValueError("non-finite skinned vertices")
    return out



def transport_streams(geometry,vertices,blobs):
    """Transport authored shading frames by the deformed surface differential.

    Each triangle contributes its area-weighted 3D differential to incident
    vertices. Normals use inverse-transpose and tangents use the differential.
    Authored tangent/normal angles are preserved under rigid motion rather
    than silently repairing source data. Shading interpolation may orthogonalize
    the frame separately. UV and colour streams remain unchanged. Singular
    or collapsed patches fail instead of silently retaining stale frames.
    This is a discrete surface approximation, not collision or anatomy proof.
    """
    from . import mesh_streams
    p=geometry["params"];streams=p.get("streams",{})
    if not set(streams)&{"NORMAL","TANGENT"}:return dict(streams)
    source=np.asarray(p["vertices"],dtype=np.float64);target=np.asarray(vertices,dtype=np.float64)
    if target.shape!=source.shape or not np.isfinite(target).all():
        raise ValueError("invalid deformed vertex positions")
    displacement=target-source
    if np.max(np.abs(displacement-displacement[0]))<=1e-12:return dict(streams)
    if blobs is None:raise ValueError("deformed shading frames require a verified blob store")
    faces=np.asarray(p["triangles"],dtype=np.int64)
    def basis(v):
        a,b,c=(v[faces[:,i]] for i in range(3))
        e1=b-a;e2=c-a;n=np.cross(e1,e2);area=np.linalg.norm(n,axis=1)
        if not np.isfinite(area).all() or np.any(area<=1e-14):
            raise ValueError("skin frame contains a collapsed triangle")
        return np.stack((e1,e2,n/area[:,None]),axis=2),area
    rest,area=basis(source);posed,posed_area=basis(target)
    if np.any(posed_area/area<1e-8):
        raise ValueError("skin frame exceeds area-collapse gate")
    try:
        face=posed@np.linalg.inv(rest)
        total=np.zeros((len(source),3,3),dtype=np.float64)
        weights=np.zeros(len(source),dtype=np.float64)
        for corner in range(3):
            np.add.at(total,faces[:,corner],face*area[:,None,None])
            np.add.at(weights,faces[:,corner],area)
        if np.any(weights<=0):raise ValueError("unreferenced skin frame vertex")
        jac=total/weights[:,None,None]
        det=np.linalg.det(jac)
        if not np.isfinite(det).all() or np.any(det<=1e-8):
            raise ValueError("singular or inverted averaged skin frame")
        inv_t=np.swapaxes(np.linalg.inv(jac),1,2)
    except np.linalg.LinAlgError as exc:
        raise ValueError("singular skin frame") from exc
    def unit(a,where):
        length=np.linalg.norm(a,axis=1)
        if not np.isfinite(length).all() or np.any(length<=1e-10):
            raise ValueError("degenerate "+where)
        return a/length[:,None]
    out=dict(streams)
    normal=mesh_streams.read("NORMAL",streams["NORMAL"],blobs)
    n=unit(np.einsum("nij,nj->ni",inv_t,normal),"deformed normal")
    out["NORMAL"]=mesh_streams.store("NORMAL",n.astype("<f4"),False,blobs)
    if "TANGENT" in streams:
        tangent=mesh_streams.read("TANGENT",streams["TANGENT"],blobs)
        t=np.einsum("nij,nj->ni",jac,tangent[:,:3])
        t=unit(t,"deformed tangent")
        values=np.column_stack((t,tangent[:,3]*np.sign(det))).astype("<f4")
        out["TANGENT"]=mesh_streams.store("TANGENT",values,False,blobs)
    return out

def evaluate(graph,skin_id,motion_id,seconds):
    from .semantic_domains import sample_motion
    skin=graph.nodes[skin_id];motion=graph.nodes[motion_id]
    if skin.kind!="skin" or motion.kind!="motion" or skin.inputs[1]!=motion.inputs[0]:
        raise ValueError("motion and skin must share a rig")
    return deform(graph,skin_id,sample_motion(graph,motion_id,seconds))


def motion_gate(graph,skin_id,motion_id,times,*,max_stretch=1.5,min_stretch=.5,max_step_m=None,
                min_area_ratio=.25,max_area_ratio=2.25):
    """Sampled edge/area strain and displacement, not continuous contact certification."""
    if (not isinstance(times,list) or not 2<=len(times)<=4096 or
        any(type(t) not in (int,float) or not math.isfinite(t) or t<0 for t in times) or
        any(b<=a for a,b in zip(times,times[1:]))):
        raise ValueError("strictly increasing finite sample times required")
    if (any(type(x) not in (int,float) or not math.isfinite(x) for x in (min_stretch,max_stretch))
            or not 0<min_stretch<=1<=max_stretch or (max_step_m is not None and
            (type(max_step_m) not in (int,float) or not math.isfinite(max_step_m) or max_step_m<=0))):
        raise ValueError("invalid motion gate")
    if (any(type(x) not in (int,float) or not math.isfinite(x)
            for x in (min_area_ratio,max_area_ratio)) or not 0<min_area_ratio<=1<=max_area_ratio):
        raise ValueError("invalid area gate")
    skin=graph.nodes[skin_id];inst=graph.nodes[skin.inputs[0]]
    p=graph.nodes[inst.inputs[0]].spec()["params"]
    v=np.asarray(p["vertices"],float)
    edges=sorted({tuple(sorted((a,b))) for f in p["triangles"] for a,b in zip(f,f[1:]+f[:1])})
    e=np.asarray(edges,dtype=int);length=np.linalg.norm(v[e[:,0]]-v[e[:,1]],axis=1)
    if np.any(length<=1e-12):raise ValueError("degenerate rest edge")
    faces=np.asarray(p["triangles"],dtype=int)
    def areas(points):
        a,b,c=(points[faces[:,i]] for i in range(3))
        return np.linalg.norm(np.cross(b-a,c-a),axis=1)
    rest_area=areas(v)
    if np.any(rest_area<=1e-14):raise ValueError("degenerate rest triangle")
    lo=float("inf");hi=0.;area_lo=float("inf");area_hi=0.;step=0.;prev=None
    for t in times:
        cur=np.asarray(evaluate(graph,skin_id,motion_id,t),float)
        ratio=np.linalg.norm(cur[e[:,0]]-cur[e[:,1]],axis=1)/length
        lo=min(lo,float(ratio.min()));hi=max(hi,float(ratio.max()))
        area=areas(cur)/rest_area
        area_lo=min(area_lo,float(area.min()));area_hi=max(area_hi,float(area.max()))
        if prev is not None:step=max(step,float(np.linalg.norm(cur-prev,axis=1).max()))
        prev=cur
    gates={"edge_stretch":lo>=min_stretch and hi<=max_stretch,
           "triangle_area":area_lo>=min_area_ratio and area_hi<=max_area_ratio,
           "step":max_step_m is None or step<=max_step_m}
    return {"protocol":"forge.skin-motion-gate/2","skin":skin_id,"motion":motion_id,
            "times":times,"min_edge_ratio":lo,"max_edge_ratio":hi,"max_step_m":step,
            "min_area_ratio":area_lo,"max_area_ratio":area_hi,
            "gates":gates,"passed":all(gates.values()),
            "scope":"sampled strain, area and displacement only; no cloth/contact/anatomy certification"}
