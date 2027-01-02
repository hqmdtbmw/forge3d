"""Editable skinned PBR GLB export, composed from the two checked profiles."""
from __future__ import annotations
import copy
import json
import struct

from . import character_glb,pbr_glb
from .character_glb_verify import _chunks
from .character_pbr_profile import profiles


def pack(doc,blob):
    text=json.dumps(doc,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode()
    text+=b" "*(-len(text)%4);blob=bytes(blob)+b"\0"*(-len(blob)%4)
    if 28+len(text)+len(blob)>256*1024*1024:raise ValueError("GLB exceeds verified profile budget")
    return (struct.pack("<4sII",b"glTF",2,28+len(text)+len(blob))+
            struct.pack("<II",len(text),0x4E4F534A)+text+
            struct.pack("<II",len(blob),0x004E4942)+blob)


def encode(graph,blobs,character_id,motion_id):
    legacy,static,parts,_=profiles(graph,character_id,motion_id)
    dst,base=_chunks(character_glb.encode(legacy,character_id,motion_id))
    src,extra=_chunks(pbr_glb.encode(static,blobs))
    dst["nodes"][0]["extras"]["forge:source_hash"]=graph.source_hash
    data=bytearray(base[:dst["buffers"][0]["byteLength"]])
    view_map={};access_map={};image_map={};sampler_map={};texture_map={};material_map={}
    for k in ("images","samplers","textures"):dst[k]=[]
    def view(i):
        if i in view_map:return view_map[i]
        v=copy.deepcopy(src["bufferViews"][i]);off=v.get("byteOffset",0);size=v["byteLength"]
        data.extend(b"\0"*(-len(data)%4));v["byteOffset"]=len(data);v["buffer"]=0
        data.extend(extra[off:off+size]);idx=len(dst["bufferViews"]);dst["bufferViews"].append(v)
        view_map[i]=idx;return idx
    def accessor(i):
        if i in access_map:return access_map[i]
        a=copy.deepcopy(src["accessors"][i]);a["bufferView"]=view(a["bufferView"])
        idx=len(dst["accessors"]);dst["accessors"].append(a);access_map[i]=idx;return idx
    def image(i):
        if i in image_map:return image_map[i]
        a=copy.deepcopy(src["images"][i]);a["bufferView"]=view(a["bufferView"])
        idx=len(dst["images"]);dst["images"].append(a);image_map[i]=idx;return idx
    def sampler(i):
        if i in sampler_map:return sampler_map[i]
        idx=len(dst["samplers"]);dst["samplers"].append(copy.deepcopy(src["samplers"][i]))
        sampler_map[i]=idx;return idx
    def texture(i):
        if i in texture_map:return texture_map[i]
        a=copy.deepcopy(src["textures"][i]);a["source"]=image(a["source"]);a["sampler"]=sampler(a["sampler"])
        idx=len(dst["textures"]);dst["textures"].append(a);texture_map[i]=idx;return idx
    def material(i):
        if i in material_map:return material_map[i]
        m=copy.deepcopy(src["materials"][i]);mr=m["pbrMetallicRoughness"]
        for parent,key in ((mr,"baseColorTexture"),(mr,"metallicRoughnessTexture"),
                           (m,"normalTexture"),(m,"occlusionTexture"),(m,"emissiveTexture")):
            if key in parent:parent[key]["index"]=texture(parent[key]["index"])
        idx=len(dst["materials"]);dst["materials"].append(m);material_map[i]=idx;return idx
    src_mesh={}
    for m in src["meshes"]:
        p=m["primitives"][0];mid=src["materials"][p["material"]]["extras"]["forge:id"]
        src_mesh[(m["extras"]["forge:geometry_id"],mid)]=p
    # The legacy writer made placeholder materials. Replace in place so no
    # unreferenced placeholder survives the final GLB.
    new_materials={}
    for mesh in dst["meshes"]:
        part=graph.nodes[mesh["extras"]["forge:part_id"]]
        inst=graph.nodes[part.inputs[0]];geom,mid=inst.inputs
        p=mesh["primitives"][0];sp=src_mesh[(geom,mid)]
        for role,idx in sp["attributes"].items():
            if role!="POSITION":p["attributes"][role]=accessor(idx)
        si=sp["material"]
        if si not in new_materials:
            idx=material(si);new_materials[si]=idx
        p["material"]=new_materials[si]
    # Compact placeholder material indices and remap primitive references.
    old_count=len(dst["materials"])-len(material_map)
    dst["materials"]=dst["materials"][old_count:]
    for mesh in dst["meshes"]:mesh["primitives"][0]["material"]-=old_count
    for k in ("images","samplers","textures"):
        if not dst[k]:del dst[k]
    # glTF ignores parent transforms on skinned mesh nodes. Make each mesh
    # a scene root; the separate rig root carries the character placement.
    part_nodes=[i for i,n in enumerate(dst["nodes"]) if "forge:part_id" in n.get("extras",{})]
    part_set=set(part_nodes)
    dst["nodes"][0]["children"]=[i for i in dst["nodes"][0]["children"] if i not in part_set]
    dst["scenes"][0]["nodes"]=[0,*part_nodes]
    dst["buffers"]=[{"byteLength":len(data)}]
    return pack(dst,data)
