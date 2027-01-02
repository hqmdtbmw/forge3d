"""Revision-bound semantic vertex wires for closed CRR mesh solids."""
import copy
import math


def wire(graph,revision,node,vertex_ids):
    spec=graph.nodes[node].spec()
    if spec["kind"] not in ("mesh","surface"):
        raise ValueError("expected mesh node")
    p=spec["params"]
    if (not isinstance(vertex_ids,list) or not 1<=len(vertex_ids)<=4096 or
            any(not isinstance(x,str) for x in vertex_ids) or len(set(vertex_ids))!=len(vertex_ids)):
        raise ValueError("invalid mesh vertex selection")
    lookup={v:i for i,v in enumerate(p["vertex_ids"])}
    if any(x not in lookup for x in vertex_ids):
        raise ValueError("unknown mesh vertex identity")
    return {"t":"mesh-wire/1","revision":revision,"node":node,
            "vertices":[{"id":k,"point":p["vertices"][lookup[k]]} for k in vertex_ids]}


def move(spec,changes,allowed=None):
    if spec["kind"] not in ("mesh","surface") or not isinstance(changes,list) or not 1<=len(changes)<=4096:
        raise ValueError("invalid mesh edit")
    p=spec["params"]
    if set(p.get("streams",{})) & {"NORMAL","TANGENT"}:
        raise ValueError("vertex edits require explicit normal/tangent stream rebind")
    lookup={v:i for i,v in enumerate(p["vertex_ids"])}
    vertices=copy.deepcopy(p["vertices"]);seen=set();changed=False
    for c in changes:
        if not isinstance(c,dict) or set(c)!={"id","point"}:
            raise ValueError("invalid mesh vertex change")
        k,v=c["id"],c["point"]
        if (not isinstance(k,str) or k not in lookup or k in seen or
                (allowed is not None and k not in allowed) or not isinstance(v,list) or len(v)!=3 or
                any(type(x) not in (int,float) or not math.isfinite(x) for x in v)):
            raise ValueError("invalid, duplicate or unselected mesh vertex")
        seen.add(k);i=lookup[k]
        if vertices[i]!=v:changed=True
        vertices[i]=list(v)
    if not changed:raise ValueError("mesh edit has no effect")
    return vertices
