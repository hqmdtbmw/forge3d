from dataclasses import replace
import copy
from types import MappingProxyType
import pytest

from forge.fast_camera import CameraCheckpoint,audit
from forge.kernel_transactions import camera_cut
from forge.scenegraph import compile_graph
from forge.scenegraph_edits import graph_document
from test_camera_pbr import world


def test_fast_camera_matches_full_replay_and_preserves_parts(tmp_path):
    graph,_=world(tmp_path);index=CameraCheckpoint(graph)
    for i in range(1,11):
        cam=graph.scene_settings()["camera"];cam["position"][0]-=i/10
        fast,stats=index.cut(cam,expected_source_hash=graph.source_hash)
        full=camera_cut(graph,cam)
        assert fast.graph.source_hash==full.graph.source_hash
        assert all(fast.graph.nodes[k].content_hash==full.graph.nodes[k].content_hash for k in graph.nodes)
        assert audit(graph,fast)["verified"]
        assert stats["nodes_rehashed"]==2 and stats["nodes_reused"]==len(graph.nodes)-2
        assert stats["source_hash_bytes_updated"]<=stats["checkpoint_source_bytes"]


def test_transitive_camera_dependents_are_rehashed(tmp_path):
    graph,_=world(tmp_path);doc=graph_document(graph)
    doc["nodes"].append({"id":"intent","kind":"intelligence",
        "params":{"role":"director","objectives":["keep subject in frame"]},"inputs":["camera.main"]})
    next(n for n in doc["nodes"] if n["id"]=="world")["inputs"].append("intent")
    graph=compile_graph(doc);index=CameraCheckpoint(graph)
    cam=graph.scene_settings()["camera"];cam["position"][0]+=1
    fast,stats=index.cut(cam,expected_source_hash=graph.source_hash,parent_receipt="a"*64)
    assert stats["nodes_rehashed"]==3
    assert audit(graph,fast)["verified"]
    assert fast.graph.nodes["intent"].content_hash!=graph.nodes["intent"].content_hash


def test_reject_invalid_stale_and_forged_checkpoints(tmp_path):
    graph,_=world(tmp_path);index=CameraCheckpoint(graph);cam=graph.scene_settings()["camera"]
    with pytest.raises(ValueError,match="no effect"):index.cut(cam,expected_source_hash=graph.source_hash)
    cam["position"][0]+=1
    with pytest.raises(ValueError,match="stale"):index.cut(cam,expected_source_hash="0"*64)
    with pytest.raises(ValueError,match="parent"):index.cut(cam,expected_source_hash=graph.source_hash,parent_receipt="bad")
    with pytest.raises(ValueError,match="representation"):index.cut({"position":[1,2,3]},expected_source_hash=graph.source_hash)
    bad=copy.deepcopy(cam);bad["up"]=bad["position"];bad["look_at"]=[0,0,0]
    with pytest.raises(ValueError):index.cut(bad,expected_source_hash=graph.source_hash)
    nodes=dict(graph.nodes);k=graph.world_ids()["camera"];nodes[k]=replace(nodes[k],content_hash="0"*64)
    forged=replace(graph,nodes=MappingProxyType(nodes))
    with pytest.raises(ValueError,match="clean compilation"):CameraCheckpoint(forged)


def test_capture_preparation_is_explicit_and_receipt_is_replayable(tmp_path):
    import shutil,time
    from forge.proof_display import Session
    if not shutil.which("blender"):pytest.skip("Blender required")
    graph,j=world(tmp_path);rev=j.create(graph)
    cam=graph.scene_settings()["camera"];cam["position"][0]-=1
    mat=next(n.id for n in graph.nodes.values() if n.kind=="pbr_material")
    plan={"revision":rev,"width":64,"height":48,"samples":2,"camera_b":cam,
          "edit_patches":[{"op":"set","node":mat,"path":["params","roughness"],"value":.3}]}
    s=Session(j,plan,tmp_path/"runs",command=["test"])
    prep=s.prepare_camera()
    try:
        _,log=s.run("view","reuse",time.perf_counter_ns(),"test")
        assert log["camera_compile"]=="checkpoint-projection"
        assert log["camera_checkpoint_preparation_seconds"]==prep
        assert not log["camera_checkpoint_prepared_inside_trigger"]
        assert log["physical_timed_instant"]=="FAIL"
        from forge.kernel_transactions import replay
        assert replay(graph,[log["camera_transaction"]]).source_hash==log["result_hash"]
    finally:s.close()


@pytest.mark.parametrize("camera_id",["aardvark.camera","m.camera","zzz.camera"])
def test_canonical_hash_at_different_sorted_positions_and_unicode(tmp_path,camera_id):
    graph,_=world(tmp_path);doc=graph_document(graph)
    for node in doc["nodes"]:
        if node["id"]=="camera.main":node["id"]=camera_id
        node["inputs"]=[camera_id if x=="camera.main" else x for x in node["inputs"]]
    doc["nodes"].append({"id":"intent","kind":"intelligence",
        "params":{"role":"director","objectives":["café 水"]},"inputs":[camera_id]})
    next(n for n in doc["nodes"] if n["id"]=="world")["inputs"].append("intent")
    graph=compile_graph(doc);index=CameraCheckpoint(graph)
    camera=graph.scene_settings()["camera"];camera["position"][0]+=1
    fast,_=index.cut(camera,expected_source_hash=graph.source_hash)
    assert audit(graph,fast)["verified"]
