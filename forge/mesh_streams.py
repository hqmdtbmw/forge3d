"""Typed, independently addressable vertex streams for identified meshes.

The stream row order is the canonical mesh's vertex_ids order. Stream blobs
are immutable NPY arrays; their descriptors are part of the mesh node hash.
"""
from __future__ import annotations
import io
import re
import numpy as np

from .merkle_arrays import put_bytes

WIDTH={"NORMAL":(3,),"TANGENT":(4,)}
UV=re.compile(r"TEXCOORD_([0-7])\Z")
COLOR=re.compile(r"COLOR_([0-7])\Z")
MAX_BYTES=64*1024*1024
DTYPES={"<f4","|u1","<u2"}


def validate_bindings(streams,count,*,check_frame=True):
    if not isinstance(streams,dict) or not streams or len(streams)>18:
        raise ValueError("invalid mesh stream bindings")
    for role,d in streams.items():
        widths=WIDTH.get(role)
        if isinstance(role,str) and UV.fullmatch(role):widths=(2,)
        if isinstance(role,str) and COLOR.fullmatch(role):widths=(3,4)
        if (not widths or not isinstance(d,dict) or set(d)!={"object","bytes","dtype","shape","normalized"} or
            not isinstance(d["object"],str) or len(d["object"])!=64 or
            any(c not in "0123456789abcdef" for c in d["object"]) or
            type(d["bytes"])!=int or not 1<=d["bytes"]<=MAX_BYTES or
            not isinstance(d["dtype"],str) or d["dtype"] not in DTYPES or type(d["normalized"])!=bool or
            not isinstance(d["shape"],list) or len(d["shape"])!=2 or
            type(d["shape"][0])!=int or d["shape"][0]!=count or type(d["shape"][1])!=int or d["shape"][1] not in widths or
            (role in WIDTH and (d["dtype"]!="<f4" or d["normalized"])) or
            (d["dtype"]=="<f4" and d["normalized"]) or
            (d["dtype"]!="<f4" and not d["normalized"])):
            raise ValueError("invalid vertex stream: "+str(role))
    if check_frame and "TANGENT" in streams and "NORMAL" not in streams:
        raise ValueError("tangent stream requires normals")
    return streams


def validate_array(role,a):
    if not isinstance(a,np.ndarray) or a.ndim!=2 or a.dtype.str not in DTYPES or not a.flags.c_contiguous:
        raise ValueError("invalid stream array")
    widths=WIDTH.get(role)
    if isinstance(role,str) and UV.fullmatch(role):widths=(2,)
    if isinstance(role,str) and COLOR.fullmatch(role):widths=(3,4)
    if not widths or a.shape[1] not in widths or not len(a):raise ValueError("invalid stream role or width")
    if not np.isfinite(a).all():raise ValueError("non-finite vertex stream")
    if role in WIDTH:
        length=np.linalg.norm(a[:,:3].astype(float),axis=1)
        if np.max(np.abs(length-1))>5e-3:raise ValueError("non-unit normal or tangent")
        if role=="TANGENT" and np.max(np.abs(np.abs(a[:,3])-1))>1e-4:
            raise ValueError("invalid tangent handedness")
    if COLOR.fullmatch(role) and a.dtype.kind=="f" and np.any((a<0)|(a>1)):
        raise ValueError("vertex colour must be in [0, 1]")
    return a


def store(role,array,normalized,blobs):
    a=np.ascontiguousarray(array)
    validate_array(role,a)
    validate_bindings({role:{"object":"0"*64,"bytes":1,"dtype":a.dtype.str,
                            "shape":list(a.shape),"normalized":normalized}},len(a),check_frame=False)
    f=io.BytesIO();np.save(f,a,allow_pickle=False)
    d=dict(put_bytes(f.getvalue(),blobs,True),dtype=a.dtype.str,shape=list(a.shape),normalized=normalized)
    validate_bindings({role:d},len(a),check_frame=False)
    return d


def read_path(role,desc,path,*,decoded=True):
    a=np.load(path,mmap_mode="r",allow_pickle=False)
    if not isinstance(a,np.ndarray) or list(a.shape)!=desc["shape"] or a.dtype.str!=desc["dtype"]:
        raise ValueError("vertex stream descriptor mismatch")
    validate_array(role,a)
    if not decoded:return a
    v=a.astype(np.float64)
    if desc["normalized"]:v/=np.iinfo(a.dtype).max
    return v


def read(role,desc,blobs,*,decoded=True):
    return read_path(role,desc,blobs.verify(desc["object"],desc["bytes"]),decoded=decoded)


def interpolate_many(graph,node,samples,blobs):
    n=graph.nodes[node]
    if n.kind not in ("mesh","surface"):raise ValueError("expected identified mesh")
    p=n.spec()["params"];streams=p.get("streams",{})
    if not isinstance(samples,list) or not 1<=len(samples)<=100_000:raise ValueError("invalid stream samples")
    arrays={role:read(role,d,blobs) for role,d in streams.items()}
    rows=[]
    for face_index,barycentric in samples:
        rows.append(_interpolate(p,arrays,face_index,barycentric))
    return rows


def _interpolate(p,arrays,face_index,barycentric):
    if type(face_index)!=int or not 0<=face_index<len(p["triangles"]):raise ValueError("invalid face")
    b=np.asarray(barycentric,float)
    if b.shape!=(3,) or not np.isfinite(b).all() or np.any(b< -1e-9) or abs(b.sum()-1)>1e-8:
        raise ValueError("invalid barycentric coordinates")
    indices=p["triangles"][face_index];out={}
    for role,a in arrays.items():
        v=b@a[indices]
        if role in WIDTH:
            length=np.linalg.norm(v[:3])
            if length<1e-12:raise ValueError("degenerate interpolated frame")
            v[:3]/=length
            if role=="TANGENT":
                if abs(v[3])<1e-8:raise ValueError("ambiguous tangent handedness")
                v[3]=1 if v[3]>0 else -1
        out[role]=v.tolist()
    if "NORMAL" in out and "TANGENT" in out:
        normal=np.asarray(out["NORMAL"]);tangent=np.asarray(out["TANGENT"][:3])
        tangent-=normal*(normal@tangent);length=np.linalg.norm(tangent)
        if length<1e-12:raise ValueError("degenerate interpolated tangent frame")
        out["TANGENT"][:3]=(tangent/length).tolist()
    return out


def interpolate(graph,node,face_index,barycentric,blobs):
    return interpolate_many(graph,node,[(face_index,barycentric)],blobs)[0]


def sample_surface(graph,instance,face_index,barycentric,blobs,*,lod=0.):
    from .pbr_kernel import evaluate
    n=graph.nodes[instance]
    if n.kind!="instance" or graph.nodes[n.inputs[1]].kind!="pbr_material":
        raise ValueError("expected PBR mesh instance")
    row=interpolate(graph,n.inputs[0],face_index,barycentric,blobs)
    uv={int(k.split("_")[-1]):v for k,v in row.items() if UV.fullmatch(k)}
    color=row.get("COLOR_0")
    channels=evaluate(graph,n.inputs[1],uv,blobs,lod=lod,vertex_color=color)
    return {"streams":row,"channels":channels}
