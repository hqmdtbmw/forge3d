import json
import math
import shutil
import struct
import subprocess

import numpy as np
import pytest

from forge.character_glb import encode, write
from forge.character_glb_verify import verify
from forge.scenegraph import compile_graph
from forge.scenegraph_edits import graph_document
from forge.skin_kernel import evaluate
from test_character_bindings import fixture


def posed():
    graph=fixture()
    doc=graph_document(graph)
    nodes={n["id"]:n for n in doc["nodes"]}
    for key in ("body.inst","cloth.inst"):
        nodes[key]["params"]["translation"]=[2.,3.,4.]
    nodes["walk"]["params"]["tracks"].append({"joint":"arm","keys":[
        {"time":0,"translation":[0,1,0],"rotation":[0,0,0,1]},
        {"time":1,"translation":[0,1,0],"rotation":[0,0,math.sin(.3),math.cos(.3)]}]})
    return compile_graph(doc)


def unpack(raw):
    n=struct.unpack_from("<I",raw,12)[0]
    return json.loads(raw[20:20+n]),raw[28+n:]


def pack(doc,blob):
    raw=json.dumps(doc,separators=(",",":")).encode()
    raw+=b" "*(-len(raw)%4)
    blob+=b"\0"*(-len(blob)%4)
    return (struct.pack("<4sII",b"glTF",2,28+len(raw)+len(blob))+
            struct.pack("<II",len(raw),0x4e4f534a)+raw+
            struct.pack("<II",len(blob),0x004e4942)+blob)


def test_exported_parts_and_animated_skin_match_kernel(tmp_path):
    g=posed()
    raw=encode(g,"character","walk")
    assert raw==encode(g,"character","walk")
    report=verify(g,"character","walk",raw,times=[0,.125,.5,.875,1])
    assert report["passed"] and report["parts"]==2 and report["joints"]==2
    assert max(report["max_error_m"].values())<5e-6
    assert report["physical_timed_instant"]=="FAIL"
    out=tmp_path/"character.glb"
    assert write(g,"character","walk",out)==len(raw)
    with pytest.raises(FileExistsError):write(g,"character","walk",out)
    doc,_=unpack(raw)
    assert len(doc["meshes"])==2 and len(doc["skins"])==1
    assert doc["meshes"][1]["extras"]["forge:pattern_id"]=="cut"


def test_corrupt_geometry_weights_animation_and_semantics_fail():
    g=posed();raw=encode(g,"character","walk")
    for change in ("weights","positions","animation","inverse","parts","material","hierarchy"):
        doc,blob=unpack(raw);blob=bytearray(blob)
        if change in ("weights","positions","animation","inverse"):
            if change=="weights":idx=doc["meshes"][0]["primitives"][0]["attributes"]["WEIGHTS_0"]
            elif change=="positions":idx=doc["meshes"][0]["primitives"][0]["attributes"]["POSITION"]
            elif change=="animation":idx=doc["animations"][0]["samplers"][0]["output"]
            else:idx=doc["skins"][0]["inverseBindMatrices"]
            acc=doc["accessors"][idx];view=doc["bufferViews"][acc["bufferView"]]
            struct.pack_into("<f",blob,view["byteOffset"],42.)
        elif change=="parts":doc["meshes"][1]["extras"]["forge:part_id"]="body"
        elif change=="material":doc["materials"][0]["pbrMetallicRoughness"]["baseColorFactor"][0]=0
        else:doc["nodes"][0]["children"].pop()
        if change in ("animation","inverse"):
            try:report=verify(g,"character","walk",pack(doc,bytes(blob)))
            except ValueError:continue
            assert not report["passed"],change
        else:
            with pytest.raises(ValueError):verify(g,"character","walk",pack(doc,bytes(blob)))


def test_unbound_part_or_wrong_motion_cannot_export():
    g=posed();doc=graph_document(g);nodes={n["id"]:n for n in doc["nodes"]}
    nodes["shirt"]["inputs"].remove("shirt.skin")
    doc["nodes"].remove(nodes["shirt.skin"])
    unbound=compile_graph(doc)
    with pytest.raises(ValueError,match="unbound"):encode(unbound,"character","walk")
    with pytest.raises(ValueError):encode(g,"body","walk")
    with pytest.raises(ValueError):verify(g,"character","walk",b"invalid")


def test_float32_precision_cannot_erase_geometry():
    g=posed();doc=graph_document(g)
    body=next(n for n in doc["nodes"] if n["id"]=="body.geom")
    for v in body["params"]["vertices"]:v[0]+=1e8
    large=compile_graph(doc)
    with pytest.raises(ValueError,match="collapses|precision|loss"):
        encode(large,"character","walk")


def test_blender_import_reproduces_sampled_skin(tmp_path):
    blender=shutil.which("blender")
    if not blender:pytest.skip("real Blender not installed")
    g=posed();path=tmp_path/"character.glb";write(g,"character","walk",path)
    out=tmp_path/"posed.json";script=tmp_path/"inspect.py"
    script.write_text("""
import bpy,json,sys
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=sys.argv[-2])
scene=bpy.context.scene
scene.render.fps=24
scene.frame_set(12)
deps=bpy.context.evaluated_depsgraph_get()
out={}
for obj in scene.objects:
    if obj.type != "MESH":continue
    ev=obj.evaluated_get(deps);mesh=ev.to_mesh()
    out[obj.name]=[[float(v.x),float(v.z),float(-v.y)] for v in
        (ev.matrix_world@p.co for p in mesh.vertices)]
    ev.to_mesh_clear()
open(sys.argv[-1],"w").write(json.dumps(out))
""")
    r=subprocess.run([blender,"--background","--factory-startup","--python",str(script),
                      "--",str(path),str(out)],capture_output=True,text=True,timeout=90)
    assert r.returncode==0 and out.exists(),r.stdout+r.stderr
    imported=json.loads(out.read_text())
    for part,skin in (("body","body.skin"),("shirt","shirt.skin")):
        got=np.asarray(imported[part],float)
        wanted=np.asarray(evaluate(g,skin,"walk",.5),float)+[2,3,4]
        assert got.shape==wanted.shape
        # Importers may reorder vertices; compare both directed nearest distances.
        d=np.linalg.norm(got[:,None,:]-wanted[None,:,:],axis=2)
        assert d.min(axis=0).max()<2e-5 and d.min(axis=1).max()<2e-5, (part,got,wanted)
