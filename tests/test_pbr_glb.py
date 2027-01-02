"""Static PBR interchange: binary parity and adversarial mutations."""
import hashlib
import json
import shutil
import struct
import numpy as np
import pytest
pytest.importorskip("PIL.Image")

from forge import pbr_glb,pbr_glb_verify,blender_pbr
from forge.character_glb_verify import _chunks
from forge.dissection import DissectionJournal
from forge.gltf_streams import bind
from test_mesh_streams import gltf
from forge.reference_verifier import compare


def repack(doc,blob):
    raw=json.dumps(doc,separators=(",",":"),allow_nan=False).encode()
    raw+=b" "*(-len(raw)%4)
    blob+=b"\0"*(-len(blob)%4)
    return (struct.pack("<4sII",b"glTF",2,28+len(raw)+len(blob))+
            struct.pack("<II",len(raw),0x4e4f534a)+raw+
            struct.pack("<II",len(blob),0x004e4942)+blob)


@pytest.fixture
def scene(tmp_path):
    root=tmp_path/"source";path,_=gltf(root)
    j=DissectionJournal(tmp_path/"journal")
    graph,_=bind(path,root,j.blobs)
    return graph,j


def test_static_glb_exact_binary_streams_and_embedded_texture(scene):
    g,j=scene
    raw=pbr_glb.encode(g,j.blobs)
    assert raw==pbr_glb.encode(g,j.blobs)
    report=pbr_glb_verify.verify(g,j.blobs,raw)
    assert report["passed"] and report["checked"]["instances"]==1
    assert report["checked"]["streams"]==["NORMAL","TEXCOORD_0"]
    assert report["checked"]["max_position_error_m"]==0
    doc,blob=_chunks(raw)
    assert doc["accessors"][doc["meshes"][0]["primitives"][0]["attributes"]["TEXCOORD_0"]]["normalized"]
    assert "byteStride" in doc["bufferViews"][doc["accessors"][
        doc["meshes"][0]["primitives"][0]["attributes"]["TEXCOORD_0"]]["bufferView"]]
    assert len(doc["images"])==1 and "uri" not in doc["images"][0]


@pytest.mark.parametrize("attack",["revision","placement","indices","texture","sampler","stream","identity","extra"])
def test_independent_verifier_rejects_mutations(scene,attack):
    g,j=scene;raw=pbr_glb.encode(g,j.blobs);doc,blob=_chunks(raw)
    prim=doc["meshes"][0]["primitives"][0];blob=bytearray(blob)
    if attack=="revision":doc["scenes"][0]["extras"]["forge:source_hash"]="bad"
    elif attack=="placement":doc["nodes"][-1]["translation"]=[9,0,0]
    elif attack=="indices":
        a=doc["accessors"][prim["indices"]];v=doc["bufferViews"][a["bufferView"]]
        blob[v["byteOffset"]]=2
    elif attack=="texture":
        v=doc["bufferViews"][doc["images"][0]["bufferView"]];blob[v["byteOffset"]+12]^=1
    elif attack=="sampler":doc["samplers"][0]["wrapS"]=33071
    elif attack=="stream":
        a=doc["accessors"][prim["attributes"]["NORMAL"]];v=doc["bufferViews"][a["bufferView"]]
        blob[v["byteOffset"]]^=1
    elif attack=="identity":doc["meshes"][0]["extras"]["forge:face_ids"]=["other"]
    else:doc["nodes"].append({"name":"hidden"})
    with pytest.raises(ValueError):pbr_glb_verify.verify(g,j.blobs,repack(doc,bytes(blob)))


def test_blender_import_of_export_matches_canonical(scene,tmp_path):
    blender=shutil.which("blender")
    if not blender:pytest.skip("real Blender not installed")
    g,j=scene;root=tmp_path/"export";root.mkdir()
    path=root/"scene.glb";path.write_bytes(pbr_glb.encode(g,j.blobs))
    receipt=blender_pbr.render(g,j.blobs,tmp_path/"render",blender=blender,width=128,height=128,
                               samples=16,reference=path,reference_root=root)
    result=compare(tmp_path/"render/canonical.png",tmp_path/"render/reference.png")
    assert result["passed"],json.dumps(result,indent=2)
    # A deliberate material regression must still fail at the same sample count.
    from forge.kernel_transactions import commit
    mat=next(n.id for n in g.nodes.values() if n.kind=="pbr_material")
    bad=commit(g,[{"op":"set","node":mat,"path":["params","base_color"],"value":[0,0,0,1]}],
               expected_source_hash=g.source_hash).graph
    blender_pbr.render(bad,j.blobs,tmp_path/"negative",blender=blender,width=128,height=128,samples=16)
    negative=compare(tmp_path/"negative/canonical.png",tmp_path/"render/reference.png")
    assert not negative["passed"],json.dumps(negative,indent=2)
    assert receipt["physical_timed_instant"]=="FAIL"


