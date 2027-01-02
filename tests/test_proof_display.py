"""Host instrumentation tests, not physical-display evidence."""
import json
import shutil
import time
import pytest
pytest.importorskip("PIL.Image")
from forge.dissection import DissectionJournal
from forge.gltf_streams import bind
from forge.proof_display import Session,validate_plan
from test_mesh_streams import gltf


def fixture(tmp_path):
    root=tmp_path/"source";path,_=gltf(root);j=DissectionJournal(tmp_path/"journal")
    g,_=bind(path,root,j.blobs);rev=j.create(g)
    mat=next(n.id for n in g.nodes.values() if n.kind=="pbr_material")
    p={"revision":rev,"width":64,"height":64,"samples":4,"view_a":[1,-2,1],"view_b":[-1,-2,1],
       "edit_patches":[{"op":"set","node":mat,"path":["params","base_color"],"value":[0,0,0,1]}]}
    return j,p


def test_plan_and_reuse_require_real_prior_graph(tmp_path):
    j,p=fixture(tmp_path);s=Session(j,p,tmp_path/"runs",command=["test"])
    with pytest.raises(ValueError,match="prior"):s.run("build","reuse",time.perf_counter_ns(),"test")
    for change in ({"width":0},{"view_b":p["view_a"]},{"edit_patches":[]},{"revision":"bad"}):
        with pytest.raises(ValueError):validate_plan(dict(p,**change))
    logs=list((tmp_path/"runs").glob("*/run.json"))
    assert len(logs)==1 and json.loads(logs[0].read_text())["status"]=="failed"


def test_real_renderer_produces_fresh_results_and_unattested_logs(tmp_path):
    blender=shutil.which("blender")
    if not blender:pytest.skip("real Blender not installed")
    j,p=fixture(tmp_path);s=Session(j,p,tmp_path/"runs",blender=blender,command=["test-runner"])
    first,a=s.run("build","fresh",time.perf_counter_ns(),"test")
    second,b=s.run("edit","reuse",time.perf_counter_ns(),"test")
    third,c=s.run("view","reuse",time.perf_counter_ns(),"test")
    assert len({a["run_id"],b["run_id"],c["run_id"]})==3
    assert a["source_hash"]==b["source_hash"] and b["result_hash"]!=b["source_hash"]
    assert c["view"]==p["view_b"] and b["graph_reused"]>0
    assert a["physical_verified"] is False and a["physical_visible_ns"] is None
    log=s.mark_ui_submitted(second,b,time.perf_counter_ns(),log_visible=True)
    assert log["ui_submitted_host_ns"]>=log["host_render_done_ns"]
    assert json.loads((second/"run.json").read_text())==log
    assert (first/"result.png").is_file() and (third/"result.png").is_file()


def test_host_summary_rejects_tampered_results(tmp_path):
    from forge.proof_display import summarize
    j,p=fixture(tmp_path);s=Session(j,p,tmp_path/"runs",command=["test"])
    blender=shutil.which("blender")
    if not blender:pytest.skip("real Blender not installed")
    s.blender=blender
    folder,log=s.run("build","fresh",time.perf_counter_ns(),"test")
    s.mark_ui_submitted(folder,log,time.perf_counter_ns(),log_visible=True)
    result=summarize(tmp_path/"runs",p)
    assert result["cohorts"]["build_fresh"]["runs"]==1 and not result["physical_verified"]
    (folder/"result.png").write_bytes(b"changed")
    with pytest.raises(ValueError,match="hash"):summarize(tmp_path/"runs",p)
