"""Backend regression tests, not a visual or physical FORGE proof."""
import copy
import json
from pathlib import Path
import shutil
import struct
import subprocess
import sys

import numpy as np
import pytest

from forge.blender_adapter import (apply_actions, capabilities, execute, plan_scene,
                                   probe_result, validate_plan, verify_glb, _glb_chunks)
from forge.scenegraph import compile_graph, digest
from forge.scenegraph_edits import graph_document

ROOT=Path(__file__).resolve().parents[1]


def scene():
    return compile_graph((ROOT/"examples/semantic-scene.json").read_text())


def test_typed_plan_and_stale_or_forged_actions():
    g=scene()
    plan,expected=plan_scene(g,width=64,height=48,samples=4)
    rebuilt,probes=validate_plan(plan)
    assert rebuilt.source_hash==g.source_hash and probes==expected
    assert len(expected)==54 and capabilities()["contracts"]
    bad=copy.deepcopy(plan)
    bad["payload"]["actions"][0]["op"]="execute.python"
    bad["plan_hash"]=digest(bad["payload"])
    with pytest.raises(ValueError,match="typed action"):
        validate_plan(bad)
    bad=copy.deepcopy(plan)
    bad["payload"]["probes"][0]["origin"][0]+=10
    bad["plan_hash"]=digest(bad["payload"])
    with pytest.raises(ValueError,match="canonical lowering"):
        validate_plan(bad)
    assert not probe_result(expected,[None]*len(expected))["passed"]


def test_typed_edit_preserves_other_nodes_and_rejects_stale():
    g=scene()
    env={"protocol":"forge.blender-edit/1","source_hash":g.source_hash,
         "actions":[{"op":"solid.set","id":"ball","params":{"radius":.02}}]}
    r=apply_actions(g,env)
    assert r.graph.nodes["ball"].spec()["params"]["radius"]==.02
    assert r.graph.nodes["plate.blank"].content_hash==g.nodes["plate.blank"].content_hash
    assert r.receipt["base_hash"]==g.source_hash
    with pytest.raises(ValueError,match="stale"):
        apply_actions(r.graph,env)
    bad=copy.deepcopy(env);bad["actions"][0]["params"]={"script":"print('x')"}
    with pytest.raises(ValueError,match="unsupported"):
        apply_actions(g,bad)
    with pytest.raises(ValueError,match="unsupported"):
        plan_scene(compile_graph((ROOT/"examples/canonical-world.json").read_text()))


@pytest.fixture(scope="module")
def actual(tmp_path_factory):
    blender=shutil.which("blender")
    if not blender:pytest.skip("Blender executable not installed")
    root=tmp_path_factory.mktemp("blender")
    g=scene()
    receipt=execute(g,root/"out",blender=blender,width=64,height=48,samples=4)
    return root,g,receipt,blender


def test_real_blender_mesh_glb_and_pixels(actual):
    root,g,r,_=actual
    assert r["geometry_probes"]["passed"]
    assert r["glb_verification"]["passed"] and r["glb_verification"]["material_ids_preserved"]
    assert r["glb_verification"]["geometry_probes"]["passed"]
    assert r["physical_proof"] is False and r["realism_pass"] is False
    assert all((root/"out"/name).is_file() for name in ("scene.blend","scene.glb","render.png","receipt.json"))
    plan=json.loads((root/"out/plan.json").read_text())
    _,expected=validate_plan(plan)
    # A GLB with valid identities but displaced vertices must fail geometry.
    data,binary=_glb_chunks(root/"out/scene.glb")
    node=data["nodes"][0]
    prim=data["meshes"][node["mesh"]]["primitives"][0]
    ac=data["accessors"][prim["attributes"]["POSITION"]]
    view=data["bufferViews"][ac["bufferView"]]
    corrupted=bytearray(binary)
    start=view.get("byteOffset",0)+ac.get("byteOffset",0)
    stride=view.get("byteStride",12)
    for i in range(ac["count"]):
        struct.pack_into("<f",corrupted,start+i*stride,struct.unpack_from("<f",corrupted,start+i*stride)[0]+1)
    encoded=json.dumps(data,separators=(",",":")).encode()
    encoded+=b" "*((-len(encoded))%4)
    raw=(struct.pack("<4sII",b"glTF",2,12+8+len(encoded)+8+len(corrupted))+
         struct.pack("<II",len(encoded),0x4E4F534A)+encoded+
         struct.pack("<II",len(corrupted),0x004E4942)+corrupted)
    bad=root/"corrupted.glb";bad.write_bytes(raw)
    result=verify_glb(bad,g,plan["payload"]["probes"],expected)
    assert not result["passed"] and result["geometry_probes"]["failed"]>0


def test_mcp_stdio_protocol_and_no_arbitrary_code(tmp_path):
    messages=[
        {"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18"}},
        {"jsonrpc":"2.0","method":"notifications/initialized"},
        {"jsonrpc":"2.0","id":2,"method":"tools/list"},
        {"jsonrpc":"2.0","id":3,"method":"tools/call","params":{
            "name":"forge_blender_capabilities","arguments":{}}},
        {"jsonrpc":"2.0","id":4,"method":"tools/call","params":{
            "name":"execute_python","arguments":{"code":"print(1)"}}}]
    p=subprocess.run([sys.executable,"-m","forge.blender_mcp","--workspace",str(tmp_path)],
                     input="".join(json.dumps(m)+"\n" for m in messages),
                     text=True,capture_output=True,check=True)
    replies=[json.loads(x) for x in p.stdout.splitlines()]
    assert [r["id"] for r in replies]==[1,2,3,4]
    assert len(replies[1]["result"]["tools"])==4
    assert replies[-1]["result"]["isError"]


def test_translated_csg_and_camera_fov(actual,tmp_path):
    root,g,_,blender=actual
    edited=apply_actions(g,{"protocol":"forge.blender-edit/1","source_hash":g.source_hash,
        "actions":[{"op":"instance.move","id":"plate.instance",
                    "params":{"translation":[.25,.1,-.2]}}]}).graph
    r=execute(edited,tmp_path/"translated",blender=blender,width=64,height=48,samples=2,
              artifacts=("glb",))
    assert r["structural_pass"] and r["glb_verification"]["geometry_probes"]["passed"]
    assert abs(r["vertical_fov_deg"]-40)<1e-4


def test_glb_material_color_tampering_is_rejected(actual,tmp_path):
    root,g,_,_=actual
    data,binary=_glb_chunks(root/"out/scene.glb")
    data["materials"][0]["pbrMetallicRoughness"]["baseColorFactor"]=[1,0,0,1]
    encoded=json.dumps(data,separators=(",",":")).encode()
    encoded+=b" "*((-len(encoded))%4)
    raw=(struct.pack("<4sII",b"glTF",2,12+8+len(encoded)+8+len(binary))+
         struct.pack("<II",len(encoded),0x4E4F534A)+encoded+
         struct.pack("<II",len(binary),0x004E4942)+binary)
    path=tmp_path/"bad.glb";path.write_bytes(raw)
    plan,expected=plan_scene(g,width=64,height=48,samples=4)
    with pytest.raises(ValueError,match="material properties"):
        verify_glb(path,g,plan["payload"]["probes"],expected)
