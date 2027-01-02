"""Persistent indexed triangle meshes: bounded, replayable vertex dissection.

A full import/audit validates topology. Edits change only vertex pages and
Merkle paths, and check incident faces. Unchanged subtrees are trusted only
relative to a previously audited root. This is not a self-intersection,
continuous deformation, volume or physical-realism certificate.
"""
from __future__ import annotations

import math
import numpy as np

from .merkle_arrays import JsonStore, Vector, ref
from .scenegraph import digest
from .mesh_solid import validate as validate_mesh

PROTOCOL="mesh-pages/1"
MAX_PAGE=256
MAX_VALENCE=256
MAX_EDITS=4096


class PagedGeometry:
    def hit(self,*args,**kwargs):
        raise ValueError("paged mesh requires an explicit verified projection before rendering")


def descriptor(d):
    from .mesh_solid import MAX_VERTICES,MAX_TRIANGLES
    if (not isinstance(d,dict) or set(d)!={"storage","manifest","vertices","triangles","closed"} or
        d["storage"]!=PROTOCOL or type(d["vertices"])!=int or not 3<=d["vertices"]<=MAX_VERTICES or
        type(d["triangles"])!=int or not 1<=d["triangles"]<=MAX_TRIANGLES or type(d["closed"])!=bool):
        raise ValueError("invalid paged mesh descriptor")
    ref(d["manifest"])
    return d


def _manifest(d,store):
    descriptor(d)
    m=store.get(d["manifest"])
    keys={"t","vertices","triangles","closed","page_size","origin_hash","provenance",
          "vertex_root","origin_vertex_root","face_root","volume_origin","volume6"}
    if (not isinstance(m,dict) or set(m)!=keys or m["t"]!=PROTOCOL or
        type(m["vertices"])!=int or type(m["triangles"])!=int or type(m["closed"])!=bool or
        any(m[k]!=d[k] for k in ("vertices","triangles","closed")) or
        type(m["page_size"])!=int or not 1<=m["page_size"]<=MAX_PAGE or
        not isinstance(m["origin_hash"],str) or len(m["origin_hash"])!=64 or
        any(c not in "0123456789abcdef" for c in m["origin_hash"])):
        raise ValueError("invalid mesh manifest")
    for k in ("vertex_root","origin_vertex_root","face_root"):ref(m[k])
    _point(m["volume_origin"])
    if ((m["closed"] and (type(m["volume6"]) not in (int,float) or
         not math.isfinite(m["volume6"]) or m["volume6"]<=6e-18)) or
        (not m["closed"] and m["volume6"] is not None)):
        raise ValueError("invalid mesh volume summary")
    return m


def _point(v):
    def finite(x):
        try:return type(x) in (int,float) and math.isfinite(x)
        except OverflowError:return False
    if not isinstance(v,list) or len(v)!=3 or not all(finite(x) for x in v):
        raise ValueError("invalid mesh position")
    return v


def _id(v):
    from .mesh_solid import ID
    if not isinstance(v,str) or not ID.fullmatch(v):raise ValueError("invalid mesh identity")
    return v


