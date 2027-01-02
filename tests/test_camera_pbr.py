import copy
import json
import shutil
import numpy as np
import pytest

pytest.importorskip("PIL.Image")
from PIL import Image,ImageChops
from forge import blender_pbr,camera_projection
from forge.camera_pbr import render_world
from forge.dissection import DissectionJournal
from forge.gltf_streams import bind
from forge.kernel_transactions import camera_cut,commit
from forge.scenegraph import compile_graph
from forge.scenegraph_edits import graph_document
from test_mesh_streams import gltf


def world(tmp_path):
    root=tmp_path/"source";path,_=gltf(root);j=DissectionJournal(tmp_path/"journal")
    g,_=bind(path,root,j.blobs);d=graph_document(g)
    camera={"position":[3.5,4.,7.],"look_at":[2.3,3.3,4.],
            "up":[.2,1.,.15],"fov_deg":44,"width":64,"height":48}
    d["nodes"]+= [
        {"id":"camera.main","kind":"camera","params":camera,"inputs":[]},
        {"id":"sky","kind":"environment","params":{"radiance":[.5,.6,.7]},"inputs":[]},
        {"id":"world","kind":"world","params":{"time_seconds":0},"inputs":[d["outputs"][0],"camera.main","sky"]}]
    d["outputs"]=["world"]
    return compile_graph(d),j


def test_projection_known_points_roll_and_aspect():
    cam={"position":[0,0,0],"look_at":[0,0,-1],"up":[0,1,0],
         "fov_deg":90,"width":80,"height":40}
    a=camera_projection.project([[0,0,-2],[4,2,-2],[-4,-2,-2]],cam,80,40)
    np.testing.assert_allclose(a,[[.5,.5,2],[1,0,2],[0,1,2]],atol=1e-14)
    rolled=dict(cam,up=[1,0,0])
    np.testing.assert_allclose(camera_projection.project([[0,2,-2]],rolled,80,40),
                               [[.25,.5,2]],atol=1e-14)
    with pytest.raises(ValueError,match="aspect"):camera_projection.frame(cam,40,80)
    with pytest.raises(ValueError,match="degenerate"):camera_projection.frame(dict(cam,up=[0,0,1]),80,40)
    with pytest.raises(ValueError,match="front"):camera_projection.project([[0,0,1]],cam,80,40)


def test_canonical_mode_never_silently_fits_or_overrides(tmp_path):
    g,j=world(tmp_path)
    projection=g  # use the same world revision's executable projection
    from forge.world_runtime import evaluate_world
    projection=evaluate_world(g,blobs=j.blobs).projection
    plan=blender_pbr.stage(projection,j.blobs,tmp_path/"plan",width=64,height=48)
    c=plan["payload"]["camera"];assert c["mode"]=="perspective"
    assert c["spec"]==g.scene_settings()["camera"]
    assert plan["payload"]["lighting"]=={"mode":"uniform-radiance","radiance":[.5,.6,.7]}
    with pytest.raises(ValueError,match="override"):
        blender_pbr.stage(projection,j.blobs,tmp_path/"override",width=64,height=48,view=[1,2,3])
    with pytest.raises(ValueError,match="aspect"):
        blender_pbr.stage(projection,j.blobs,tmp_path/"aspect",width=48,height=64)
    forged=np.asarray(c["probe"]["expected"]);forged[0,0]+=.01
    with pytest.raises(ValueError,match="differs"):camera_projection.verify(c["probe"],forged)
    fit=blender_pbr.stage(projection,j.blobs,tmp_path/"fit",width=64,height=48,
                          view=[1,2,3],camera_mode="fit")
    assert fit["payload"]["camera"]["mode"]=="fit-ortho"


def test_camera_cut_preserves_parts_and_persists_after_edit(tmp_path):
    g,j=world(tmp_path);camera=g.scene_settings()["camera"];camera["position"]=[-1.5,.8,3]
    cut=camera_cut(g,camera)
    for k,n in g.nodes.items():
        if k not in ("camera.main","world"):assert cut.graph.nodes[k].content_hash==n.content_hash
    material=next(n.id for n in g.nodes.values() if n.kind=="pbr_material")
    edited=commit(cut.graph,[{"op":"set","node":material,"path":["params","roughness"],"value":.3}],
                  expected_source_hash=cut.graph.source_hash)
    assert edited.graph.scene_settings()["camera"]==camera
    assert g.scene_settings()["camera"]["position"]!=camera["position"]


