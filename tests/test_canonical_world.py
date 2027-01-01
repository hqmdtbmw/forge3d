import copy
import json
import math
from pathlib import Path
import numpy as np
import pytest

from forge.scenegraph import compile_graph
from forge.graph_render import GraphScene, preview
from forge.kernel_transactions import advance_world, camera_cut, commit, replay, zoom
from forge.semantic_domains import sample_motion
from forge.world_runtime import evaluate_world

EXAMPLE=Path(__file__).resolve().parents[1]/"examples/canonical-world.json"

def document():
    return json.loads(EXAMPLE.read_text())

def node(d,ident):
    return next(n for n in d["nodes"] if n["id"]==ident)

def test_one_graph_drives_scene_and_live_contact_without_baking_parts():
    g=compile_graph(document())
    result=advance_world(g,.1)
    assert result.graph.source_hash!=g.source_hash
    assert "body.instance" in result.graph.reused and "coat.instance" in result.graph.reused
    frame=evaluate_world(result.graph)
    assert frame.source_hash==result.graph.source_hash
    assert frame.projection.nodes["body.instance"].artifact.translation[1]==pytest.approx(2-.5*9.81*.1**2)
    assert frame.projection.nodes["coat.instance"].artifact.translation[1]==pytest.approx(2-.5*9.81*.1**2)
    assert result.graph.nodes["body.instance"].artifact.translation==(0,2,0)
    assert result.graph.nodes["coat.instance"].inputs[1]=="coat.material"
    assert GraphScene(result.graph).evaluation.source_hash==result.graph.source_hash
    assert np.isfinite(preview(GraphScene(result.graph))).all()

def test_replay_is_atomic_and_detects_tampering_reorder_and_wrong_anchor():
    g=compile_graph(document()); a=advance_world(g,.1)
    b=zoom(a.graph,2,parent_receipt=a.receipt["receipt_hash"])
    out=replay(g,[a.receipt,b.receipt],expected_head=b.receipt["receipt_hash"])
    assert out.source_hash==b.graph.source_hash
    bad=copy.deepcopy(a.receipt);bad["patches"][0]["value"]=9
    with pytest.raises(ValueError,match="hash mismatch"):replay(g,[bad])
    with pytest.raises(ValueError,match="chain"):replay(g,[b.receipt,a.receipt])
    with pytest.raises(ValueError,match="anchor"):replay(g,[a.receipt],expected_head="0"*64)
    with pytest.raises(ValueError,match="stale"):commit(g,[],expected_source_hash="0"*64)
    with pytest.raises(ValueError):commit(g,[{"op":"set","node":"world","path":["params","time_seconds"],"value":-1}],expected_source_hash=g.source_hash)
    assert g.nodes["world"].spec()["params"]["time_seconds"]==0

def test_camera_cut_zoom_and_edit_preserve_other_nodes():
    g=compile_graph(document()); cam=g.nodes["camera.main"].spec()["params"]
    cam["position"]=[10,4,8]
    cut=camera_cut(g,cam)
    assert cut.graph.scene_settings()["camera"]["position"]==[10,4,8]
    assert cut.graph.nodes["body.geometry"].content_hash==g.nodes["body.geometry"].content_hash
    change=commit(cut.graph,[{"op":"set","node":"coat.instance","path":["params","translation"],
                             "value":[1,2,0]}],expected_source_hash=cut.graph.source_hash)
    assert change.graph.scene_settings()["camera"]==cam
    close=zoom(change.graph,4)
    assert close.graph.scene_settings()["camera"]["fov_deg"]<cam["fov_deg"]
    assert close.graph.scene_settings()["camera"]["position"]==cam["position"]
    with pytest.raises(ValueError):zoom(g,0)

def test_reject_duplicate_or_unbound_parts_and_legacy_settings():
    d=document();node(d,"coat")["inputs"][0]="body.instance"
    with pytest.raises(ValueError,match="separate instances"):compile_graph(d)
    d=document();node(d,"stage")["inputs"].remove("coat.instance")
    with pytest.raises(ValueError,match="missing or multiply owned"):compile_graph(d)
    d=document();d["settings"]={"environment":[1,1,1]}
    with pytest.raises(ValueError,match="duplicate legacy"):compile_graph(d)
    d=document();d["nodes"].append({"id":"orphan","kind":"environment","params":{"radiance":[1,1,1]},"inputs":[]})
    with pytest.raises(ValueError,match="unbound domain"):compile_graph(d)

