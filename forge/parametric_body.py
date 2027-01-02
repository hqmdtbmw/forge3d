"""Fit a pinned CC0 parametric base to the scan's candidate skeleton.

This creates an *inferred* under-clothing body, not the person's hidden ground
truth. No MakeHuman code is imported. Source vertex/face/UV IDs are retained.
The visible scan remains authoritative for face, hands and other observed skin.
"""
from dataclasses import dataclass
import json
import math
from pathlib import Path

import numpy as np

from .human_rig import BONES

TARGETS=[b[0] for b in BONES]
TI={n:i for i,n in enumerate(TARGETS)}
PINNED_COMMIT="a8bc2d54ff0ac92e78ff71431b1023eda42bf482"

def read_base(path):
    """Read the MakeHuman body group only; retain source indices and UVs."""
    vertices=[];uvs=[];faces=[];group=None
    for line in Path(path).read_text().splitlines():
        f=line.split()
        if not f or f[0].startswith("#"):continue
        if f[0]=="v":vertices.append(tuple(map(float,f[1:4])))
        elif f[0]=="vt":uvs.append(tuple(map(float,f[1:3])))
        elif f[0]=="g":group=f[1] if len(f)>1 else None
        elif f[0]=="f" and group=="body":
            face=[]
            for c in f[1:]:
                a=c.split("/")
                if len(a)<2 or not a[0] or not a[1]:raise ValueError("UV corner required")
                v,t=int(a[0])-1,int(a[1])-1
                if not 0<=v<len(vertices) or not 0<=t<len(uvs):raise ValueError("bad body index")
                face.append((v,t))
            if len(face)<3:raise ValueError("bad body face")
            faces.append(tuple(face))
    if not vertices or not faces:raise ValueError("missing body surface")
    return np.asarray(vertices,dtype=np.float64),np.asarray(uvs,dtype=np.float64),faces

def target_for(name,bones):
    """Collapse detailed source joints to the existing editable rig."""
    seen=set()
    while name and name not in seen:
        seen.add(name);side=name[-2:] if name.endswith((".L",".R")) else ""
        if name=="root" or name.startswith("pelvis"):return "pelvis"
        if name.startswith("spine"):return "chest" if name=="spine01" else "spine"
        if name.startswith("neck"):return "neck"
        if name=="head":return "head"
        for prefix,out in (("clavicle","clavicle"),("upperarm","upper_arm"),
                           ("lowerarm","forearm"),("wrist","hand"),
                           ("finger","hand"),("metacarpal","hand"),
                           ("upperleg","thigh"),("lowerleg","shin"),
                           ("foot","foot"),("toe","foot")):
            if name.startswith(prefix) and side:return out+side
        parent=bones.get(name,{}).get("parent")
        if not parent:return "head" if name in ("jaw","eye.L","eye.R") else "pelvis"
        name=parent
    raise ValueError("cyclic source skeleton")

def _rot(a,b):
    a=a/np.linalg.norm(a);b=b/np.linalg.norm(b)
    c=float(np.clip(a@b,-1,1));v=np.cross(a,b)
    if c>1-1e-12:return np.eye(3)
    if c< -1+1e-10:
        basis=np.eye(3)[np.argmin(np.abs(a))];u=np.cross(a,basis);u/=np.linalg.norm(u)
        return 2*np.outer(u,u)-np.eye(3)
    x,y,z=v;k=np.array([[0,-z,y],[z,0,-x],[-y,x,0]])
    return np.eye(3)+k+k@k/(1+c)

def _up(v):
    # MakeHuman: Y-up, +Z forward, +X anatomical left. Scan: Z-up,
    # +Y forward, -X anatomical left. This is a proper rotation, not a mirror.
    return np.stack((-v[...,0],v[...,2],v[...,1]),axis=-1)