def test_real_blender_camera_cut_matches_independent_projection(tmp_path):
    blender=shutil.which("blender")
    if not blender:pytest.skip("real Blender required")
    g,j=world(tmp_path)
    a=render_world(g,j.blobs,tmp_path/"a",blender=blender,width=64,height=48,samples=4)
    camera=g.scene_settings()["camera"];camera["position"]=[.5,3.8,7.]
    cut=camera_cut(g,camera).graph
    b=render_world(cut,j.blobs,tmp_path/"b",blender=blender,width=64,height=48,samples=4)
    for r in (a,b):
        assert r["projection_check"]["samples"]>=7
        assert r["projection_check"]["in_frame_scene_samples"]>=1
        assert r["projection_check"]["max_normalized_xy_error"]<2e-5
        assert r["lighting_mode"]=="uniform-radiance"
        assert r["physical_timed_instant"]==r["realism"]=="FAIL"
    assert a["world_hash"]!=b["world_hash"] and a["camera_hash"]!=b["camera_hash"]
    im1=Image.open(tmp_path/"a"/"canonical.png").convert("RGB")
    im2=Image.open(tmp_path/"b"/"canonical.png").convert("RGB")
    assert ImageChops.difference(im1,im2).getbbox() is not None
    assert json.loads((tmp_path/"b"/"world-camera.json").read_text())==b


def test_z_up_camera_is_not_silently_reinterpreted():
    with pytest.raises(ValueError,match="Z-up"):
        camera_projection.frame({"position":[0,0,1],"look_at":[0,1,1],"lens_mm":22},64,48)


def test_capture_host_executes_persistent_canonical_cut(tmp_path):
    blender=shutil.which("blender")
    if not blender:pytest.skip("real Blender required")
    import time
    from forge.proof_display import Session
    g,j=world(tmp_path);revision=j.create(g)
    camera=g.scene_settings()["camera"];camera["position"]=[.5,3.8,7.]
    material=next(n.id for n in g.nodes.values() if n.kind=="pbr_material")
    plan={"revision":revision,"width":64,"height":48,"samples":2,"camera_b":camera,
          "edit_patches":[{"op":"set","node":material,"path":["params","roughness"],"value":.3}]}
    session=Session(j,plan,tmp_path/"runs",blender=blender,command=["test"])
    _,a=session.run("build","fresh",time.perf_counter_ns(),"test")
    _,b=session.run("view","reuse",time.perf_counter_ns(),"test")
    assert a["camera_mode"]==b["camera_mode"]=="canonical"
    assert b["view"]==camera and a["view"]!=b["view"]
    assert a["source_hash"]==b["source_hash"] and a["result_hash"]!=b["result_hash"]
    assert a["output_sha256"]!=b["output_sha256"]
    assert b["physical_timed_instant"]=="FAIL"


def test_zoom_only_cannot_be_counted_as_camera_cut(tmp_path):
    import time
    from forge.proof_display import Session
    g,j=world(tmp_path);revision=j.create(g)
    camera=g.scene_settings()["camera"];camera["fov_deg"]=30
    material=next(n.id for n in g.nodes.values() if n.kind=="pbr_material")
    plan={"revision":revision,"width":64,"height":48,"samples":2,"camera_b":camera,
          "edit_patches":[{"op":"set","node":material,"path":["params","roughness"],"value":.3}]}
    session=Session(j,plan,tmp_path/"runs",command=["test"])
    session.cached=g
    with pytest.raises(ValueError,match="changed viewpoint"):
        session.run("view","reuse",time.perf_counter_ns(),"test")
    log=json.loads(next((tmp_path/"runs").glob("*/run.json")).read_text())
    assert log["status"]=="failed" and log["physical_timed_instant"]=="FAIL"


def test_studio_render_uses_world_camera_and_rejects_override(tmp_path):
    blender=shutil.which("blender")
    if not blender:pytest.skip("real Blender required")
    import base64
    from forge.dissection_assets import archive_graph
    from forge.studio_mcp import Studio
    g,j=world(tmp_path);cat=archive_graph(g,(),j.blobs)
    assets={h:base64.b64encode(j.blobs.verify(h,n).read_bytes()).decode()
            for h,n in cat["objects"].items()}
    studio=Studio(tmp_path/"studio",blender)
    project=studio.call("forge_studio_open",{"scene":graph_document(g),"assets":assets})
    args={"project":project["project"],"revision":project["revision"],"config":{"samples":2}}
    result=studio.call("forge_studio_render",args)
    assert result["receipt"]["camera_id"]=="camera.main"
    assert result["receipt"]["projection_check"]["in_frame_scene_samples"]>=1
    assert result["receipt"]["lighting_mode"]=="uniform-radiance"
    with pytest.raises(ValueError,match="camera_cut"):
        studio.call("forge_studio_render",dict(args,config={"view":[1,2,3]}))


def test_clip_range_accounts_for_far_scene_geometry():
    cam={"position":[0,0,0],"look_at":[0,0,-1],"up":[0,1,0],
         "fov_deg":60,"width":64,"height":48}
    clip=camera_projection.clip_range(cam,64,48,[[0,0,-20000],[0,0,-1e-7]])
    assert clip["far_m"]>=20000 and clip["near_clipped_vertex_samples"]==1
    with pytest.raises(ValueError,match="clip range"):
        camera_projection.clip_range(cam,64,48,[[0,0,-1e13]])
