"""Validated closed triangle meshes as editable CRR solids.

Vertex/face IDs are semantic, not inferred from current array positions. This
bounded reference kernel has no BVH or self-intersection certificate.
"""
from collections import defaultdict
import math
import re

import numpy as np

MAX_VERTICES=100_000
MAX_TRIANGLES=200_000
ID=re.compile(r"[A-Za-z][A-Za-z0-9_.:/-]{0,127}\Z")


def _finite(x):
    try:return type(x) in (int,float) and math.isfinite(x)
    except OverflowError:return False


def validate(params, *, closed=True):
    required={"vertices","triangles","vertex_ids","face_ids"}
    if (not isinstance(params,dict) or not required<=set(params) or
        set(params)-required-{"provenance","streams"}):
        raise ValueError("invalid mesh fields")
    if "provenance" in params:
        p=params["provenance"]
        if (not isinstance(p,dict) or not isinstance(p.get("bundle_hash"),str) or
            len(p["bundle_hash"])!=64 or any(c not in "0123456789abcdef" for c in p["bundle_hash"])):
            raise ValueError("invalid mesh provenance")
        if p.get("protocol")=="forge.rgbd-fusion-provenance/1":
            if set(p)!={"protocol","bundle_hash","bytes"} or type(p["bytes"])!=int or not 1<=p["bytes"]<=1024*1024:
                raise ValueError("invalid RGB-D mesh provenance")
        elif set(p)!={"protocol","bundle_hash"} or p.get("protocol")!="forge.image-seed-provenance/1":
            raise ValueError("invalid mesh provenance")
    vertices,faces=params["vertices"],params["triangles"]
    vids,fids=params["vertex_ids"],params["face_ids"]
    if (not isinstance(vertices,list) or not (4 if closed else 3)<=len(vertices)<=MAX_VERTICES or
        not isinstance(faces,list) or not (4 if closed else 1)<=len(faces)<=MAX_TRIANGLES or
        not isinstance(vids,list) or len(vids)!=len(vertices) or
        not isinstance(fids,list) or len(fids)!=len(faces)):
        raise ValueError("mesh exceeds budget or lacks identities")
    if "streams" in params:
        from .mesh_streams import validate_bindings
        validate_bindings(params["streams"],len(vertices))
    for ids in (vids,fids):
        if any(not isinstance(x,str) or not ID.fullmatch(x) for x in ids) or len(set(ids))!=len(ids):
            raise ValueError("invalid or duplicate mesh identity")
    for v in vertices:
        if (not isinstance(v,list) or len(v)!=3 or any(not _finite(x) for x in v)):
            raise ValueError("invalid mesh vertex")
    edges=defaultdict(list);used=set();seen=set();incident=defaultdict(set)
    for i,f in enumerate(faces):
        if (not isinstance(f,list) or len(f)!=3 or any(type(x) is not int or
                not 0<=x<len(vertices) for x in f) or len(set(f))!=3):
            raise ValueError("invalid mesh triangle")
        key=tuple(sorted(f))
        if key in seen:raise ValueError("duplicate mesh triangle")
        seen.add(key);used.update(f)
        for vertex in f:incident[vertex].add(i)
        for a,b in zip(f,f[1:]+f[:1]):
            edges[min(a,b),max(a,b)].append((i,a,b))
    if len(used)!=len(vertices):raise ValueError("unreferenced mesh vertices")
    adjacency=[[] for _ in faces]
    for pair in edges.values():
        if len(pair)==1 and not closed:continue
        if len(pair)!=2 or pair[0][1:]!=pair[1][1:][::-1]:
            raise ValueError("mesh must be closed and consistently oriented" if closed else
                             "surface must be manifold and consistently oriented")
        a,b=pair[0][0],pair[1][0]
        adjacency[a].append(b);adjacency[b].append(a)
    # Two closed surfaces touching only at a vertex are not a manifold.
    for vertex,around in incident.items():
        reached={next(iter(around))};todo=list(reached)
        while todo:
            face=todo.pop()
            for other in adjacency[face]:
                if other in around and other not in reached:
                    reached.add(other);todo.append(other)
        if reached!=around:raise ValueError("non-manifold mesh vertex")
    v=np.asarray(vertices,dtype=np.float64);f=np.asarray(faces,dtype=np.int64)
    tri=v[f];cross=np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0])
    if not np.isfinite(cross).all() or np.any(np.linalg.norm(cross,axis=1)<=1e-15):
        raise ValueError("degenerate mesh triangle")
    visited=set()
    for i in range(len(faces)):
        if i in visited:continue
        stack=[i];component=[];visited.add(i)
        while stack:
            j=stack.pop();component.append(j)
            for k in adjacency[j]:
                if k not in visited:visited.add(k);stack.append(k)
        if not closed:continue
        t=tri[component]
        # Translate to a local origin to reduce cancellation for large offsets.
        t=t-t[0,0]
        volume=float(np.einsum("ij,ij->i",t[:,0],np.cross(t[:,1],t[:,2])).sum()/6)
        if not math.isfinite(volume) or volume<=1e-18:
            raise ValueError("mesh component must have positive outward volume")
    return v,f


def compile_mesh(params, *, closed=True):
    from .crr import Boundary, Solid
    v,f=validate(params,closed=closed)
    tri=v[f];a=tri[:,0];e1=tri[:,1]-a;e2=tri[:,2]-a
    normals=np.cross(e1,e2)
    normals/=np.linalg.norm(normals,axis=1)[:,None]
    def query(origin,direction):
        o=np.asarray(origin,float);d=np.asarray(direction,float)
        h=np.cross(np.broadcast_to(d,e2.shape),e2)
        det=np.einsum("ij,ij->i",e1,h)
        valid=np.abs(det)>1e-18
        inv=np.divide(1.,det,out=np.zeros_like(det),where=valid)
        s=o-a;u=inv*np.einsum("ij,ij->i",s,h)
        q=np.cross(s,e1);w=inv*(q@d)
        t=inv*np.einsum("ij,ij->i",e2,q)
        hit=valid & (u>=-1e-10) & (w>=-1e-10) & (u+w<=1+1e-10)
        indices=np.flatnonzero(hit)
        indices=indices[np.argsort(t[indices],kind="stable")]
        out=[];i=0
        while i<len(indices):
            j=i+1;first=t[indices[i]]
            while j<len(indices) and abs(t[indices[j]]-first)<=1e-9*max(1.,abs(first)):j+=1
            group=indices[i:j]
            facing=normals[group]@d
            pos=np.any(facing>1e-10*np.linalg.norm(d))
            neg=np.any(facing< -1e-10*np.linalg.norm(d))
            # Coincident opposite-facing hits are tangencies, not crossings.
            if pos!=neg:
                k=int(group[np.argmax(np.abs(facing))])
                out.append(Boundary(float(t[k]),tuple(float(x) for x in normals[k])))
            i=j
        return tuple(out)
    return Solid(query)
