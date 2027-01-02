import copy
import json
import struct

import numpy as np
import pytest

from forge.gltf_seed import compile_source,write_bundle,verify_bundle


def source(root,*,normal=True):
    root.mkdir(exist_ok=True)
    positions=[[0,0,0],[1,0,0],[0,1,0]]
    raw=struct.pack("<3H",0,1,2)+b"\0\0"
    for p in positions:raw+=struct.pack("<6f",*p,0,0,1)
    (root/"mesh.bin").write_bytes(raw)
    attrs={"POSITION":1}
    if normal:attrs["NORMAL"]=2
    d={"asset":{"version":"2.0"},"scene":0,"scenes":[{"nodes":[0]}],
       "nodes":[{"translation":[2,3,4],"children":[1]},{"mesh":0}],
       "meshes":[{"primitives":[{"attributes":attrs,"indices":0,"material":0}]}],
       "materials":[{"pbrMetallicRoughness":{"baseColorFactor":[.2,.3,.4,1],
                                              "metallicFactor":0,"roughnessFactor":.5}}],
       "buffers":[{"uri":"mesh.bin","byteLength":len(raw)}],
       "bufferViews":[{"buffer":0,"byteOffset":0,"byteLength":6},
                      {"buffer":0,"byteOffset":8,"byteLength":72,"byteStride":24}],
       "accessors":[{"bufferView":0,"componentType":5123,"count":3,"type":"SCALAR"},
                    {"bufferView":1,"componentType":5126,"count":3,"type":"VEC3"},
                    {"bufferView":1,"byteOffset":12,"componentType":5126,"count":3,"type":"VEC3"}]}
    p=root/"scene.gltf";p.write_text(json.dumps(d));return p,d,raw


def test_source_only_features_are_explicit_and_replayable(tmp_path):
    root=tmp_path/"in";p,doc,raw=source(root)
    with pytest.raises(ValueError,match="source|unrepresented"):compile_source(p,root)
    graph,e,files=compile_source(p,root,allow_source_only=True)
    assert e["geometry_parity"]["passed"] and e["geometry_parity"]["vertices_checked"]==3
    assert e["full_fidelity_pass"] is False
    assert {x["feature"] for x in e["losses"]}>={"geometry.NORMAL","scene.hierarchy_flattened"}
    row=e["mapping"][0];inst=graph.nodes[row["instance"]].spec()
    assert inst["params"]["translation"]==[2,3,4]
    out=tmp_path/"bundle";write_bundle(p,root,out,allow_source_only=True)
    assert verify_bundle(out)["verified"]
    (out/"source"/"mesh.bin").write_bytes(raw[:-1]+b"x")
    with pytest.raises(ValueError):verify_bundle(out)


def test_glb_interleaved_and_negative_transform(tmp_path):
    root=tmp_path/"in";p,doc,raw=source(root,normal=False)
    doc["nodes"][0]["scale"]=[-2,1,1]
    doc["buffers"][0].pop("uri")
    js=json.dumps(doc,separators=(",",":")).encode();js+=b" "*(-len(js)%4)
    binary=raw+b"\0"*(-len(raw)%4)
    glb=struct.pack("<4sII",b"glTF",2,28+len(js)+len(binary))
    glb+=struct.pack("<II",len(js),0x4e4f534a)+js+struct.pack("<II",len(binary),0x004e4942)+binary
    p=root/"scene.glb";p.write_bytes(glb)
    g,e,_=compile_source(p,root,allow_source_only=True)
    geom=g.nodes[e["mapping"][0]["geometry"]].spec()["params"]
    assert geom["triangles"]==[[0,2,1]]
    assert e["geometry_parity"]["max_world_error_m"]<1e-9
    assert "scene.linear_transform_baked" in {x["feature"] for x in e["losses"]}


def test_unsafe_or_animated_sources_are_not_flattened(tmp_path):
    root=tmp_path/"in";p,doc,raw=source(root)
    doc["animations"]=[{"channels":[],"samplers":[]}]
    p.write_text(json.dumps(doc))
    with pytest.raises(ValueError,match="animated"):compile_source(p,root,allow_source_only=True)
    doc.pop("animations");doc["buffers"][0]["uri"]="../escape.bin";p.write_text(json.dumps(doc))
    with pytest.raises(ValueError):compile_source(p,root,allow_source_only=True)


def test_bad_index_and_nontriangles_fail_closed(tmp_path):
    root=tmp_path/"in";p,doc,raw=source(root)
    doc["meshes"][0]["primitives"][0]["mode"]=1;p.write_text(json.dumps(doc))
    with pytest.raises(ValueError,match="triangle"):compile_source(p,root,allow_source_only=True)
    doc["meshes"][0]["primitives"][0]["mode"]=4;p.write_text(json.dumps(doc))
    (root/"mesh.bin").write_bytes(struct.pack("<H",99)+raw[2:])
    with pytest.raises(ValueError,match="indices"):compile_source(p,root,allow_source_only=True)


def test_shared_source_mesh_stays_shared_and_instances_are_independent(tmp_path):
    root=tmp_path/"in";p,doc,_=source(root,normal=False)
    doc["nodes"]=[{"mesh":0},{"mesh":0,"translation":[4,0,0]}]
    doc["scenes"]=[{"nodes":[0,1]}]
    p.write_text(json.dumps(doc))
    g,e,_=compile_source(p,root)
    a,b=e["mapping"]
    assert a["geometry"]==b["geometry"] and a["instance"]!=b["instance"]
    assert g.nodes[a["instance"]].spec()["params"]["translation"]!=g.nodes[b["instance"]].spec()["params"]["translation"]
    assert e["geometry_parity"]["instances"]==2 and not e["full_fidelity_pass"]


def test_extension_resources_are_never_silently_dropped(tmp_path):
    root=tmp_path/"in";p,doc,_=source(root)
    doc["extensionsUsed"]=["KHR_materials_unlit"]
    doc["materials"][0]["extensions"]={"KHR_materials_unlit":{}}
    p.write_text(json.dumps(doc))
    with pytest.raises(ValueError,match="extensions"):compile_source(p,root,allow_source_only=True)
