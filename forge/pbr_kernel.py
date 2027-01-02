"""Typed glTF-style PBR material bindings and CPU texture-channel evaluation.

Texture bytes remain content addressed. This evaluates material channels, not
lighting or a certified rendered appearance.
"""
from __future__ import annotations

import math
import numpy as np

ROLES=("base_color","metal_rough","normal","occlusion","emissive")
MIMES={"image/png":".png","image/jpeg":".jpg"}
MAX_TEXTURE_BYTES=64*1024*1024
WRAP={10497,33071,33648}
MAG={None,9728,9729}
MIN={None,9728,9729,9984,9985,9986,9987}


def _num(x,lo=None,hi=None):
    try:return type(x) in (int,float) and math.isfinite(x) and (lo is None or x>=lo) and (hi is None or x<=hi)
    except OverflowError:return False


def texture(p):
    if (not isinstance(p,dict) or set(p)!={"object","bytes","mime"} or
        not isinstance(p["object"],str) or len(p["object"])!=64 or
        any(c not in "0123456789abcdef" for c in p["object"]) or
        type(p["bytes"])!=int or not 1<=p["bytes"]<=MAX_TEXTURE_BYTES or
        not isinstance(p["mime"],str) or p["mime"] not in MIMES):
        raise ValueError("invalid texture resource")
    return p


def material(p):
    keys={"base_color","metallic","roughness","normal_scale","occlusion_strength","emissive",
          "alpha_mode","alpha_cutoff","double_sided","slots"}
    if not isinstance(p,dict) or set(p)!=keys:raise ValueError("invalid PBR material fields")
    for k,n in (("base_color",4),("emissive",3)):
        if not isinstance(p[k],list) or len(p[k])!=n or not all(_num(x,0,1) for x in p[k]):
            raise ValueError("invalid PBR colour")
    if (not _num(p["metallic"],0,1) or not _num(p["roughness"],0,1) or
        not _num(p["normal_scale"]) or not _num(p["occlusion_strength"],0,1) or
        p["alpha_mode"] not in ("OPAQUE","MASK","BLEND") or not _num(p["alpha_cutoff"],0,1) or
        type(p["double_sided"])!=bool or not isinstance(p["slots"],list) or len(p["slots"])>len(ROLES)):
        raise ValueError("invalid PBR factors")
    roles=[]
    for slot in p["slots"]:
        if (not isinstance(slot,dict) or set(slot)!={"role","texcoord","sampler"} or
            slot["role"] not in ROLES or type(slot["texcoord"])!=int or not 0<=slot["texcoord"]<=7):
            raise ValueError("invalid PBR texture slot")
        s=slot["sampler"]
        if (not isinstance(s,dict) or set(s)!={"wrap_s","wrap_t","mag","min"} or
            type(s["wrap_s"])!=int or s["wrap_s"] not in WRAP or type(s["wrap_t"])!=int or
            s["wrap_t"] not in WRAP or (s["mag"] is not None and type(s["mag"])!=int) or
            (s["min"] is not None and type(s["min"])!=int) or s["mag"] not in MAG or s["min"] not in MIN):
            raise ValueError("invalid PBR sampler")
        roles.append(slot["role"])
    if roles!=[r for r in ROLES if r in roles]:raise ValueError("PBR slots must be unique and in role order")
    return p


def check_edges(node,specs):
    p=node["params"]
    if len(node["inputs"])!=len(p["slots"]) or any(specs[k]["kind"]!="texture" for k in node["inputs"]):
        raise ValueError("PBR material slots must bind texture nodes")


def validate_bytes(path,p):
    """Check the declared media signature; blob storage verifies hash/size."""
    texture(p)
    with open(path,"rb") as f:head=f.read(12)
    if (p["mime"]=="image/png" and not head.startswith(b"\x89PNG\r\n\x1a\n")) or (
        p["mime"]=="image/jpeg" and not head.startswith(b"\xff\xd8\xff")):
        raise ValueError("texture MIME signature mismatch")


def _linear(a):
    return np.where(a<=.04045,a/12.92,((a+.055)/1.055)**2.4)


def _index(i,n,wrap):
    if wrap==33071:return min(n-1,max(0,i))
    if wrap==10497:return i%n
    j=i%(2*n)
    return j if j<n else 2*n-1-j


def _sample_level(a,uv,s,linear):
    def bounded(u,wrap):
        u=float(u)
        return min(1.,max(0.,u)) if wrap==33071 else u%(1. if wrap==10497 else 2.)
    h,w=a.shape[:2]
    x=bounded(uv[0],s["wrap_s"])*w-.5;y=bounded(uv[1],s["wrap_t"])*h-.5
    def at(i,j):return a[_index(j,h,s["wrap_t"]),_index(i,w,s["wrap_s"])]
    if not linear:return at(math.floor(x+.5),math.floor(y+.5))
    i,j=math.floor(x),math.floor(y);u,v=x-i,y-j
    return ((1-u)*(1-v)*at(i,j)+u*(1-v)*at(i+1,j)+
            (1-u)*v*at(i,j+1)+u*v*at(i+1,j+1))


def _mip(a):
    h,w=a.shape[:2]
    # Edge extension makes odd sizes deterministic.
    p=np.pad(a,((0,h%2),(0,w%2),(0,0)),mode="edge")
    return (p[0::2,0::2]+p[1::2,0::2]+p[0::2,1::2]+p[1::2,1::2])*.25


