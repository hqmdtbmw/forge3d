"""Deterministic joint frames from supplied semantic landmarks.

This does not infer anatomy from an image. Landmarks and parentage are explicit
evidence; nearest-bone skin weights are a separate, replaceable operation.
"""
import math
import numpy as np


def _mul(a,b):
    ax,ay,az,aw=a;bx,by,bz,bw=b
    return np.array([aw*bx+ax*bw+ay*bz-az*by,
                     aw*by-ax*bz+ay*bw+az*bx,
                     aw*bz+ax*by-ay*bx+az*bw,
                     aw*bw-ax*bx-ay*by-az*bz])


def _align_y(direction):
    d=np.asarray(direction,float);length=float(np.linalg.norm(d))
    if length<=1e-12 or not math.isfinite(length):raise ValueError("coincident rig landmarks")
    d=d/length
    if d[1]<-1+1e-12:return np.array([1.,0.,0.,0.])
    q=np.array([d[2],0.,-d[0],1+d[1]])
    return q/np.linalg.norm(q)


def _canon_q(q):
    q=q/np.linalg.norm(q)
    if q[3]<0:q=-q
    return [float(x) for x in q]


def fit(landmarks):
    from .semantic_domains import fields,name,vec
    if not isinstance(landmarks,list) or not 1<=len(landmarks)<=512:
        raise ValueError("invalid rig landmark count")
    by={};children={}
    for p in landmarks:
        fields(p,{"id","parent","position","aim"},"landmark")
        name(p["id"],"landmark");vec(p["position"],3,"landmark")
        if p["id"] in by or (p["parent"] is not None and
                             (not isinstance(p["parent"],str) or p["parent"] not in by)):
            raise ValueError("landmarks must be unique and parent-first")
        by[p["id"]]=p;children[p["id"]]=[]
        if p["parent"] is not None:children[p["parent"]].append(p["id"])
    world={};out=[]
    from .skin_kernel import _rotation
    for p in landmarks:
        jid=p["id"];kids=sorted(children[jid]);aim=p["aim"]
        if aim is not None and (not isinstance(aim,str) or aim not in kids):
            raise ValueError("landmark aim must be a direct child")
        if aim is None and kids:aim=kids[0]
        parent=p["parent"];position=np.asarray(p["position"],float)
        if aim is not None:
            q=_align_y(np.asarray(by[aim]["position"],float)-position)
        elif parent is not None:q=world[parent][1].copy()
        else:q=np.array([0.,0.,0.,1.])
        world[jid]=(position,q)
        if parent is None:
            local_pos=position;local_q=q
        else:
            pp,pq=world[parent]
            local_pos=_rotation(pq).T@(position-pp)
            inv=np.array([-pq[0],-pq[1],-pq[2],pq[3]])
            local_q=_mul(inv,q)
        out.append({"id":jid,"parent":parent,"translation":[float(v) for v in local_pos],
                    "rotation":_canon_q(local_q)})
    return out


def rig_node(node_id,landmarks):
    from .scenegraph import digest
    from copy import deepcopy
    return {"id":node_id,"kind":"rig","inputs":[],"params":{
        "joints":fit(landmarks),"fit":{"method":"landmark-frame.v1",
        "landmarks":deepcopy(landmarks),"sha256":digest(landmarks)}}}


def validate_fit(params):
    from .scenegraph import digest
    f=params["fit"]
    if (not isinstance(f,dict) or set(f)!={"method","landmarks","sha256"}
            or f["method"]!="landmark-frame.v1" or f["sha256"]!=digest(f["landmarks"])):
        raise ValueError("invalid rig fit provenance")
    expected=fit(f["landmarks"]);actual=params["joints"]
    if len(expected)!=len(actual):
        raise ValueError("rig differs from landmark fit")
    for a,b in zip(actual,expected):
        if (a["id"]!=b["id"] or a["parent"]!=b["parent"] or
            not np.allclose(a["translation"],b["translation"],rtol=0,atol=1e-9)
            or not np.allclose(a["rotation"],b["rotation"],rtol=0,atol=1e-9)):
            raise ValueError("rig differs from landmark fit")