def create(params,blobs,*,closed=True,page_size=128):
    """Full, audited import. Preserve exact IDs, coordinates and source provenance."""
    if "streams" in params:
        raise ValueError("paged mesh migration must preserve vertex streams; unsupported")
    if type(closed)!=bool or type(page_size)!=int or not 1<=page_size<=MAX_PAGE:
        raise ValueError("invalid mesh paging configuration")
    validate_mesh(params,closed=closed)
    vertices=params["vertices"];faces=params["triangles"]
    adjacency=[[] for _ in vertices]
    for i,face in enumerate(faces):
        for v in face:adjacency[v].append(i)
    if any(len(a)>MAX_VALENCE for a in adjacency):
        raise ValueError("mesh valence exceeds paging budget")
    if closed:_connected(adjacency,faces)
    origin=list(vertices[0])
    volume=_volume6(vertices,faces,origin) if closed else None
    store=JsonStore(blobs,True)
    def vertex_pages():
        for start in range(0,len(vertices),page_size):
            end=min(start+page_size,len(vertices))
            yield store.put({"t":"mesh-vertices/1","start":start,
                "rows":[{"id":params["vertex_ids"][i],"point":vertices[i],
                         "faces":adjacency[i]} for i in range(start,end)]})
    def face_pages():
        for start in range(0,len(faces),page_size):
            end=min(start+page_size,len(faces))
            yield store.put({"t":"mesh-faces/1","start":start,
                "rows":[{"id":params["face_ids"][i],"vertices":faces[i]}
                        for i in range(start,end)]})
    count=(len(vertices)+page_size-1)//page_size
    vr=Vector(store,count).build(vertex_pages())
    fr=Vector(store,(len(faces)+page_size-1)//page_size).build(face_pages())
    m={"t":PROTOCOL,"vertices":len(vertices),"triangles":len(faces),"closed":closed,
       "page_size":page_size,"origin_hash":digest(params),"provenance":params.get("provenance"),
       "vertex_root":vr,"origin_vertex_root":vr,"face_root":fr,
       "volume_origin":origin,"volume6":volume}
    r=store.put(m)
    return descriptor({"storage":PROTOCOL,"manifest":r,"vertices":len(vertices),
                       "triangles":len(faces),"closed":closed})


class Reader:
    def __init__(self,d,blobs,store=None):
        self.store=store or JsonStore(blobs)
        self.m=_manifest(d,self.store);self.n=self.m["vertices"];self.f=self.m["triangles"]
        self.size=self.m["page_size"]
        self.v=Vector(self.store,(self.n+self.size-1)//self.size)
        self.faces=Vector(self.store,(self.f+self.size-1)//self.size)
        self.cache={}

    def page(self,i,*,face=False,origin=False):
        count=self.f if face else self.n
        if type(i)!=int or not 0<=i<(count+self.size-1)//self.size:
            raise ValueError("mesh page outside bounds")
        root=self.m["face_root" if face else "origin_vertex_root" if origin else "vertex_root"]
        key=(face,root["object"],i)
        if key not in self.cache:
            r=(self.faces if face else self.v).get(root,i)
            p=self.store.get(r);start=i*self.size
            if (not isinstance(p,dict) or set(p)!={"t","start","rows"} or
                p["t"]!=("mesh-faces/1" if face else "mesh-vertices/1") or p["start"]!=start or
                not isinstance(p["rows"],list) or len(p["rows"])!=min(self.size,count-start)):
                raise ValueError("invalid mesh page")
            for row in p["rows"]:
                if face:
                    if (not isinstance(row,dict) or set(row)!={"id","vertices"} or
                        not isinstance(row["vertices"],list) or len(row["vertices"])!=3 or
                        any(type(v)!=int or not 0<=v<self.n for v in row["vertices"]) or
                        len(set(row["vertices"]))!=3):raise ValueError("invalid face row")
                else:
                    if (not isinstance(row,dict) or set(row)!={"id","point","faces"} or
                        not isinstance(row["faces"],list) or not 1<=len(row["faces"])<=MAX_VALENCE or
                        any(type(v)!=int or not 0<=v<self.f for v in row["faces"]) or
                        row["faces"]!=sorted(set(row["faces"]))):
                        raise ValueError("invalid vertex row")
                    _point(row["point"])
                _id(row["id"])
            self.cache[key]=(r,p)
        return self.cache[key]

    def vertex(self,i,*,origin=False):
        if type(i)!=int or not 0<=i<self.n:raise ValueError("vertex outside mesh")
        return self.page(i//self.size,origin=origin)[1]["rows"][i%self.size]

    def face(self,i):
        if type(i)!=int or not 0<=i<self.f:raise ValueError("face outside mesh")
        return self.page(i//self.size,face=True)[1]["rows"][i%self.size]


def _normal(a,b,c):
    n=np.cross(np.asarray(b)-a,np.asarray(c)-a)
    length=float(np.linalg.norm(n))
    if not math.isfinite(length) or length<=1e-15:raise ValueError("degenerate incident face")
    return n/length


def _connected(adjacency,faces):
    seen={0};todo=[0]
    while todo:
        v=todo.pop()
        for f in adjacency[v]:
            for other in faces[f]:
                if other not in seen:seen.add(other);todo.append(other)
    if len(seen)!=len(adjacency):
        raise ValueError("paged closed mesh requires one connected component")


def _tet6(a,b,c,origin):
    a,b,c=(np.asarray(p,float)-origin for p in (a,b,c))
    value=float(a@np.cross(b,c))
    if not math.isfinite(value):raise ValueError("non-finite mesh volume")
    return value


def _volume6(vertices,faces,origin):
    origin=np.asarray(origin,float)
    return math.fsum(_tet6(*(vertices[i] for i in face),origin) for face in faces)


def edit(d,changes,blobs,*,persist=False):
    """Copy touched pages; reject changes that collapse or reverse incident faces."""
    if not isinstance(changes,list) or not 1<=len(changes)<=MAX_EDITS:
        raise ValueError("bounded nonempty vertex changes required")
    store=JsonStore(blobs,persist);r=Reader(d,blobs,store)
    points={};affected=set();pages={}
    for c in changes:
        if not isinstance(c,dict) or set(c)!={"index","id","point"}:
            raise ValueError("invalid vertex edit")
        i=c["index"];_point(c["point"])
        if type(i)!=int or not 0<=i<r.n or i in points:raise ValueError("duplicate or invalid vertex")
        old=r.vertex(i)
        if old["id"]!=c["id"]:raise ValueError("vertex identity mismatch")
        if old["point"]==c["point"]:raise ValueError("vertex edit has no effect")
        points[i]=list(c["point"]);affected.update(old["faces"])
        page=i//r.size
        if page not in pages:
            import copy
            pages[page]=copy.deepcopy(r.page(page)[1])
        pages[page]["rows"][i%r.size]["point"]=list(c["point"])
    volume_deltas=[]
    origin=np.asarray(r.m["volume_origin"],float)
    for i in sorted(affected):
        face=r.face(i)["vertices"]
        if not any(v in points for v in face):raise ValueError("invalid incidence index")
        old=[np.asarray(r.vertex(v)["point"],float) for v in face]
        new=[np.asarray(points.get(v,r.vertex(v)["point"]),float) for v in face]
        if float(_normal(*old)@_normal(*new))<=0:
            raise ValueError("incident face reverses orientation")
        if r.m["closed"]:
            volume_deltas.append(_tet6(*new,origin)-_tet6(*old,origin))
    volume=(math.fsum([r.m["volume6"],*volume_deltas]) if r.m["closed"] else None)
    if volume is not None and (not math.isfinite(volume) or volume<=6e-18):
        raise ValueError("closed mesh loses positive signed volume")
    updates={i:store.put(p) for i,p in sorted(pages.items())}
    root=r.v.replace(r.m["vertex_root"],updates)
    manifest=store.put(dict(r.m,vertex_root=root,volume6=volume))
    return dict(d,manifest=manifest)


def delta(old,new,blobs):
    """Re-derive the transition from trusted old data and verify new CAS paths."""
    store=JsonStore(blobs);a=Reader(old,blobs,store);b=Reader(new,blobs,store)
    if any(old[k]!=new[k] for k in ("storage","vertices","triangles","closed")) or any(
        a.m[k]!=b.m[k] for k in a.m if k not in ("vertex_root","volume6")):
        raise ValueError("mesh topology or origin changed")
    refs={new["manifest"]["object"]:new["manifest"]["bytes"]}
    for item in a.v.changed_nodes(a.m["vertex_root"],b.m["vertex_root"]):
        store.get(item);refs[item["object"]]=item["bytes"]
    changes=[];pages=[]
    for i,oldref,newref in a.v.diff(a.m["vertex_root"],b.m["vertex_root"]):
        pa=a.page(i)[1];pb=b.page(i)[1]
        refs[newref["object"]]=newref["bytes"]
        refs[newref["object"]]=newref["bytes"];pages.append(i)
        for j,(x,y) in enumerate(zip(pa["rows"],pb["rows"])):
            if x["id"]!=y["id"] or x["faces"]!=y["faces"]:
                raise ValueError("vertex identity or incidence changed")
            if x["point"]!=y["point"]:
                changes.append({"index":i*a.size+j,"id":x["id"],"point":y["point"]})
    if not changes:raise ValueError("empty mesh delta")
    # Recompute the expected content-addressed root, not a claimed diff.
    if edit(old,changes,blobs,persist=False)!=new:
        raise ValueError("mesh delta differs from replay")
    return refs,pages,changes


def audit(d,blobs):
    """Full audit and materialization; intentionally O(vertices + triangles)."""
    r=Reader(d,blobs)
    vertices=[r.vertex(i) for i in range(r.n)]
    initial=[r.vertex(i,origin=True) for i in range(r.n)]
    faces=[r.face(i) for i in range(r.f)]
    adjacency=[[] for _ in vertices]
    for i,f in enumerate(faces):
        for v in f["vertices"]:adjacency[v].append(i)
    if any(v["faces"]!=adjacency[i] or initial[i]["id"]!=v["id"] or
           initial[i]["faces"]!=v["faces"] for i,v in enumerate(vertices)):
        raise ValueError("mesh adjacency or origin identity mismatch")
    def params(rows):
        p={"vertices":[x["point"] for x in rows],"vertex_ids":[x["id"] for x in rows],
           "triangles":[x["vertices"] for x in faces],"face_ids":[x["id"] for x in faces]}
        if r.m["provenance"] is not None:p["provenance"]=r.m["provenance"]
        return p
    original=params(initial);current=params(vertices)
    if digest(original)!=r.m["origin_hash"]:raise ValueError("mesh origin hash mismatch")
    validate_mesh(original,closed=d["closed"]);validate_mesh(current,closed=d["closed"])
    if d["closed"]:
        _connected(adjacency,current["triangles"])
        if r.m["volume_origin"]!=original["vertices"][0]:
            raise ValueError("mesh volume origin mismatch")
        actual=_volume6(current["vertices"],current["triangles"],r.m["volume_origin"])
        if not math.isclose(actual,r.m["volume6"],rel_tol=1e-10,abs_tol=1e-18):
            raise ValueError("mesh signed volume summary mismatch")
    return current


def visit(d,blobs):
    """All JSON CAS objects, for full archive/audit only."""
    store=JsonStore(blobs);m=_manifest(d,store)
    audit(d,blobs)
    yield d["manifest"]
    nv=(m["vertices"]+m["page_size"]-1)//m["page_size"]
    nf=(m["triangles"]+m["page_size"]-1)//m["page_size"]
    seen=set()
    for root,count in ((m["vertex_root"],nv),(m["origin_vertex_root"],nv),(m["face_root"],nf)):
        v=Vector(store,count)
        for obj,_ in v.nodes(root):
            if obj["object"] not in seen:
                # Verify leaf payloads too, not just the index references.
                store.get(obj);seen.add(obj["object"]);yield obj


def project_graph(graph,blobs):
    """Explicit full materialization for renderers without paged geometry."""
    from .scenegraph import compile_graph
    from .scenegraph_edits import graph_document
    doc=graph_document(graph)
    for n in doc["nodes"]:
        if n["kind"]=="paged_mesh":
            d=n["params"]["descriptor"]
            n["kind"]="mesh" if d["closed"] else "surface"
            n["params"]=audit(d,blobs)
    return compile_graph(doc)


def wire(d,node,revision,indices,blobs):
    """A bounded revision-bound wire: selected vertices and their incident faces."""
    if (not isinstance(indices,list) or not 1<=len(indices)<=1024 or
        any(type(i)!=int for i in indices) or len(set(indices))!=len(indices)):
        raise ValueError("invalid paged wire selection")
    r=Reader(d,blobs)
    selected=[];faces=set()
    for i in sorted(indices):
        v=r.vertex(i);selected.append({"index":i,"id":v["id"],"point":v["point"]})
        faces.update(v["faces"])
    if len(faces)>8192:raise ValueError("paged wire face budget exceeded")
    out=[]
    for i in sorted(faces):
        f=r.face(i)
        out.append({"index":i,"id":f["id"],"vertices":[
            {"index":v,"id":r.vertex(v)["id"],"point":r.vertex(v)["point"]} for v in f["vertices"]]})
    return {"t":"paged-mesh-wire/1","revision":revision,"node":node,"descriptor":d,
            "vertices":selected,"faces":out}


def commit(graph,node,changes,blobs,*,expected_source_hash):
    """Atomic kernel receipt plus persisted immutable changed pages."""
    from .kernel_transactions import commit as kernel_commit
    if graph.source_hash!=expected_source_hash:raise ValueError("stale mesh source")
    n=graph.nodes[node]
    if n.kind!="paged_mesh":raise ValueError("expected paged mesh node")
    old=n.spec()["params"]["descriptor"];new=edit(old,changes,blobs,persist=True)
    result=kernel_commit(graph,[{"op":"set","node":node,"path":["params","descriptor"],"value":new}],
                         expected_source_hash=expected_source_hash)
    return result


def verify_commit(parent,child,node,changes,blobs):
    if parent.nodes[node].kind!="paged_mesh" or child.nodes[node].kind!="paged_mesh":
        raise ValueError("expected paged mesh")
    old=parent.nodes[node].spec()["params"]["descriptor"]
    new=child.nodes[node].spec()["params"]["descriptor"]
    expected=edit(old,changes,blobs,persist=False)
    if expected!=new:raise ValueError("mesh edit does not match declared changes")
    from .kernel_transactions import commit as kernel_commit
    replay=kernel_commit(parent,[{"op":"set","node":node,"path":["params","descriptor"],
                                  "value":expected}],expected_source_hash=parent.source_hash)
    if replay.graph.source_hash!=child.source_hash:
        raise ValueError("mesh commit changed unrelated graph state")
    refs,pages,actual=delta(old,new,blobs)
    return {"verified":True,"changed_pages":pages,"changed_vertices":len(actual),
            "new_objects":len(refs),"new_bytes":sum(refs.values()),
            "scope":"trusted parent, changed paths and incident faces; full audit separately"}
