import shutil
from pathlib import Path
import numpy as np
import pytest
Image=pytest.importorskip("PIL.Image")

from forge import blender_pbr
from forge.camera_plan_checkpoint import CameraPlanCheckpoint
from forge.camera_projection_checkpoint import audit_projection
from forge.persistent_pbr import PersistentRenderer
from test_camera_pbr import world


def test_camera_plan_matches_clean_staging_and_copies_when_link_unavailable(tmp_path,monkeypatch):
    g,j=world(tmp_path)
    with CameraPlanCheckpoint(g,j.blobs,width=64,height=48,samples=2) as index:
        camera=g.scene_settings()["camera"];camera["position"][0]-=1
        cut=index.stage_cut(camera,tmp_path/"linked",expected_source_hash=g.source_hash)
        clean=blender_pbr.stage(cut.projected.projection,j.blobs,tmp_path/"clean",width=64,height=48,samples=2)
        assert cut.plan==clean and cut.work["asset_bytes_linked"]>0
        assert audit_projection(g,cut.projected,j.blobs)["verified"]
        def no_link(*a,**k):raise OSError("hardlinks unavailable")
        monkeypatch.setattr("forge.camera_plan_checkpoint.os.link",no_link)
        copied=index.stage_cut(camera,tmp_path/"copied",expected_source_hash=g.source_hash)
        assert copied.plan==clean and copied.work["asset_bytes_copied"]>0
        with pytest.raises(ValueError,match="stale"):
            index.stage_cut(camera,tmp_path/"stale",expected_source_hash="0"*64)
        assert not (tmp_path/"stale").exists()


def test_real_camera_render_matches_full_staging(tmp_path):
    if not shutil.which("blender"):pytest.skip("Blender required")
    g,j=world(tmp_path);camera=g.scene_settings()["camera"];camera["position"][0]-=1
    with CameraPlanCheckpoint(g,j.blobs,width=64,height=48,samples=2) as index:
        with PersistentRenderer() as renderer:
            fast=index.render_cut(renderer,camera,tmp_path/"fast",expected_source_hash=g.source_hash)
            full_graph=index.projection.cut(camera,expected_source_hash=g.source_hash).projection
            full=renderer.render(full_graph,j.blobs,tmp_path/"full",width=64,height=48,samples=2)
            assert fast["plan_hash"]==full["plan_hash"] and fast["process_id"]==full["process_id"]
            with Image.open(tmp_path/"fast"/"canonical.png") as a,Image.open(tmp_path/"full"/"canonical.png") as b:
                np.testing.assert_array_equal(np.asarray(a),np.asarray(b))
            assert fast["physical_timed_instant"]=="FAIL"


def test_corrupt_cached_asset_fails_closed(tmp_path):
    if not shutil.which("blender"):pytest.skip("Blender required")
    g,j=world(tmp_path);camera=g.scene_settings()["camera"];camera["position"][0]-=1
    with CameraPlanCheckpoint(g,j.blobs,width=64,height=48,samples=2) as index:
        asset=next((index.root/"base"/"assets").glob("*.npz"))
        asset.write_bytes(b"corrupted")
        with PersistentRenderer() as renderer:
            with pytest.raises(RuntimeError,match="worker failed"):
                index.render_cut(renderer,camera,tmp_path/"bad",expected_source_hash=g.source_hash)
            assert renderer.broken and not (tmp_path/"bad").exists()


def test_capture_host_prestaged_plan_matches_fresh_path(tmp_path):
    import time
    from forge.proof_display import Session
    if not shutil.which("blender"):pytest.skip("Blender required")
    graph,j=world(tmp_path);revision=j.create(graph)
    camera=graph.scene_settings()["camera"];camera["position"][0]-=1
    material=next(n.id for n in graph.nodes.values() if n.kind=="pbr_material")
    plan={"revision":revision,"width":64,"height":48,"samples":2,"camera_b":camera,
          "edit_patches":[{"op":"set","node":material,"path":["params","roughness"],"value":.3}]}
    s=Session(j,plan,tmp_path/"runs",process_mode="persistent",command=["test"])
    try:
        s.open_renderer();seconds=s.prepare_render_plan()
        a,fast=s.run("view","reuse",time.perf_counter_ns(),"test")
        b,full=s.run("view","fresh",time.perf_counter_ns(),"test")
        assert fast["asset_staging"]=="checkpoint-hardlink-or-copy" and full["asset_staging"]=="full"
        assert fast["render_plan_preparation_seconds"]==seconds
        assert fast["asset_work"]["asset_bytes_linked"]+fast["asset_work"]["asset_bytes_copied"]>0
        assert fast["entry_point"].endswith("CameraPlanCheckpoint.render_cut")
        assert fast["projection_hash"]==full["projection_hash"] and fast["result_hash"]==full["result_hash"]
        with Image.open(a/"result.png") as x,Image.open(b/"result.png") as y:
            np.testing.assert_array_equal(np.asarray(x),np.asarray(y))
    finally:s.close()


def test_mutated_plan_and_existing_output_are_not_overwritten(tmp_path):
    g,j=world(tmp_path);existing=tmp_path/"existing";existing.mkdir();(existing/"keep").write_text("keep")
    with CameraPlanCheckpoint(g,j.blobs,width=64,height=48,samples=2) as index:
        camera=g.scene_settings()["camera"];camera["position"][0]-=1
        with pytest.raises(FileExistsError):index.stage_cut(camera,existing,expected_source_hash=g.source_hash)
        index.base_plan["payload"]["config"]["samples"]=1
        with pytest.raises(ValueError,match="modified"):
            index.stage_cut(camera,tmp_path/"bad",expected_source_hash=g.source_hash)
    assert (existing/"keep").read_text()=="keep" and not (tmp_path/"bad").exists()
