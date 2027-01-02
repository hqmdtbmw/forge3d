"""Derived, hash-bound BVH for paged semantic meshes.

The mesh descriptor remains authoritative. An index is trusted only after
full deterministic verification or a verified refit from a trusted index.
This is a compiler query structure, not a renderer or collision solver.
"""
from __future__ import annotations

import math
import hashlib
from pathlib import Path
import sys
import numpy as np

from . import mesh_pages as mesh
from .merkle_arrays import JsonStore,Vector,ref

PROTOCOL="mesh-bvh/1"
PATH_PAGE=128
MAX_LEAF=128


def _implementation():
    root=Path(__file__).parent;h=hashlib.sha256()
    for name in ("mesh_spatial.py","mesh_pages.py","mesh_solid.py","merkle_arrays.py","scenegraph.py"):
        h.update(name.encode()+b"\0"+(root/name).read_text(encoding="utf-8").encode()+b"\0")
    h.update((np.__version__+":"+str(sys.version_info[:2])).encode())
    return h.hexdigest()


def _bounds(points):
    p=np.asarray(points,float).reshape(-1,3)
    if not np.isfinite(p).all() or not len(p):raise ValueError("invalid bounds")
    return [p.min(axis=0).tolist(),p.max(axis=0).tolist()]


def _union(a,b):
    return [np.minimum(a[0],b[0]).tolist(),np.maximum(a[1],b[1]).tolist()]


def _box(b):
    if (not isinstance(b,list) or len(b)!=2 or any(not isinstance(p,list) or len(p)!=3 for p in b)
        or not np.isfinite(np.asarray(b,float)).all() or any(x>y for x,y in zip(*b))):
        raise ValueError("invalid BVH bounds")
    return b


def _manifest(index,store):
    if (not isinstance(index,dict) or set(index)!={"storage","manifest"} or
        index["storage"]!=PROTOCOL):raise ValueError("invalid spatial index")
    ref(index["manifest"]);m=store.get(index["manifest"])
    if (not isinstance(m,dict) or set(m)!={"t","mesh","root","paths","leaf_size","implementation"} or
        m["t"]!=PROTOCOL or m["implementation"]!=_implementation() or
        type(m["leaf_size"])!=int or not 1<=m["leaf_size"]<=MAX_LEAF):
        raise ValueError("invalid spatial manifest")
    mesh.descriptor(m["mesh"]);ref(m["root"]);ref(m["paths"])
    return m


def _node(store,r):
    n=store.get(r)
    if not isinstance(n,dict) or n.get("t") not in ("mesh-bvh-leaf/1","mesh-bvh-branch/1"):
        raise ValueError("invalid BVH node")
    _box(n["bounds"])
    if n["t"]=="mesh-bvh-leaf/1":
        if (set(n)!={"t","bounds","faces"} or not isinstance(n["faces"],list) or
            not 1<=len(n["faces"])<=MAX_LEAF or
            any(type(i)!=int or i<0 for i in n["faces"]) or n["faces"]!=sorted(set(n["faces"]))):
            raise ValueError("invalid BVH leaf")
    else:
        if set(n)!={"t","bounds","left","right"}:raise ValueError("invalid BVH branch")
        ref(n["left"]);ref(n["right"])
    return n


