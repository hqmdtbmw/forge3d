"""Skinned PBR GLB interchange; no anatomical/visual realism claim."""
import copy
import json
import math
import os
import shutil
import subprocess
from pathlib import Path

import pytest
pytest.importorskip("PIL.Image")
from forge import character_pbr,character_pbr_verify,skin_kernel
from forge.character_glb_verify import _chunks
from forge.dissection import DissectionJournal
from forge.gltf_streams import bind
from forge.scenegraph import compile_graph
from forge.scenegraph_edits import graph_document
from test_mesh_streams import gltf


@pytest.fixture
def character(tmp_path):
    root=tmp_path/"source";path,_=gltf(root);j=DissectionJournal(tmp_path/"journal")
    base,_=bind(path,root,j.blobs);doc=graph_document(base)
    def n(id,kind,params,inputs=()):
        return {"id":id,"kind":kind,"params":params,"inputs":list(inputs)}
    inst=next(n for n in base.nodes.values() if n.kind=="instance")
    geom,mat=inst.inputs;cg=copy.deepcopy(base.nodes[geom].spec());cg["id"]="cloth.geom"
    cloth=n("cloth.inst","instance",inst.spec()["params"],["cloth.geom",mat])
    group=next(x for x in doc["nodes"] if x["id"]==doc["outputs"][0])
    assert group["kind"]=="group";group["inputs"].append("cloth.inst")
    doc["nodes"].extend([cg,cloth,
        n("rig","rig",{"joints":[{"id":"root","parent":None,"translation":[0,0,0],"rotation":[0,0,0,1]}]}),
        n("body","body",{},[inst.id,"rig"]),n("shirt","garment",{},["cloth.inst","rig"]),
        n("character","character",{},["body","shirt","motion"]),
        n("motion","motion",{"duration":1,"tracks":[{"joint":"root","keys":[
          {"time":0,"translation":[0,0,0],"rotation":[0,0,0,1]},
          {"time":1,"translation":[1,0,0],"rotation":[math.sqrt(.5),0,0,math.sqrt(.5)]}]}]},["rig"]),
        n("camera","camera",{"position":[2,2,4],"look_at":[0,0,0],"up":[0,1,0],"fov_deg":40,
                              "width":64,"height":48}),
        n("sky","environment",{"radiance":[1,1,1]}),
        n("world","world",{"time_seconds":.5},[group["id"],"camera","sky","character"])])
    doc["outputs"]=["world"];g=compile_graph(doc)
    for iid,part in ((inst.id,"body"),("cloth.inst","shirt")):
        skin=skin_kernel.auto_bind(g,iid,"rig",part+".skin",influences=1)
        doc["nodes"].append(skin)
        next(x for x in doc["nodes"] if x["id"]==part)["inputs"].append(skin["id"])
    return compile_graph(doc),j


def repack(doc,blob):return character_pbr.pack(doc,blob)


def test_separate_pbr_parts_and_animation_roundtrip(character):
    g,j=character;raw=character_pbr.encode(g,j.blobs,"character","motion")
    assert raw==character_pbr.encode(g,j.blobs,"character","motion")
    report=character_pbr_verify.verify(g,j.blobs,"character","motion",raw)
    assert report["passed"] and report["pbr"]["instances"]==2
    assert report["rig"]["passed"] and report["animated_render_parity"]=="UNMEASURED"
    doc,_=_chunks(raw)
    assert len(doc["meshes"])==2 and len(doc["images"])==1 and len(doc["materials"])==1
    assert all({"POSITION","NORMAL","TEXCOORD_0","JOINTS_0","WEIGHTS_0"}==
               set(m["primitives"][0]["attributes"]) for m in doc["meshes"])


