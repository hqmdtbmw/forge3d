import json
import shutil
import time

import numpy as np
import pytest
Image=pytest.importorskip("PIL.Image")

from forge import blender_pbr
from forge.dissection import DissectionJournal
from forge.gltf_streams import bind
from forge.kernel_transactions import commit
from forge.persistent_pbr import PersistentRenderer
from test_mesh_streams import gltf


def asset(tmp_path):
    root=tmp_path/"source";path,_=gltf(root);j=DissectionJournal(tmp_path/"journal")
    graph,_=bind(path,root,j.blobs)
    mat=next(n.id for n in graph.nodes.values() if n.kind=="pbr_material")
    edited=commit(graph,[{"op":"set","node":mat,"path":["params","roughness"],"value":.14}],
                  expected_source_hash=graph.source_hash).graph
    return graph,edited,j


def pixels(path):
    with Image.open(path) as im:return np.asarray(im.convert("RGBA")).copy()


def test_warm_process_matches_fresh_render_for_each_revision(tmp_path):
    blender=shutil.which("blender")
    if not blender:pytest.skip("real Blender required")
    graph,edited,j=asset(tmp_path)
    with PersistentRenderer(blender=blender) as server:
        pid=server.process.pid
        a=server.render(graph,j.blobs,tmp_path/"warm-a",width=64,height=48,samples=4)
        b=server.render(edited,j.blobs,tmp_path/"warm-b",width=64,height=48,samples=4)
        assert a["process_id"]==b["process_id"]==pid
        assert (a["job_index"],b["job_index"])==(1,2)
        assert a["source_hash"]!=b["source_hash"]
        assert b["scene_cache"].startswith("none;") and b["frame_cache"]=="none"
        assert b["physical_timed_instant"]==b["realism"]=="FAIL"
        assert a["stage_plus_roundtrip_seconds"]>=a["stage_seconds"]>0 and b["roundtrip_seconds"]>0
    cold=blender_pbr.render(edited,j.blobs,tmp_path/"cold",blender=blender,width=64,height=48,samples=4)
    np.testing.assert_array_equal(pixels(tmp_path/"warm-b"/"canonical.png"),
                                  pixels(tmp_path/"cold"/"canonical.png"))
    assert b["plan_hash"]==cold["plan_hash"]


def test_invalid_server_command_cannot_escape_session(tmp_path):
    blender=shutil.which("blender")
    if not blender:pytest.skip("real Blender required")
    with PersistentRenderer(blender=blender) as server:
        server.process.stdin.write(b'{"op":"render","id":"../outside"}\n')
        server.process.stdin.flush()
        assert server.process.wait(timeout=20)!=0
        with pytest.raises(RuntimeError,match="not available"):
            server.render(None,None,tmp_path/"never")
    assert not (tmp_path/"outside").exists() and not (tmp_path/"never").exists()


def test_failed_stage_poisoned_session_does_not_publish(tmp_path):
    blender=shutil.which("blender")
    if not blender:pytest.skip("real Blender required")
    graph,_,j=asset(tmp_path)
    with PersistentRenderer(blender=blender) as server:
        with pytest.raises(ValueError):
            server.render(graph,j.blobs,tmp_path/"bad",width=1)
        assert server.broken and not (tmp_path/"bad").exists()
        with pytest.raises(RuntimeError,match="not available"):
            server.render(graph,j.blobs,tmp_path/"retry")


def test_worker_receipt_cannot_swap_plan_or_image(tmp_path):
    graph,_,j=asset(tmp_path)
    plan=blender_pbr.stage(graph,j.blobs,tmp_path/"stage",width=64,height=48,samples=2)
    root=tmp_path/"stage"
    (root/"worker.json").write_text(json.dumps({"plan_hash":"0"*64,"images":{}}))
    with pytest.raises(ValueError,match="plan binding"):blender_pbr.verify_worker_result(plan,root)
    (root/"worker.json").write_text(json.dumps({"plan_hash":plan["hash"],"images":{"canonical.png":"0"*64}}))
    (root/"canonical.png").write_bytes(b"not a render")
    with pytest.raises(ValueError,match="image hash"):blender_pbr.verify_worker_result(plan,root)


