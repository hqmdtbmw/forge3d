import shutil
import numpy as np
import pytest
Image=pytest.importorskip("PIL.Image")

from forge.camera_scene_renderer import CameraSceneRenderer
from forge.persistent_pbr import PersistentRenderer
from test_camera_pbr import world


def test_loaded_scene_matches_full_fresh_scene_for_each_cut(tmp_path):
    if not shutil.which("blender"):pytest.skip("Blender required")
    g,j=world(tmp_path)
    with CameraSceneRenderer(g,j.blobs,width=64,height=48,samples=2) as cached, PersistentRenderer() as full:
        for i in range(3):
            cam=g.scene_settings()["camera"];cam["position"][0]-=.5+i*.5
            a=cached.render_camera(cam,tmp_path/f"fast-{i}",expected_source_hash=g.source_hash)
            cut=cached.plan_index.projection.cut(cam,expected_source_hash=g.source_hash)
            b=full.render(cut.transaction.graph,j.blobs,tmp_path/f"full-{i}",width=64,height=48,samples=2)
            assert a["plan_hash"]==b["plan_hash"] and a["source_hash"]==b["source_hash"]
            assert a["worker"]["execution"]=="in-memory-camera-only"
            assert a["job_index"]==i+1 and a["frame_cache"]=="none"
            with Image.open(tmp_path/f"fast-{i}"/"canonical.png") as x,Image.open(tmp_path/f"full-{i}"/"canonical.png") as y:
                np.testing.assert_array_equal(np.asarray(x),np.asarray(y))


def test_stale_camera_request_never_publishes(tmp_path):
    if not shutil.which("blender"):pytest.skip("Blender required")
    g,j=world(tmp_path);cam=g.scene_settings()["camera"];cam["position"][0]-=1
    with CameraSceneRenderer(g,j.blobs,width=64,height=48,samples=2) as renderer:
        with pytest.raises(ValueError,match="stale"):
            renderer.render_camera(cam,tmp_path/"bad",expected_source_hash="0"*64)
        assert renderer.broken and not (tmp_path/"bad").exists()


def test_server_rejects_static_plan_change(tmp_path):
    if not shutil.which("blender"):pytest.skip("Blender required")
    import uuid
    from forge.scenegraph import canonical,digest
    g,j=world(tmp_path);cam=g.scene_settings()["camera"];cam["position"][0]-=1
    with CameraSceneRenderer(g,j.blobs,width=64,height=48,samples=2) as renderer:
        cut=renderer.plan_index.make_plan(cam,expected_source_hash=g.source_hash)
        cut.plan["payload"]["lighting"]["radiance"]=[.1,.1,.1]
        cut.plan["hash"]=digest(cut.plan["payload"])
        ident=uuid.uuid4().hex;job=renderer.root/"jobs"/ident;job.mkdir()
        (job/"plan.json").write_bytes(canonical(cut.plan))
        with pytest.raises(RuntimeError,match="static scene"):renderer.command("cut",ident)
        assert not (job/"canonical.png").exists()


def test_capture_scene_mode_is_explicit_and_matches_full(tmp_path):
    import time
    from forge.proof_display import Session,summarize
    if not shutil.which("blender"):pytest.skip("Blender required")
    g,j=world(tmp_path);revision=j.create(g)
    camera=g.scene_settings()["camera"];camera["position"][0]-=1
    material=next(n.id for n in g.nodes.values() if n.kind=="pbr_material")
    plan={"revision":revision,"width":64,"height":48,"samples":2,"camera_b":camera,
          "edit_patches":[{"op":"set","node":material,"path":["params","roughness"],"value":.3}]}
    scene=Session(j,plan,tmp_path/"scene",process_mode="camera-scene",command=["test"])
    normal=Session(j,plan,tmp_path/"full",process_mode="persistent",command=["test"])
    try:
        scene.open_renderer();normal.open_renderer();normal.prepare_camera()
        with pytest.raises(ValueError,match="only supports"):scene.run("build","fresh",time.perf_counter_ns(),"test")
        a,x=scene.run("view","reuse",time.perf_counter_ns(),"test")
        b,y=normal.run("view","reuse",time.perf_counter_ns(),"test")
        assert x["renderer_mode"]=="camera-scene" and x["renderer_start_seconds"]>0
        assert x["entry_point"].endswith("CameraSceneRenderer.render_camera")
        assert x["result_hash"]==y["result_hash"] and x["projection_hash"]==y["projection_hash"]
        assert summarize(tmp_path/"scene",plan)["renderer_mode"]=="camera-scene"
        with Image.open(a/"result.png") as p,Image.open(b/"result.png") as q:
            np.testing.assert_array_equal(np.asarray(p),np.asarray(q))
    finally:scene.close();normal.close()


def test_loaded_scene_does_not_reread_modified_private_texture(tmp_path):
    if not shutil.which("blender"):pytest.skip("Blender required")
    g,j=world(tmp_path);camera=g.scene_settings()["camera"];camera["position"][0]-=1
    with CameraSceneRenderer(g,j.blobs,width=64,height=48,samples=2) as scene, PersistentRenderer() as full:
        assets=list(scene.root.glob("jobs/*/assets/*.png"))
        assert assets
        for asset in assets:asset.write_bytes(b"corrupted after scene load")
        a=scene.render_camera(camera,tmp_path/"loaded",expected_source_hash=g.source_hash)
        cut=scene.plan_index.projection.cut(camera,expected_source_hash=g.source_hash)
        b=full.render(cut.transaction.graph,j.blobs,tmp_path/"full",width=64,height=48,samples=2)
        assert a["plan_hash"]==b["plan_hash"]
        with Image.open(tmp_path/"loaded"/"canonical.png") as x,Image.open(tmp_path/"full"/"canonical.png") as y:
            np.testing.assert_array_equal(np.asarray(x),np.asarray(y))
