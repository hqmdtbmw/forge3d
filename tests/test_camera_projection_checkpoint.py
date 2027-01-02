import pytest
from forge.camera_projection_checkpoint import CameraProjectionCheckpoint,audit_projection
from forge.kernel_transactions import advance_world
from forge.scenegraph import compile_graph
from test_canonical_world import document
from test_character_pbr import character


def test_live_physics_projection_matches_full_evaluation():
    graph=advance_world(compile_graph(document()),.8).graph
    index=CameraProjectionCheckpoint(graph,None)
    cam=graph.scene_settings()["camera"];cam["position"]=[-4,3,6]
    cut=index.cut(cam,expected_source_hash=graph.source_hash)
    assert audit_projection(graph,cut,None)["verified"]
    assert cut.projection.nodes["body.instance"] is index.base_projection.nodes["body.instance"]
    assert cut.projection.settings()["camera"]==cam
    assert cut.work["projection_nodes_reused"]==len(index.base_projection.nodes)
    assert cut.transaction.graph.nodes["world"].spec()["params"]["time_seconds"]==.8


def test_skinned_animated_projection_matches_full_world_evaluation(character):
    graph,j=character;index=CameraProjectionCheckpoint(graph,j.blobs)
    cam=graph.scene_settings()["camera"];cam["position"]=[-2,2,4]
    cut=index.cut(cam,expected_source_hash=graph.source_hash)
    assert audit_projection(graph,cut,j.blobs)["verified"]
    assert cut.projection.source_hash!=index.base_projection.source_hash
    for k in index.base_projection.nodes:
        assert cut.projection.nodes[k] is index.base_projection.nodes[k]
    with pytest.raises(ValueError,match="stale"):
        index.cut(cam,expected_source_hash="0"*64)


def test_audit_rejects_forged_projection_and_stale_camera(tmp_path):
    from dataclasses import replace
    from types import MappingProxyType
    from test_camera_pbr import world
    graph,j=world(tmp_path);index=CameraProjectionCheckpoint(graph,j.blobs)
    camera=graph.scene_settings()["camera"];camera["position"][0]+=1
    cut=index.cut(camera,expected_source_hash=graph.source_hash)
    nodes=dict(cut.projection.nodes);key=next(iter(nodes))
    nodes[key]=replace(nodes[key],content_hash="0"*64)
    forged=replace(cut,projection=replace(cut.projection,nodes=MappingProxyType(nodes)))
    with pytest.raises(ValueError,match="projection differs"):audit_projection(graph,forged,j.blobs)


def test_actual_blender_pixels_match_full_world_projection(tmp_path):
    import shutil
    import numpy as np
    from PIL import Image
    from forge import blender_pbr
    from forge.kernel_transactions import camera_cut
    from forge.world_runtime import evaluate_world
    from test_camera_pbr import world
    blender=shutil.which("blender")
    if not blender:pytest.skip("Blender required")
    graph,j=world(tmp_path);index=CameraProjectionCheckpoint(graph,j.blobs)
    camera=graph.scene_settings()["camera"];camera["position"]=[.5,3.8,7.]
    fast=index.cut(camera,expected_source_hash=graph.source_hash)
    full=evaluate_world(camera_cut(graph,camera).graph,blobs=j.blobs).projection
    a=blender_pbr.render(fast.projection,j.blobs,tmp_path/"fast",blender=blender,width=64,height=48,samples=2)
    b=blender_pbr.render(full,j.blobs,tmp_path/"full",blender=blender,width=64,height=48,samples=2)
    assert a["plan_hash"]==b["plan_hash"]
    with Image.open(tmp_path/"fast"/"canonical.png") as x,Image.open(tmp_path/"full"/"canonical.png") as y:
        np.testing.assert_array_equal(np.asarray(x),np.asarray(y))