@pytest.mark.parametrize("attack",["source","uv","texture","weight","animation","material"])
def test_tampered_pbr_character_is_rejected(character,attack):
    g,j=character;raw=character_pbr.encode(g,j.blobs,"character","motion");doc,blob=_chunks(raw)
    blob=bytearray(blob);prim=doc["meshes"][0]["primitives"][0]
    if attack=="source":doc["nodes"][0]["extras"]["forge:source_hash"]="bad"
    elif attack in ("uv","weight"):
        role="TEXCOORD_0" if attack=="uv" else "WEIGHTS_0"
        a=doc["accessors"][prim["attributes"][role]];v=doc["bufferViews"][a["bufferView"]]
        blob[v["byteOffset"]]^=0xff
    elif attack=="texture":
        v=doc["bufferViews"][doc["images"][0]["bufferView"]];blob[v["byteOffset"]+12]^=1
    elif attack=="animation":
        a=doc["accessors"][doc["animations"][0]["samplers"][0]["output"]]
        v=doc["bufferViews"][a["bufferView"]]
        import struct
        struct.pack_into("<f",blob,v["byteOffset"],.25)
    else:doc["materials"][0]["pbrMetallicRoughness"]["roughnessFactor"]=.01
    with pytest.raises(ValueError):character_pbr_verify.verify(g,j.blobs,"character","motion",repack(doc,bytes(blob)))


def test_khronos_character_validator_when_enabled(character,tmp_path):
    if os.environ.get("FORGE_GLTF_VALIDATOR")!="1":pytest.skip("Khronos validator not enabled")
    g,j=character;path=tmp_path/"character.glb";path.write_bytes(character_pbr.encode(g,j.blobs,"character","motion"))
    script=Path(__file__).resolve().parents[1]/"tools"/"validate-pbr-glb.cjs"
    proc=subprocess.run(["node",str(script),str(path)],capture_output=True,text=True)
    assert proc.returncode==0,proc.stdout+proc.stderr


def test_real_blender_import_matches_animated_parts(character,tmp_path):
    import numpy as np
    from forge.skin_kernel import evaluate
    blender=shutil.which("blender")
    if not blender:pytest.skip("real Blender not installed")
    g,j=character;path=tmp_path/"character.glb"
    path.write_bytes(character_pbr.encode(g,j.blobs,"character","motion"))
    script=tmp_path/"inspect.py";out=tmp_path/"positions.json"
    script.write_text("""
import bpy,json,sys
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=sys.argv[-2])
scene=bpy.context.scene;scene.render.fps=24
out={}
for frame in (0,12,24):
    scene.frame_set(frame)
    deps=bpy.context.evaluated_depsgraph_get();row={}
    for obj in scene.objects:
        if obj.type!="MESH":continue
        ev=obj.evaluated_get(deps);mesh=ev.to_mesh()
        row[obj.name]=[[float(v.x),float(v.z),float(-v.y)] for v in
                       (ev.matrix_world@p.co for p in mesh.vertices)]
        ev.to_mesh_clear()
    out[str(frame)]=row
open(sys.argv[-1],"w").write(json.dumps(out))
""")
    env={k:v for k,v in os.environ.items() if k not in ("PYTHONPATH","PYTHONHOME","PYTHONUSERBASE")}
    r=subprocess.run([blender,"--background","--factory-startup","--disable-autoexec",
                      "--python-exit-code","1","--python",str(script),"--",str(path),str(out)],
                     capture_output=True,text=True,timeout=90,env=env)
    assert r.returncode==0 and out.exists(),r.stdout+r.stderr
    rows=json.loads(out.read_text())
    for frame,parts in rows.items():
        for part in ("body","shirt"):
            inst=g.nodes[g.nodes[part].inputs[0]]
            translation=inst.spec()["params"]["translation"]
            wanted=np.asarray(evaluate(g,part+".skin","motion",int(frame)/24))+translation
            got=np.asarray(parts[part])
            assert got.shape==wanted.shape
            distance=np.linalg.norm(got[:,None,:]-wanted[None,:,:],axis=2)
            assert max(distance.min(axis=0).max(),distance.min(axis=1).max())<2e-5


def test_studio_exports_character_pbr(character,tmp_path):
    import base64
    from forge.dissection_assets import archive_graph
    from forge.studio_mcp import Studio
    g,j=character;cat=archive_graph(g,(),j.blobs)
    assets={h:base64.b64encode(j.blobs.verify(h,n).read_bytes()).decode() for h,n in cat["objects"].items()}
    s=Studio(tmp_path/"studio");project=s.call("forge_studio_open",{"scene":graph_document(g),"assets":assets})
    result=s.call("forge_studio_export",{"project":project["project"],"revision":project["revision"],
        "profile":"character_pbr","character":"character","motion":"motion"})
    assert result["verification"]["passed"] and result["artifact"]["mime"]=="model/gltf-binary"