def sample_texture_batch(path,desc,uvs,sampler,*,srgb=False,lod=0.):
    try:from PIL import Image
    except ImportError as exc:raise RuntimeError("texture sampling requires Pillow") from exc
    validate_bytes(path,desc)
    if (not isinstance(uvs,(list,tuple,np.ndarray)) or not 1<=len(uvs)<=100_000 or
        any(not isinstance(uv,(list,tuple,np.ndarray)) or len(uv)!=2 or
            any(not _num(float(x)) for x in uv) for uv in uvs) or not _num(lod,0,32)):
        raise ValueError("invalid texture coordinates or LOD")
    with Image.open(path) as image:
        if image.width*image.height>16_777_216:raise ValueError("texture exceeds pixel budget")
        a=np.asarray(image.convert("RGBA"),dtype=np.float32)/255.
    if srgb:a[...,:3]=_linear(a[...,:3])
    if lod<=0:
        return [_sample_level(a,uv,sampler,sampler["mag"]!=9728) for uv in uvs]
    mode=sampler["min"]
    if mode in (None,9728,9729):
        return [_sample_level(a,uv,sampler,mode!=9728) for uv in uvs]
    linear=mode in (9985,9987);blend=mode in (9986,9987)
    levels=[a]
    while max(levels[-1].shape[:2])>1 and len(levels)<=math.ceil(lod):
        levels.append(_mip(levels[-1]))
    level=min(float(len(levels)-1),lod)
    if not blend:
        return [_sample_level(levels[int(math.floor(level+.5))],uv,sampler,linear) for uv in uvs]
    low=int(math.floor(level));high=min(low+1,len(levels)-1);f=level-low
    return [(1-f)*_sample_level(levels[low],uv,sampler,linear)+
            f*_sample_level(levels[high],uv,sampler,linear) for uv in uvs]


def sample_texture(path,desc,uv,sampler,*,srgb=False,lod=0.):
    return sample_texture_batch(path,desc,[uv],sampler,srgb=srgb,lod=lod)[0]


def evaluate(graph,node,uv_sets,blobs,*,lod=0.,vertex_color=None):
    n=graph.nodes[node]
    if n.kind!="pbr_material":raise ValueError("expected PBR material")
    p=n.spec()["params"];samples={}
    for slot,tex in zip(p["slots"],n.inputs):
        if slot["texcoord"] not in uv_sets:raise ValueError("missing UV set for PBR slot")
        desc=graph.nodes[tex].spec()["params"]
        path=blobs.verify(desc["object"],desc["bytes"])
        role=slot["role"]
        samples[role]=sample_texture(path,desc,uv_sets[slot["texcoord"]],slot["sampler"],
                                    srgb=role in ("base_color","emissive"),lod=lod)
    return _channels(p,samples,vertex_color=vertex_color)


def _channels(p,samples,vertex_color=None):
    base=np.asarray(p["base_color"],float)*samples.get("base_color",np.ones(4))
    if vertex_color is not None:
        color=np.asarray(vertex_color,float)
        if color.shape not in ((3,),(4,)) or not np.isfinite(color).all() or np.any((color< -1e-9)|(color>1+1e-9)):
            raise ValueError("invalid vertex colour")
        color=np.clip(color,0,1)
        base*=np.r_[color,1.] if len(color)==3 else color
    mr=samples.get("metal_rough",np.ones(4))
    normal=np.array([0.,0.,1.])
    if "normal" in samples:
        normal=2*samples["normal"][:3]-1;normal[:2]*=p["normal_scale"]
        length=np.linalg.norm(normal)
        if not math.isfinite(length) or length<=1e-12:raise ValueError("degenerate tangent-space normal")
        normal/=length
    occ=samples.get("occlusion",np.ones(4))[0]
    emissive=np.asarray(p["emissive"])*samples.get("emissive",np.ones(4))[:3]
    alpha=1. if p["alpha_mode"]=="OPAQUE" else float(base[3])
    if p["alpha_mode"]=="MASK":alpha=float(alpha>=p["alpha_cutoff"])
    return {"base_color_linear":base[:3].tolist(),"alpha":alpha,
            "metallic":float(p["metallic"]*mr[2]),"roughness":float(p["roughness"]*mr[1]),
            "normal_tangent":normal.tolist(),"occlusion":float(1+p["occlusion_strength"]*(occ-1)),
            "emissive_linear":emissive.tolist(),"double_sided":p["double_sided"]}


def evaluate_many(graph,node,uv_sets,blobs,*,lod=0.):
    """Evaluate many UV sets while decoding each texture only once per slot."""
    n=graph.nodes[node]
    if n.kind!="pbr_material" or not isinstance(uv_sets,list) or not 1<=len(uv_sets)<=100_000:
        raise ValueError("invalid PBR batch")
    p=n.spec()["params"];samples=[{} for _ in uv_sets]
    for slot,tex in zip(p["slots"],n.inputs):
        if any(slot["texcoord"] not in uv for uv in uv_sets):raise ValueError("missing UV set for PBR slot")
        desc=graph.nodes[tex].spec()["params"];path=blobs.verify(desc["object"],desc["bytes"])
        role=slot["role"]
        values=sample_texture_batch(path,desc,[uv[slot["texcoord"]] for uv in uv_sets],slot["sampler"],
                                    srgb=role in ("base_color","emissive"),lod=lod)
        for row,value in zip(samples,values):row[role]=value
    return [_channels(p,s) for s in samples]