def test_motion_is_sampled_but_never_faked_as_deformation():
    d=document()
    d["nodes"].append({"id":"walk","kind":"motion","params":{"duration":1,"tracks":[
        {"joint":"root","keys":[{"time":0,"translation":[0,0,0],"rotation":[0,0,0,1]},
                                 {"time":1,"translation":[2,0,0],"rotation":[0,1,0,0]}]}]},"inputs":["rig"]})
    node(d,"character")["inputs"].append("walk")
    g=compile_graph(d)
    pose=sample_motion(g,"walk",.5)["root"]
    assert pose["translation"]==pytest.approx([1,0,0])
    assert pose["rotation"]==pytest.approx([0,math.sqrt(.5),0,math.sqrt(.5)])
    with pytest.raises(ValueError,match="skin deformation"):evaluate_world(g)
    assert "walk" in evaluate_world(g,strict=False).poses
    node(d,"walk")["params"]["tracks"][0]["joint"]="missing"
    with pytest.raises(ValueError,match="unknown rig joint"):compile_graph(d)

def test_unsupported_physics_fails_instead_of_freezing():
    d=document();node(d,"contact")["params"]["solver"]="other.solver"
    with pytest.raises(ValueError,match="unsupported executable solver"):
        GraphScene(compile_graph(d))
    d=document();node(d,"body.instance")["params"]["translation"]=[0,0,0]
    with pytest.raises(ValueError,match="below ground"):evaluate_world(compile_graph(d))

def test_engine_camera_edit_targets_world_nodes_not_legacy_settings():
    from forge.graph_actions import settings_patches
    from forge.render import Camera
    from forge.engine_scene import to_engine_scene
    g=compile_graph(document()); before,_=to_engine_scene(g)
    import copy
    after=copy.copy(before);after.camera=Camera(position=(4,3,6),look_at=(0,1,0),width=64,height=48)
    patches=settings_patches(before,after,g)
    assert all(p["node"]=="camera.main" for p in patches)
    result=commit(g,patches,expected_source_hash=g.source_hash)
    assert result.graph.scene_settings()["camera"]["position"]==[4,3,6]


def test_contact_projection_matches_independent_closed_form():
    from forge.reference.drop import bouncing_sphere_height
    g=compile_graph(document())
    for t in (.1,.8,1.5,4.):
        step=advance_world(g,t)
        projected=evaluate_world(step.graph).projection
        y=projected.nodes["body.instance"].artifact.translation[1]
        expected=float(bouncing_sphere_height(np.array([t]),2.,.5,.7,9.81)[0])
        assert y==pytest.approx(expected,abs=1e-8)
        assert projected.nodes["coat.instance"].artifact.translation[1]==pytest.approx(y)
        assert y>=.5-1e-9


def test_duplicate_physics_owner_and_invalid_rig_are_rejected():
    d=document()
    d["nodes"].append({"id":"contact2","kind":"physics","params":copy.deepcopy(node(d,"contact")["params"]),
                       "inputs":["body.instance","floor.instance"]})
    node(d,"world")["inputs"].append("contact2")
    with pytest.raises(ValueError,match="multiple physics owners"):compile_graph(d)
    d=document()
    d["nodes"].append({"id":"rig2","kind":"rig","params":copy.deepcopy(node(d,"rig")["params"]),"inputs":[]})
    node(d,"coat")["inputs"][1]="rig2"
    with pytest.raises(ValueError,match="different rig"):compile_graph(d)


def test_replay_rejects_rehashed_wrong_result():
    from forge.scenegraph import digest
    g=compile_graph(document()); r=advance_world(g,.1).receipt
    r["result_hash"]="0"*64
    r["receipt_hash"]=digest({k:v for k,v in r.items() if k!="receipt_hash"})
    with pytest.raises(ValueError,match="result does not match"):replay(g,[r])


def test_runtime_lowering_is_live_and_authoring_lowering_is_explicit():
    from forge.engine_scene import to_engine_scene
    d=document()
    coat=node(d,"coat.geometry")
    coat["kind"]="sphere";coat["params"]={"center":[0,0,0],"radius":.4}
    g=advance_world(compile_graph(d),.1).graph
    live,ids=to_engine_scene(g,native_only=True)
    authored,auth_ids=to_engine_scene(g,native_only=True,authoring=True)
    assert ids==auth_ids
    assert live.spheres[0].center[1]==pytest.approx(2-.5*9.81*.1**2)
    assert authored.spheres[0].center[1]==2