def fit_body(vertices,uvs,faces,rig,weights,radial_scale=.92):
    """Return fitted body, per-vertex target weights and a visibility mask.

    The transform maps canonical source joint intervals onto target intervals.
    Radial scale is an explicit prior for a body beneath garments, not a
    measured body shape. It must be tested against the actual garment surface.
    """
    if rig.get("license")!="CC0" or weights.get("license")!="CC0":
        raise ValueError("only pinned CC0 source assets are accepted")
    if not .75<=radial_scale<=1.:raise ValueError("invalid radial prior")
    src_bones=rig["bones"];joint=rig["joints"]
    def j(name):
        if name not in joint:raise ValueError("missing joint "+name)
        return _up(vertices[joint[name]].mean(axis=0))
    def h(b):return j(src_bones[b]["head"])
    def t(b):return j(src_bones[b]["tail"])
    anchors={
      "pelvis":(h("spine05"),h("spine03")),
      "spine":(h("spine03"),h("spine01")),
      "chest":(h("spine01"),h("neck01")),
      "neck":(h("neck01"),h("head")),"head":(h("head"),t("head"))
    }
    for side in ("L","R"):
        suff="."+side
        for target,start,end in (
          ("clavicle","clavicle","clavicle"),
          ("upper_arm","upperarm01","upperarm02"),
          ("forearm","lowerarm01","lowerarm02"),
          ("hand","wrist","finger3-3"),
          ("thigh","upperleg01","upperleg02"),
          ("shin","lowerleg01","lowerleg02"),
          ("foot","foot","toe3-3")):
            anchors[target+suff]=(h(start+suff),t(end+suff))
    ids=sorted({v for f in faces for v,_ in f});local={v:i for i,v in enumerate(ids)}
    p=vertices[ids];W=np.zeros((len(ids),len(TARGETS)),float)
    for bone,entries in weights["weights"].items():
        target=target_for(bone,src_bones)
        if target not in TI:raise ValueError("unmapped bone "+bone)
        for ix,w in entries:
            if ix in local:
                if not math.isfinite(w) or w<0:raise ValueError("invalid source weight")
                W[local[ix],TI[target]]+=w
    total=W.sum(axis=1)
    if np.any(total<1e-6):raise ValueError("unweighted body vertex")
    W/=total[:,None]
    # Transform source coordinates around each corresponding joint interval.
    # The source-to-target unit conversion is based on the body height, not a
    # per-bone global rescale. Axial stretch follows the target bone lengths.
    scale=1.83/16.9455;source=_up(p)
    out=np.zeros_like(source)
    for i,(name,_,head,tail,_) in enumerate(BONES):
        sh,st=anchors[name];a=st-sh;sl=np.linalg.norm(a)
        dh=np.asarray(head);dt=np.asarray(tail);b=dt-dh;dl=np.linalg.norm(b)
        if min(sl,dl)<1e-8:raise ValueError("degenerate joint interval "+name)
        R=_rot(a,b);axis=b/dl
        v=(source-sh)*scale;v=v@R.T
        axial=v@axis
        fitted=dh+(v-axial[:,None]*axis)*radial_scale+axial[:,None]*axis*(dl/(sl*scale))
        out+=W[:,i,None]*fitted
    if not np.isfinite(out).all():raise ValueError("nonfinite body fit")
    # The source's detailed weights are collapsed and pruned for the target rig.
    top=np.argsort(-W,axis=1,kind="stable")[:,:4];w=np.take_along_axis(W,top,axis=1)
    w/=w.sum(axis=1,keepdims=True)
    visible=(W[:,TI["head"]]+W[:,TI["hand.L"]]+W[:,TI["hand.R"]])<.45
    local_faces=[tuple((local[v],t) for v,t in f) for f in faces]
    return {"vertices":out,"uvs":uvs,"faces":local_faces,"source_vertex_ids":ids,
            "bone_indices":top,"bone_weights":w,"visible_mask":visible,
            "radial_scale":radial_scale,"source_scale":scale}