def build(desc,blobs,*,leaf_size=32,persist=True):
    """Full deterministic build from a fully audited mesh."""
    if type(leaf_size)!=int or not 1<=leaf_size<=MAX_LEAF:raise ValueError("invalid leaf size")
    p=mesh.audit(desc,blobs)
    store=JsonStore(blobs,persist)
    vertices=np.asarray(p["vertices"],float);faces=np.asarray(p["triangles"],int)
    tri=vertices[faces];centers=tri.mean(axis=1)
    paths=[""]*len(faces)
    def rec(ids,path):
        if len(path)>64:raise ValueError("BVH depth exceeds budget")
        bounds=_bounds(tri[ids])
        if len(ids)<=leaf_size:
            ordered=sorted(int(i) for i in ids)
            for i in ordered:paths[i]=path
            return store.put({"t":"mesh-bvh-leaf/1","bounds":bounds,"faces":ordered})
        axis=int(np.argmax(np.ptp(centers[ids],axis=0)))
        ordered=sorted((int(i) for i in ids),key=lambda i:(centers[i,axis],i))
        mid=len(ordered)//2
        left=rec(ordered[:mid],path+"0");right=rec(ordered[mid:],path+"1")
        return store.put({"t":"mesh-bvh-branch/1","bounds":bounds,"left":left,"right":right})
    root=rec(list(range(len(faces))),"")
    def pages():
        for start in range(0,len(paths),PATH_PAGE):
            yield store.put({"t":"mesh-bvh-paths/1","start":start,"paths":paths[start:start+PATH_PAGE]})
    mapping=Vector(store,(len(paths)+PATH_PAGE-1)//PATH_PAGE).build(pages())
    r=store.put({"t":PROTOCOL,"mesh":desc,"root":root,"paths":mapping,"leaf_size":leaf_size,
                 "implementation":_implementation()})
    return {"storage":PROTOCOL,"manifest":r}


class Index:
    def __init__(self,index,desc,blobs):
        self.store=JsonStore(blobs)
        self.m=_manifest(index,self.store)
        if self.m["mesh"]!=desc:raise ValueError("stale BVH for a different mesh revision")
        self.mesh=mesh.Reader(desc,blobs)
        self.paths=Vector(self.store,(desc["triangles"]+PATH_PAGE-1)//PATH_PAGE)
        self.nodes={};self.pages={}

    @classmethod
    def for_node(cls,index,graph,node,blobs):
        n=graph.nodes[node]
        if n.kind!="paged_mesh":raise ValueError("expected canonical paged mesh")
        return cls(index,n.spec()["params"]["descriptor"],blobs)

    def node(self,r):
        if r["object"] not in self.nodes:self.nodes[r["object"]]=_node(self.store,r)
        return self.nodes[r["object"]]

    def path(self,i):
        if type(i)!=int or not 0<=i<self.mesh.f:raise ValueError("face outside BVH")
        page=i//PATH_PAGE
        if page not in self.pages:
            n=self.store.get(self.paths.get(self.m["paths"],page))
            if (not isinstance(n,dict) or set(n)!={"t","start","paths"} or n["t"]!="mesh-bvh-paths/1"
                or n["start"]!=page*PATH_PAGE or len(n["paths"])!=min(PATH_PAGE,self.mesh.f-page*PATH_PAGE)
                or any(not isinstance(s,str) or len(s)>64 or set(s)-{"0","1"} for s in n["paths"])):
                raise ValueError("invalid BVH path page")
            self.pages[page]=n["paths"]
        return self.pages[page][i%PATH_PAGE]

    def triangle(self,i):
        f=self.mesh.face(i)
        return f["id"],np.asarray([self.mesh.vertex(v)["point"] for v in f["vertices"]],float)

    def ray(self,origin,direction,*,max_distance=math.inf,stats=None):
        o=np.asarray(origin,float);d=np.asarray(direction,float)
        if (o.shape!=(3,) or d.shape!=(3,) or not np.isfinite(o).all() or not np.isfinite(d).all()
            or not np.any(d) or type(max_distance) not in (int,float)
            or math.isnan(max_distance) or max_distance<0):
            raise ValueError("invalid ray")
        if stats is not None:
            if not isinstance(stats,dict):raise ValueError("invalid ray stats")
            stats.update(nodes_visited=0,faces_tested=0)
        d=d/np.max(np.abs(d));d=d/np.linalg.norm(d)
        best=None;limit=float(max_distance);todo=[self.m["root"]]
        while todo:
            n=self.node(todo.pop())
            if stats is not None:stats["nodes_visited"]+=1
            if not _slab(o,d,n["bounds"],limit):continue
            if n["t"]=="mesh-bvh-branch/1":
                todo.extend((n["right"],n["left"]));continue
            for i in n["faces"]:
                if stats is not None:stats["faces_tested"]+=1
                if i>=self.mesh.f:raise ValueError("BVH face outside mesh")
                fid,tri=self.triangle(i);hit=_intersect(o,d,tri)
                if hit is None:continue
                t,u,v=hit
                if t>limit+1e-10:continue
                if best is None or t<limit-1e-10 or (abs(t-limit)<=1e-10 and i<best["face_index"]):
                    normal=np.cross(tri[1]-tri[0],tri[2]-tri[0]);normal/=np.linalg.norm(normal)
                    best={"face_index":i,"face_id":fid,"distance_m":t,
                          "barycentric":[1-u-v,u,v],"normal":normal.tolist()}
                    limit=t
        return best


def _slab(o,d,b,limit):
    lo,hi=b;t0=0.;t1=limit
    for k in range(3):
        if d[k]==0:
            if o[k]<lo[k] or o[k]>hi[k]:return False
        else:
            x,y=(lo[k]-o[k])/d[k],(hi[k]-o[k])/d[k]
            if x>y:x,y=y,x
            t0=max(t0,x);t1=min(t1,y)
            if t0>t1:return False
    return True


def _intersect(o,d,tri):
    a,b,c=tri;e1=b-a;e2=c-a;h=np.cross(d,e2);det=float(e1@h)
    if abs(det)<=1e-14*float(np.linalg.norm(e1)*np.linalg.norm(e2)):return None
    s=o-a;u=float(s@h)/det
    if u< -1e-10 or u>1+1e-10:return None
    q=np.cross(s,e1);v=float(d@q)/det
    if v< -1e-10 or u+v>1+1e-10:return None
    t=float(e2@q)/det
    if t<0:return None
    return t,u,v


def audit_index(index,desc,blobs):
    """Full independent bounds/coverage/path audit, including refitted trees."""
    idx=Index(index,desc,blobs);seen=set();faces=set()
    def walk(r,path):
        if len(path)>64 or r["object"] in seen:raise ValueError("duplicate or deep BVH node")
        seen.add(r["object"]);n=idx.node(r)
        if n["t"]=="mesh-bvh-leaf/1":
            if len(n["faces"])>idx.m["leaf_size"]:raise ValueError("oversized BVH leaf")
            points=[]
            for i in n["faces"]:
                if i>=desc["triangles"] or i in faces or idx.path(i)!=path:
                    raise ValueError("BVH face coverage or path mismatch")
                faces.add(i);points.extend(idx.triangle(i)[1])
            expected=_bounds(points)
        else:
            expected=_union(walk(n["left"],path+"0"),walk(n["right"],path+"1"))
        if expected!=n["bounds"]:raise ValueError("BVH bounds do not enclose exact source")
        return expected
    walk(idx.m["root"],"")
    if faces!=set(range(desc["triangles"])):raise ValueError("missing BVH faces")
    for r,_ in idx.paths.nodes(idx.m["paths"]):idx.store.get(r)
    return {"verified":True,"nodes":len(seen),"faces":len(faces)}


def verify_index(index,desc,blobs):
    """Verify an initial build against the canonical deterministic split."""
    m=_manifest(index,JsonStore(blobs))
    if m["mesh"]!=desc:raise ValueError("BVH mesh binding mismatch")
    expected=build(desc,blobs,leaf_size=m["leaf_size"],persist=False)
    if expected!=index:raise ValueError("BVH differs from full deterministic rebuild")
    return audit_index(index,desc,blobs)


def refit(index,old_desc,new_desc,blobs,*,persist=True):
    """Refit only leaves containing changed faces; preserve the split topology."""
    idx=Index(index,old_desc,blobs)
    _,_,changes=mesh.delta(old_desc,new_desc,blobs)
    new=mesh.Reader(new_desc,blobs)
    touched=set()
    for c in changes:touched.update(new.vertex(c["index"])["faces"])
    paths={idx.path(i) for i in touched}
    if not paths:raise ValueError("empty BVH refit")
    store=JsonStore(blobs,persist)
    def face_bounds(ids):
        pts=[]
        for i in ids:
            f=new.face(i)
            pts.extend(new.vertex(v)["point"] for v in f["vertices"])
        return _bounds(pts)
    def rec(r,subset,prefix):
        n=idx.node(r)
        if n["t"]=="mesh-bvh-leaf/1":
            if subset!={prefix}:raise ValueError("BVH path does not reach leaf")
            return store.put(dict(n,bounds=face_bounds(n["faces"])))
        left={p for p in subset if p.startswith(prefix+"0")}
        right={p for p in subset if p.startswith(prefix+"1")}
        if left|right!=subset:raise ValueError("invalid BVH path")
        a=rec(n["left"],left,prefix+"0") if left else n["left"]
        b=rec(n["right"],right,prefix+"1") if right else n["right"]
        bounds=_union(idx.node(a)["bounds"] if a==n["left"] else store.get(a)["bounds"],
                      idx.node(b)["bounds"] if b==n["right"] else store.get(b)["bounds"])
        return store.put({"t":"mesh-bvh-branch/1","bounds":bounds,"left":a,"right":b})
    root=rec(idx.m["root"],paths,"")
    r=store.put(dict(idx.m,mesh=new_desc,root=root))
    return {"storage":PROTOCOL,"manifest":r}


def verify_refit(old_index,old_desc,new_desc,new_index,blobs):
    expected=refit(old_index,old_desc,new_desc,blobs,persist=False)
    if expected!=new_index:raise ValueError("BVH refit differs from independent replay")
    old=Index(old_index,old_desc,blobs);new=Index(new_index,new_desc,blobs)
    changed={new_index["manifest"]["object"]:new_index["manifest"]["bytes"]}
    def changed_nodes(a,b,depth=0):
        if a==b:return
        if depth>64:raise ValueError("refit depth exceeds budget")
        na,nb=old.node(a),new.node(b)
        changed[b["object"]]=b["bytes"]
        if na["t"]!=nb["t"]:raise ValueError("refit changed tree shape")
        if na["t"]=="mesh-bvh-leaf/1":
            if na["faces"]!=nb["faces"]:raise ValueError("refit changed face membership")
        else:
            changed_nodes(na["left"],nb["left"],depth+1)
            changed_nodes(na["right"],nb["right"],depth+1)
    changed_nodes(old.m["root"],new.m["root"])
    # Validate all new node paths without opening untouched subtrees.
    _,_,changes=mesh.delta(old_desc,new_desc,blobs)
    for c in changes:
        for f in new.mesh.vertex(c["index"])["faces"]:
            path=old.path(f);node=new.m["root"]
            for bit in path:
                n=new.node(node)
                if n["t"]!="mesh-bvh-branch/1":raise ValueError("short refit path")
                node=n["left" if bit=="0" else "right"]
            leaf=new.node(node)
            if leaf["t"]!="mesh-bvh-leaf/1" or f not in leaf["faces"]:
                raise ValueError("refit leaf mismatch")
    return {"verified":True,"changed_index_objects":len(changed),
            "changed_index_bytes":sum(changed.values()),
            "scope":"changed BVH paths against a trusted prior index"}
