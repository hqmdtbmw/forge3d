"""Editable 2D garment panels and seam correspondence to a separate surface.

This validates construction correspondence, not cloth simulation or fit.
"""
from collections import Counter
import math


def validate(p,where="pattern"):
    from .semantic_domains import fields,name,number,vec
    fields(p,{"units","tolerance_m","panels","seams"},where)
    if p["units"]!="metres" or not number(p["tolerance_m"]) or not 0<=p["tolerance_m"]<=.01:
        raise ValueError(f"{where}: invalid pattern units or tolerance")
    panels=p["panels"];seams=p["seams"]
    if not isinstance(panels,list) or not 1<=len(panels)<=256 or not isinstance(seams,list):
        raise ValueError(f"{where}: invalid panels or seams")
    lookup={};total=0
    for panel in panels:
        fields(panel,{"id","points","triangles","vertex_map"},where)
        name(panel["id"],where)
        if panel["id"] in lookup:raise ValueError("duplicate panel")
        pts=panel["points"]
        if not isinstance(pts,list) or len(pts)<3:raise ValueError("panel needs points")
        coords={}
        for q in pts:
            fields(q,{"id","xy"},where);name(q["id"],where);vec(q["xy"],2,where)
            if q["id"] in coords:raise ValueError("duplicate panel point")
            coords[q["id"]]=q["xy"]
        total+=len(coords)
        if total>100_000:raise ValueError("pattern exceeds point budget")
        mapping=panel["vertex_map"]
        if (not isinstance(mapping,dict) or set(mapping)!=set(coords)
                or any(not isinstance(v,str) for v in mapping.values())
                or len(set(mapping.values()))!=len(mapping)):
            raise ValueError("panel vertex map must be one-to-one")
        for v in mapping.values():name(v,where)
        tris=panel["triangles"];edges=Counter();seen=set();used=set()
        if not isinstance(tris,list) or not tris:raise ValueError("panel needs triangles")
        for f in tris:
            if (not isinstance(f,list) or len(f)!=3 or len(set(f))!=3 or
                    any(not isinstance(x,str) or x not in coords for x in f) or tuple(sorted(f)) in seen):
                raise ValueError("invalid panel triangle")
            seen.add(tuple(sorted(f)));used.update(f)
            a,b,c=(coords[x] for x in f)
            area=(b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
            if abs(area)<=1e-14:raise ValueError("degenerate panel triangle")
            for a,b in zip(f,f[1:]+f[:1]):edges[tuple(sorted((a,b)))]+=1
        if used!=set(coords) or any(n>2 for n in edges.values()):
            raise ValueError("invalid panel topology")
        lookup[panel["id"]]=(coords,mapping,edges,seen)
    seam_ids=set();used_edges=set()
    for seam in seams:
        fields(seam,{"id","a","b","ease_m"},where);name(seam["id"],where)
        if seam["id"] in seam_ids or not number(seam["ease_m"]):raise ValueError("invalid seam")
        seam_ids.add(seam["id"]);ends=[];length=[]
        for side in (seam["a"],seam["b"]):
            fields(side,{"panel","edge"},where)
            if side["panel"] not in lookup:raise ValueError("unknown seam panel")
            coords,mapping,edges,_=lookup[side["panel"]];edge=side["edge"]
            if not isinstance(edge,list) or len(edge)!=2 or any(x not in coords for x in edge):
                raise ValueError("invalid seam edge")
            key=tuple(sorted(edge));identity=(side["panel"],key)
            if edges[key]!=1 or identity in used_edges:raise ValueError("seam must use a unique boundary")
            used_edges.add(identity)
            a,b=(coords[x] for x in edge)
            length.append(math.dist(a,b));ends.append({mapping[x] for x in edge})
        if ends[0]!=ends[1]:raise ValueError("seam endpoints do not share surface identities")
        if abs((length[1]-length[0])-seam["ease_m"])>p["tolerance_m"]+1e-12:
            raise ValueError("seam length exceeds declared ease and tolerance")
    return lookup


def bind(p,geometry):
    lookup=validate(p,"pattern")
    if geometry["kind"]!="surface":raise ValueError("pattern requires an open fabric surface")
    mesh=geometry["params"];ids=mesh["vertex_ids"];faces=mesh["triangles"]
    mapped=set();triangles=set()
    for _,mapping,_,tris in lookup.values():
        mapped.update(mapping.values())
        for tri in tris:
            face=tuple(sorted(mapping[x] for x in tri))
            if face in triangles:raise ValueError("duplicate mapped garment triangle")
            triangles.add(face)
    expected={tuple(sorted(ids[i] for i in f)) for f in faces}
    if mapped!=set(ids) or triangles!=expected:
        raise ValueError("pattern must cover the exact fabric surface topology")