def test_studio_persistent_process_is_opt_in_and_closed(tmp_path):
    blender=shutil.which("blender")
    if not blender:pytest.skip("real Blender required")
    import base64
    from forge.dissection_assets import archive_graph
    from forge.scenegraph_edits import graph_document
    from forge.studio_mcp import Studio
    from test_camera_pbr import world
    graph,j=world(tmp_path);cat=archive_graph(graph,(),j.blobs)
    assets={h:base64.b64encode(j.blobs.verify(h,n).read_bytes()).decode()
            for h,n in cat["objects"].items()}
    studio=Studio(tmp_path/"studio",blender)
    try:
        project=studio.call("forge_studio_open",{"scene":graph_document(graph),"assets":assets})
        args={"project":project["project"],"revision":project["revision"],
              "config":{"process":"persistent","samples":2}}
        a=studio.call("forge_studio_render",args)
        b=studio.call("forge_studio_render",args)
        assert a["receipt"]["process_id"]==b["receipt"]["process_id"]
        assert b["receipt"]["job_index"]==2 and b["receipt"]["camera_id"]=="camera.main"
        assert b["receipt"]["projection_check"]["in_frame_scene_samples"]>0
        with pytest.raises(ValueError,match="process"):
            studio.call("forge_studio_render",dict(args,config={"process":"unknown"}))
    finally:studio.close()
    assert studio.renderer is None


def test_session_job_budget_and_serial_lock(tmp_path):
    blender=shutil.which("blender")
    if not blender:pytest.skip("real Blender required")
    graph,_,j=asset(tmp_path)
    with PersistentRenderer(blender=blender,max_jobs=1) as server:
        server.lock.acquire()
        try:
            with pytest.raises(RuntimeError,match="busy"):server.render(graph,j.blobs,tmp_path/"busy")
        finally:server.lock.release()
        server.render(graph,j.blobs,tmp_path/"once",width=32,height=32,samples=1)
        with pytest.raises(RuntimeError,match="budget"):server.render(graph,j.blobs,tmp_path/"twice")


def test_capture_host_distinguishes_prestarted_process_and_rejects_mixed_logs(tmp_path):
    blender=shutil.which("blender")
    if not blender:pytest.skip("real Blender required")
    from forge.proof_display import Session,summarize
    from test_camera_pbr import world
    graph,j=world(tmp_path);revision=j.create(graph)
    camera=graph.scene_settings()["camera"];camera["position"]=[.5,3.8,7.]
    mat=next(n.id for n in graph.nodes.values() if n.kind=="pbr_material")
    plan={"revision":revision,"width":64,"height":48,"samples":2,"camera_b":camera,
          "edit_patches":[{"op":"set","node":mat,"path":["params","roughness"],"value":.3}]}
    session=Session(j,plan,tmp_path/"runs",blender=blender,process_mode="persistent",command=["test"])
    try:
        with pytest.raises(ValueError,match="started before"):
            session.run("build","fresh",time.perf_counter_ns(),"test")
        session.open_renderer()
        a,x=session.run("build","fresh",time.perf_counter_ns(),"test")
        b,y=session.run("view","reuse",time.perf_counter_ns(),"test")
        assert x["renderer_mode"]==y["renderer_mode"]=="persistent"
        assert x["renderer_start_seconds"]>0 and y["physical_visible_ns"] is None
        assert summarize(tmp_path/"runs",plan)["renderer_mode"]=="persistent"
        log=json.loads((a/"run.json").read_text());log["renderer_mode"]="fresh"
        (a/"run.json").write_text(json.dumps(log))
        with pytest.raises(ValueError,match="mixed renderer"):summarize(tmp_path/"runs",plan)
    finally:session.close()