def constrain_under_shell(body,raycast,margin=.008):
    """Project inferred visible skin inside a measured garment shell.

    raycast(origin, direction, max_distance, region) returns (hit, distance)
    or None. It is deliberately injected so the Blender adapter can use BVHs.
    Missing or ambiguous intersections are reported, never treated as proof.
    """
    if not 0<margin<=.04:raise ValueError("invalid shell margin")
    p=np.asarray(body["vertices"],float).copy()
    ids=np.asarray(body["bone_indices"],int);weights=np.asarray(body["bone_weights"],float)
    visible=np.asarray(body["visible_mask"],bool)
    centers=np.zeros_like(p)
    for k,(name,_,h,t,_) in enumerate(BONES):
        rows,slots=np.where(ids==k)
        if not len(rows):continue
        a=np.asarray(h);d=np.asarray(t)-a
        u=np.clip(((p[rows]-a)@d)/(d@d),0.,1.)
        q=a+u[:,None]*d
        np.add.at(centers,rows,q*weights[rows,slots,None])
    delta=p-centers;length=np.linalg.norm(delta,axis=1)
    dominant=ids[np.arange(len(p)),np.argmax(weights,axis=1)]
    hits=misses=ambiguous=0;displacements=[]
    for i in np.flatnonzero(visible):
        r=length[i]
        if r<1e-8:continue
        name=TARGETS[int(dominant[i])]
        region="legs" if name.startswith(("thigh","shin","foot")) else "torso"
        direction=delta[i]/r
        hit=raycast(centers[i],direction,r+margin,region)
        if hit is None:misses+=1;continue
        distance=float(hit[1])
        if not math.isfinite(distance) or distance<0:
            ambiguous+=1;continue
        target=max(0.,distance-margin)
        if target<.45*r:
            ambiguous+=1;continue
        move=max(0.,r-target)
        if move:
            p[i]=centers[i]+direction*target
            hits+=1;displacements.append(move)
    out=dict(body);out["vertices"]=p
    out["shell_projection"]={"margin_m":margin,"corrected_vertices":hits,
      "no_hit_vertices":misses,"ambiguous_vertices":ambiguous,
      "max_correction_m":max(displacements,default=0.),
      "status":"CANDIDATE_NOT_COLLISION_CERTIFIED"}
    return out

def constrain_nearest(body,nearest,margin=.008,max_distance=.15):
    """Project protruding inferred points behind the nearest oriented shell.

    A nearest-surface test is conservative at open boundaries. Distances and
    ambiguous points are recorded; a separate collision audit is required.
    """
    if not 0<margin<.04 or not margin<max_distance<=.25:raise ValueError("invalid shell budget")
    p=np.asarray(body["vertices"],float).copy()
    ids=np.asarray(body["bone_indices"],int);w=np.asarray(body["bone_weights"],float)
    mask=np.asarray(body["visible_mask"],bool)
    dominant=ids[np.arange(len(p)),np.argmax(w,axis=1)]
    moved=[];miss=0;ambiguous=0
    for i in np.flatnonzero(mask):
        name=TARGETS[int(dominant[i])]
        region="legs" if name.startswith(("thigh","shin","foot")) else "torso"
        found=nearest(p[i],region,max_distance)
        if found is None:miss+=1;continue
        q,n=map(lambda a:np.asarray(a,float),found)
        nlen=np.linalg.norm(n)
        if nlen<1e-8 or np.linalg.norm(p[i]-q)>max_distance:ambiguous+=1;continue
        n=n/nlen;side=float((p[i]-q)@n)
        if side> -margin:
            step=side+margin
            if step>.10:ambiguous+=1;continue
            p[i]-=step*n;moved.append(step)
    out=dict(body);out["vertices"]=p
    out["nearest_projection"]={"margin_m":margin,"corrected_vertices":len(moved),
      "no_hit_vertices":miss,"ambiguous_vertices":ambiguous,"max_correction_m":max(moved,default=0.),
      "status":"CANDIDATE_NOT_COLLISION_CERTIFIED"}
    return out