def test_normalized_rgb8_vertex_colours_use_aligned_stride(tmp_path):
    root=tmp_path/"source";path,doc=gltf(root)
    raw=(root/"mesh.bin").read_bytes()
    raw+=b"\0"*(-len(raw)%4);offset=len(raw)
    raw+=bytes([255,0,0,0,0,255,0,0,0,0,255,0])
    (root/"mesh.bin").write_bytes(raw);doc["buffers"][0]["byteLength"]=len(raw)
    doc["bufferViews"].append({"buffer":0,"byteOffset":offset,"byteLength":12,"byteStride":4})
    doc["accessors"].append({"bufferView":len(doc["bufferViews"])-1,"componentType":5121,
                             "normalized":True,"count":3,"type":"VEC3"})
    doc["meshes"][0]["primitives"][0]["attributes"]["COLOR_0"]=len(doc["accessors"])-1
    path.write_text(json.dumps(doc));j=DissectionJournal(tmp_path/"journal")
    g,_=bind(path,root,j.blobs);raw=pbr_glb.encode(g,j.blobs)
    report=pbr_glb_verify.verify(g,j.blobs,raw)
    assert "COLOR_0" in report["checked"]["streams"]
    out,_=_chunks(raw);prim=out["meshes"][0]["primitives"][0]
    a=out["accessors"][prim["attributes"]["COLOR_0"]]
    assert a["normalized"] and out["bufferViews"][a["bufferView"]]["byteStride"]==4


def test_shared_pixels_do_not_collapse_semantic_texture_ids(scene):
    from forge.scenegraph import compile_graph
    from forge.scenegraph_edits import graph_document
    g,j=scene;doc=graph_document(g)
    mat=next(n for n in doc["nodes"] if n["kind"]=="pbr_material")
    tex=next(n for n in doc["nodes"] if n["id"]==mat["inputs"][0])
    clone=dict(tex,id="texture.other");doc["nodes"].append(clone)
    mat["inputs"].append(clone["id"])
    mat["params"]["slots"].append(dict(mat["params"]["slots"][0],role="emissive"))
    mat["params"]["emissive"]=[1,1,1]
    g=compile_graph(doc);raw=pbr_glb.encode(g,j.blobs)
    report=pbr_glb_verify.verify(g,j.blobs,raw);out,_=_chunks(raw)
    assert report["passed"] and len(out["images"])==1 and len(out["textures"])==2
    assert len({t["extras"]["forge:texture_id"] for t in out["textures"]})==2


@pytest.mark.parametrize("attack",["bounds","extension","semantic_texture","inactive_factor"])
def test_additional_semantic_tampering_is_rejected(scene,attack):
    g,j=scene;doc,blob=_chunks(pbr_glb.encode(g,j.blobs))
    prim=doc["meshes"][0]["primitives"][0]
    if attack=="bounds":doc["accessors"][prim["attributes"]["POSITION"]]["max"]=[999,999,999]
    elif attack=="extension":doc["materials"][0]["pbrMetallicRoughness"]["baseColorTexture"]["extensions"]={"fake":{}}
    elif attack=="semantic_texture":doc["textures"][0]["extras"]["forge:texture_id"]="wrong"
    else:doc["materials"][0]["extras"]["forge:alpha_cutoff"]=.9
    with pytest.raises(ValueError):pbr_glb_verify.verify(g,j.blobs,repack(doc,blob))


def test_khronos_validator_when_enabled(scene,tmp_path):
    import os,subprocess
    if os.environ.get("FORGE_GLTF_VALIDATOR")!="1":pytest.skip("Khronos validator not enabled")
    g,j=scene;path=tmp_path/"scene.glb";path.write_bytes(pbr_glb.encode(g,j.blobs))
    from pathlib import Path
    script=Path(__file__).resolve().parents[1]/"tools"/"validate-pbr-glb.cjs"
    proc=subprocess.run(["node",str(script),str(path)],capture_output=True,text=True)
    assert proc.returncode==0,proc.stdout+proc.stderr
    issues=json.loads(proc.stdout)["issues"]
    assert issues["numErrors"]==0 and issues["numWarnings"]==0
