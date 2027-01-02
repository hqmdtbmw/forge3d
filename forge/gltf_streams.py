"""Bind static glTF vertex streams to the canonical PBR geometry graph.

Only identity linear transforms are accepted: nontrivial normal/tangent
transforms require an explicit frame adapter. Source hierarchy remains a loss.
"""
from __future__ import annotations
import numpy as np

from . import gltf_seed as seed,gltf_pbr,mesh_streams as streams
from .scenegraph import compile_graph,digest
from .scenegraph_edits import graph_document


def _array(doc,buffers,index,role):
    access=doc.get("accessors",[]);seed.gi._index(index,len(access),"stream accessor")
    a=access[index]
    if "sparse" in a:raise ValueError("sparse vertex streams unsupported")
    typ=a.get("type");comp=a.get("componentType");normalized=a.get("normalized",False)
    width={"VEC2":2,"VEC3":3,"VEC4":4}.get(typ)
    if width is None or comp not in (5121,5123,5126) or type(normalized)!=bool:
        raise ValueError("unsupported vertex stream accessor")
    dtype=np.dtype({5121:"u1",5123:"<u2",5126:"<f4"}[comp])
    views=doc.get("bufferViews",[]);v=views[seed.gi._index(a.get("bufferView"),len(views),"buffer view")]
    bi=seed.gi._index(v.get("buffer"),len(buffers),"buffer")
    count=seed.gi._integer(a.get("count"),"count",1)
    vo=seed.gi._integer(v.get("byteOffset",0),"view offset")
    ao=seed.gi._integer(a.get("byteOffset",0),"accessor offset")
    size=seed.gi._integer(v.get("byteLength"),"view size",1)
    stride=seed.gi._integer(v.get("byteStride",width*dtype.itemsize),"stride",1)
    if (count>100_000 or vo+size>len(buffers[bi]) or (vo+ao)%dtype.itemsize or
        stride<width*dtype.itemsize or stride%dtype.itemsize or
        ao+(count-1)*stride+width*dtype.itemsize>size):
        raise ValueError("vertex stream exceeds buffer or budget")
    out=np.ndarray((count,width),dtype=dtype,buffer=buffers[bi],offset=vo+ao,
                   strides=(stride,dtype.itemsize)).copy()
    streams.validate_array(role,out)
    return out,normalized


def bind(path,asset_root,blobs):
    graph,pbr_report=gltf_pbr.bind(path,asset_root,blobs)
    _,files,doc,buffers,inventory=seed._capture(path,asset_root)
    import hashlib
    hashes={k:{"sha256":hashlib.sha256(v).hexdigest(),"bytes":len(v)} for k,v in files.items()}
    if hashes!=pbr_report["source_files"]:raise ValueError("source changed during stream binding")
    out=graph_document(graph);nodes={n["id"]:n for n in out["nodes"]};bound={}
    for row in pbr_report["mapping"]:
        matrix=np.asarray(row["world_matrix_column_major"]).reshape(4,4,order="F")
        if not np.allclose(matrix[:3,:3],np.eye(3),rtol=0,atol=1e-12):
            raise ValueError("nonidentity linear transform requires a frame-aware stream adapter")
        prim=doc["meshes"][row["source_mesh"]]["primitives"][row["source_primitive"]]
        bindings={}
        for role,index in sorted(prim["attributes"].items()):
            if role=="POSITION":continue
            if role not in streams.WIDTH and not streams.UV.fullmatch(role) and not streams.COLOR.fullmatch(role):
                raise ValueError("unsupported vertex stream: "+role)
            a,normalized=_array(doc,buffers,index,role)
            bindings[role]=streams.store(role,a,normalized,blobs)
        geom=nodes[row["geometry"]]
        if len(geom["params"]["vertices"])!=next(iter(bindings.values()),{"shape":[len(geom["params"]["vertices"])]})["shape"][0]:
            raise ValueError("vertex stream count differs from geometry")
        if row["geometry"] in bound and bound[row["geometry"]]!=bindings:
            raise ValueError("shared mesh stream conflict")
        mat=nodes[row["material"]]
        for slot in mat["params"]["slots"]:
            if "TEXCOORD_"+str(slot["texcoord"]) not in bindings:
                raise ValueError("source material requires missing UV stream")
        if bindings:geom["params"]["streams"]=bindings
        bound[row["geometry"]]=bindings
    result=compile_graph(out)
    evidence={"protocol":"forge.gltf-stream-bind/1","source_files":hashes,
              "source_graph_hash":graph.source_hash,"graph_hash":result.source_hash,
              "bound_streams":{k:sorted(v) for k,v in sorted(bound.items())},
              "pbr_materials":pbr_report["materials"],"texture_count":pbr_report["textures"],
              "source_only":["scene hierarchy and non-geometry metadata where applicable"],
              "full_fidelity_pass":False,"render_verified":False,
              "physical_timed_instant":"FAIL","realism":"FAIL"}
    evidence["evidence_hash"]=digest(evidence)
    return result,evidence
