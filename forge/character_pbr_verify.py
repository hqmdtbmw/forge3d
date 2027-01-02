"""Independently verify a skinned PBR GLB's real binary and both profiles.

The verifier never calls the PBR character exporter. It projects the actual
GLB into static-PBR and legacy-rig views for two independent binary readers.
"""
from __future__ import annotations
import copy
import hashlib
import json
import struct

from . import character_glb_verify,pbr_glb_verify
from .character_pbr_profile import profiles
from .scenegraph import digest


def _pack(doc,blob):
    text=json.dumps(doc,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode()
    text+=b" "*(-len(text)%4);blob+=b"\0"*(-len(blob)%4)
    if 28+len(text)+len(blob)>256*1024*1024:raise ValueError("GLB exceeds verified profile budget")
    return (struct.pack("<4sII",b"glTF",2,28+len(text)+len(blob))+
            struct.pack("<II",len(text),0x4E4F534A)+text+
            struct.pack("<II",len(blob),0x004E4942)+blob)


def verify(graph,blobs,character_id,motion_id,raw,*,times=(0.,.25,.5,.75,1.)):
    doc,blob=character_glb_verify._chunks(raw)
    legacy,static,parts,group=profiles(graph,character_id,motion_id)
    if (not doc.get("nodes") or doc["nodes"][0].get("extras")!=
        {"forge:id":character_id,"forge:source_hash":graph.source_hash}):
        raise ValueError("character PBR source identity mismatch")
    if len(doc.get("meshes",[]))!=len(parts):raise ValueError("unexpected character mesh count")
    by_part={}
    for n in doc["nodes"][1:]:
        e=n.get("extras",{})
        if "forge:part_id" in e:
            if e["forge:part_id"] in by_part:raise ValueError("duplicate character part")
            by_part[e["forge:part_id"]]=n
    if set(by_part)!={p.id for p in parts}:raise ValueError("character part inventory mismatch")
    part_indices=[i for i,n in enumerate(doc["nodes"]) if "forge:part_id" in n.get("extras",{})]
    if (doc["scenes"][0].get("nodes")!=[0,*part_indices] or
        any(i in part_indices for n in doc["nodes"] for i in n.get("children",[]))):
        raise ValueError("skinned parts must be scene roots")
    mesh_ids=[by_part[p.id].get("mesh") for p in parts]
    if any(type(i)!=int for i in mesh_ids) or set(mesh_ids)!=set(range(len(parts))):
        raise ValueError("character mesh identity mismatch")

    # Static view: all PBR data and stream accessors come from the actual GLB.
    sdoc={k:copy.deepcopy(v) for k,v in doc.items() if k not in ("nodes","meshes","skins","animations","scenes")}
    sdoc["nodes"]=[{"name":group,"extras":{"forge:id":group,"forge:kind":"group"},
                    "children":list(range(1,len(parts)+1))}]
    sdoc["meshes"]=[]
    sdoc["scenes"]=[{"nodes":[0],"extras":{"forge:source_hash":static.source_hash}}]
    for i,part in enumerate(parts):
        n=by_part[part.id];mesh=copy.deepcopy(doc["meshes"][n["mesh"]]);prim=mesh["primitives"][0]
        inst=graph.nodes[part.inputs[0]]
        attrs=prim["attributes"]
        if "JOINTS_0" not in attrs or "WEIGHTS_0" not in attrs:raise ValueError("missing skin attributes")
        del attrs["JOINTS_0"];del attrs["WEIGHTS_0"]
        sdoc["meshes"].append(mesh)
        sdoc["nodes"].append({"name":inst.id,"extras":{"forge:id":inst.id,"forge:kind":"instance"},
                               "translation":copy.deepcopy(doc["nodes"][0].get("translation",[0,0,0])),"mesh":i})
    pbr= pbr_glb_verify.verify(static,blobs,_pack(sdoc,blob))

    # Rig view: preserve actual position/index/weight/animation bytes, removing
    # only PBR attributes already checked above. Legacy material factors are
    # derived from the actual PBR material, not the source graph.
    ldoc=copy.deepcopy(doc);ldoc["nodes"][0]["extras"]["forge:source_hash"]=legacy.source_hash
    # The legacy reader uses a virtual parent for parts. The actual file was
    # checked above: skinned meshes are independent scene roots.
    ldoc["scenes"][0]["nodes"]=[0]
    ldoc["nodes"][0]["children"].extend(part_indices)
    for mesh in ldoc["meshes"]:
        for prim in mesh["primitives"]:
            prim["attributes"]={k:v for k,v in prim["attributes"].items()
                                 if k in ("POSITION","JOINTS_0","WEIGHTS_0")}
    for i,m in enumerate(ldoc["materials"]):
        factor=m.get("pbrMetallicRoughness",{}).get("baseColorFactor",[1,1,1,1])
        ldoc["materials"][i]={"name":m.get("name",""),"extras":{"forge:id":m.get("extras",{}).get("forge:id")},
            "doubleSided":True,"pbrMetallicRoughness":{"baseColorFactor":factor[:3]+[1],
                                                    "metallicFactor":0,"roughnessFactor":.5}}
    for k in ("images","textures","samplers"):ldoc.pop(k,None)
    rig=character_glb_verify.verify(legacy,character_id,motion_id,_pack(ldoc,blob),times=times)
    result={"protocol":"forge.character-pbr-verify/1","source_hash":graph.source_hash,
            "glb_sha256":hashlib.sha256(raw).hexdigest(),"glb_bytes":len(raw),
            "pbr":pbr["checked"],"rig":rig,"passed":pbr["passed"] and rig["passed"],
            "animated_render_parity":"UNMEASURED","physical_timed_instant":"FAIL","realism":"FAIL"}
    result["evidence_hash"]=digest(result)
    return result
