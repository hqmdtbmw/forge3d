"""Rig/garment kernel regression; not anatomical or cloth-physics proof."""
import copy
import math
import shutil

import numpy as np
import pytest

from forge.scenegraph import compile_graph
from forge.scenegraph_edits import graph_document
from forge.skin_kernel import auto_bind, deform, evaluate, motion_gate
from forge.world_runtime import evaluate_world


def fixture():
    def n(id,kind,params,inputs=()):
        return {"id":id,"kind":kind,"params":params,"inputs":list(inputs)}
    def geom(vertices,triangles,ids):
        return {"vertices":vertices,"triangles":triangles,"vertex_ids":ids,
                "face_ids":["f"+str(i) for i in range(len(triangles))]}
    body=geom([[0,0,0],[1,0,0],[0,1,0],[0,0,1]],
              [[0,2,1],[0,1,3],[0,3,2],[1,2,3]],["b0","b1","b2","b3"])
    cloth=geom([[0,0,.1],[1,0,.1],[1,1,.1],[0,1,.1]],
               [[0,1,2],[0,2,3]],["c0","c1","c2","c3"])
    panel_a={"id":"front","points":[{"id":"a","xy":[0,0]},{"id":"b","xy":[1,0]},
             {"id":"c","xy":[1,1]}],"triangles":[["a","b","c"]],
             "vertex_map":{"a":"c0","b":"c1","c":"c2"}}
    panel_b={"id":"back","points":[{"id":"a","xy":[0,0]},{"id":"c","xy":[1,1]},
             {"id":"d","xy":[0,1]}],"triangles":[["a","c","d"]],
             "vertex_map":{"a":"c0","c":"c2","d":"c3"}}
    pattern={"units":"metres","tolerance_m":.001,"panels":[panel_a,panel_b],
             "seams":[{"id":"diagonal","a":{"panel":"front","edge":["a","c"]},
                       "b":{"panel":"back","edge":["a","c"]},"ease_m":0}]}
    rig={"joints":[{"id":"root","parent":None,"translation":[0,0,0],"rotation":[0,0,0,1]},
                   {"id":"arm","parent":"root","translation":[0,1,0],"rotation":[0,0,0,1]}]}
    motion={"duration":1,"tracks":[{"joint":"root","keys":[
        {"time":0,"translation":[0,0,0],"rotation":[0,0,0,1]},
        {"time":1,"translation":[1,0,0],"rotation":[0,0,0,1]}]}]}
    doc={"version":1,"nodes":[
        n("body.geom","mesh",body),n("cloth.geom","surface",cloth),
        n("skin.mat","material",{"albedo":[.5,.3,.2]}),
        n("cloth.mat","material",{"albedo":[.1,.2,.8]}),
        n("body.inst","instance",{"translation":[0,0,0]},["body.geom","skin.mat"]),
        n("cloth.inst","instance",{"translation":[0,0,0]},["cloth.geom","cloth.mat"]),
        n("stage","group",{},["body.inst","cloth.inst"]),
        n("rig","rig",rig),n("walk","motion",motion,["rig"]),
        n("cut","pattern",pattern,["cloth.geom"]),
        n("body","body",{},["body.inst","rig"]),
        n("shirt","garment",{},["cloth.inst","rig","cut"]),
        n("character","character",{},["body","shirt","walk"]),
        n("camera","camera",{"position":[2,2,4],"look_at":[0,0,0],"up":[0,1,0],
                             "fov_deg":40,"width":64,"height":48}),
        n("sky","environment",{"radiance":[1,1,1]}),
        n("world","world",{"time_seconds":.5},["stage","camera","sky","character"])],
        "outputs":["world"]}
    base=compile_graph(doc)
    for inst,part in (("body.inst","body"),("cloth.inst","shirt")):
        skin=auto_bind(base,inst,"rig",part+".skin",influences=2)
        doc["nodes"].append(skin)
        p=next(x for x in doc["nodes"] if x["id"]==part)
        p["inputs"].insert(2,skin["id"])
    return compile_graph(doc)


def test_skin_pose_projection_keeps_garment_and_body_separate():
    g=fixture();before=g.source_hash
    body=g.nodes["body.geom"].spec()["params"]["vertices"]
    cloth=g.nodes["cloth.geom"].spec()["params"]["vertices"]
    np.testing.assert_allclose(evaluate(g,"body.skin","walk",.5),np.array(body)+[.5,0,0],atol=1e-12)
    np.testing.assert_allclose(evaluate(g,"shirt.skin","walk",.5),np.array(cloth)+[.5,0,0],atol=1e-12)
    frame=evaluate_world(g)
    assert set(frame.deformed_parts)=={"body","shirt"} and len(frame.poses)==1
    assert frame.deformed_parts["body"]["projected_geometry"]!=frame.deformed_parts["shirt"]["projected_geometry"]
    for part,source in (("body",body),("shirt",cloth)):
        geom=frame.deformed_parts[part]["projected_geometry"]
        np.testing.assert_allclose(frame.projection.nodes[geom].spec()["params"]["vertices"],
                                   np.array(source)+[.5,0,0],atol=1e-12)
    assert g.source_hash==before
    assert motion_gate(g,"shirt.skin","walk",[0,.25,.5,1],max_step_m=.51)["passed"]
    assert not motion_gate(g,"shirt.skin","walk",[0,1],max_step_m=.1)["passed"]


def test_binding_and_pattern_reject_missing_or_wrong_identity():
    g=fixture()
    for change in ("missing-weight","unknown-joint","bad-sum","wrong-instance","seam-length","wrong-map"):
        doc=graph_document(g);nodes={n["id"]:n for n in doc["nodes"]}
        if change=="missing-weight":del nodes["shirt.skin"]["params"]["weights"]["c0"]
        elif change=="unknown-joint":nodes["shirt.skin"]["params"]["weights"]["c0"]=[{"joint":"missing","weight":1}]
        elif change=="bad-sum":nodes["shirt.skin"]["params"]["weights"]["c0"]=[{"joint":"root","weight":.5}]
        elif change=="wrong-instance":nodes["shirt.skin"]["inputs"][0]="body.inst"
        elif change=="seam-length":nodes["cut"]["params"]["panels"][1]["points"][1]["xy"]=[2,1]
        else:nodes["cut"]["params"]["panels"][1]["vertex_map"]["d"]="c1"
        with pytest.raises(ValueError):compile_graph(doc)


def test_surface_is_not_a_csg_volume_and_motion_is_not_silently_frozen():
    g=fixture();doc=graph_document(g);nodes={n["id"]:n for n in doc["nodes"]}
    nodes["shirt"]["inputs"].remove("shirt.skin")
    doc["nodes"].remove(nodes["shirt.skin"])
    unbound=compile_graph(doc)
    with pytest.raises(ValueError,match="skin deformation"):
        evaluate_world(unbound)
    assert "shirt" not in evaluate_world(unbound,strict=False).deformed_parts
    doc=graph_document(g)
    doc["nodes"].append({"id":"bad","kind":"union","params":{},
                         "inputs":["cloth.geom","body.geom"]})
    with pytest.raises(ValueError,match="finite solid"):
        compile_graph(doc)


def test_pattern_is_editable_independently_and_surface_exports_to_blender(tmp_path):
    g=fixture()
    from forge.kernel_transactions import commit
    r=commit(g,[{"op":"set","node":"cut","path":["params","tolerance_m"],"value":.002}],
             expected_source_hash=g.source_hash)
    assert r.graph.nodes["cloth.geom"].content_hash==g.nodes["cloth.geom"].content_hash
    assert r.graph.nodes["cut"].content_hash!=g.nodes["cut"].content_hash
    blender=shutil.which("blender")
    if not blender:pytest.skip("real Blender not installed")
    # Export the actual projected surface in the legacy adapter, not a rigged GLB.
    from forge.blender_adapter import execute
    projection=evaluate_world(r.graph).projection
    result=execute(projection,tmp_path/"out",blender=blender,width=48,height=48,
                   samples=2,artifacts=("glb",))
    assert result["structural_pass"]


def test_clothes_off_body_and_swap_are_independent():
    g=fixture();doc=graph_document(g);n={x["id"]:x for x in doc["nodes"]}
    n["stage"]["inputs"].remove("cloth.inst")
    n["character"]["inputs"].remove("shirt")
    for k in ("shirt","shirt.skin","cut"):
        doc["nodes"].remove(n[k])
    bare=compile_graph(doc);frame=evaluate_world(bare)
    assert set(frame.deformed_parts)=={"body"}
    assert bare.nodes["body.geom"].content_hash==g.nodes["body.geom"].content_hash
    assert bare.nodes["body.skin"].content_hash==g.nodes["body.skin"].content_hash
    # Reattach the original independent garment without altering the body.
    restored=compile_graph(graph_document(g))
    assert restored.nodes["body.geom"].content_hash==bare.nodes["body.geom"].content_hash


def test_rotation_and_strain_gate_detect_bad_motion():
    g=fixture();doc=graph_document(g);n={x["id"]:x for x in doc["nodes"]}
    n["walk"]["params"]["tracks"].append({"joint":"arm","keys":[
        {"time":0,"translation":[0,1,0],"rotation":[0,0,0,1]},
        {"time":1,"translation":[10,1,0],"rotation":[0,0,0,1]}]})
    stretched=compile_graph(doc)
    result=motion_gate(stretched,"shirt.skin","walk",[0,.5,1],max_stretch=1.2,min_stretch=.8)
    assert not result["passed"] and result["max_edge_ratio"]>1.2


def test_surface_is_open_and_blender_edit_is_not_baked():
    from forge.blender_adapter import apply_actions
    g=fixture();p=g.nodes["cloth.geom"].spec()["params"]
    point=p["vertices"][0].copy();point[2]+=.01
    r=apply_actions(g,{"protocol":"forge.blender-edit/1","source_hash":g.source_hash,
        "actions":[{"op":"mesh.move","id":"cloth.geom",
                    "params":{"vertices":[{"id":"c0","point":point}]}}]})
    assert r.graph.nodes["cloth.geom"].spec()["params"]["vertices"][0]==point
    assert r.graph.nodes["body.geom"].content_hash==g.nodes["body.geom"].content_hash
    assert r.graph.nodes["cut"].content_hash!=g.nodes["cut"].content_hash
    assert r.graph.nodes["shirt.skin"].content_hash!=g.nodes["shirt.skin"].content_hash


def test_root_rotation_matches_known_rigid_transform():
    from forge.skin_kernel import matrices
    g=fixture()
    rig=g.nodes["rig"].spec()["params"]["joints"]
    pose={j["id"]:{"translation":j["translation"],"rotation":j["rotation"]} for j in rig}
    pose["root"]={"translation":[0,0,0],"rotation":[0,0,math.sqrt(.5),math.sqrt(.5)]}
    v=np.array(g.nodes["body.geom"].spec()["params"]["vertices"])
    expected=np.stack((-v[:,1],v[:,0],v[:,2]),axis=1)
    np.testing.assert_allclose(deform(g,"body.skin",pose),expected,atol=1e-12)
    assert np.allclose(matrices(rig,pose)["arm"][:3,3],[-1,0,0],atol=1e-12)


def test_landmark_rig_fit_is_replayable_and_rejects_stale_evidence():
    from forge.rig_fit import rig_node,fit
    from forge.skin_kernel import matrices
    landmarks=[
        {"id":"root","parent":None,"position":[0,0,0],"aim":"arm"},
        {"id":"arm","parent":"root","position":[0,1,0],"aim":"hand"},
        {"id":"hand","parent":"arm","position":[1,1,0],"aim":None}]
    n=rig_node("rig",landmarks)
    assert n["params"]["joints"]==fit(landmarks)
    m=matrices(n["params"]["joints"])
    np.testing.assert_allclose(m["hand"][:3,3],[1,1,0],atol=1e-12)
    g=fixture();doc=graph_document(g)
    rig=next(x for x in doc["nodes"] if x["id"]=="rig")
    rig["params"]=n["params"]
    assert compile_graph(doc)
    rig["params"]["fit"]["landmarks"][1]["position"][1]=2
    with pytest.raises(ValueError,match="provenance"):
        compile_graph(doc)


def test_area_gate_and_landmark_input_fail_closed():
    from forge.rig_fit import fit
    g=fixture();doc=graph_document(g);nodes={n["id"]:n for n in doc["nodes"]}
    nodes["walk"]["params"]["tracks"].append({"joint":"arm","keys":[
        {"time":0,"translation":[0,1,0],"rotation":[0,0,0,1]},
        {"time":1,"translation":[4,1,0],"rotation":[0,0,0,1]}]})
    result=motion_gate(compile_graph(doc),"shirt.skin","walk",[0,1],
                       min_stretch=.01,max_stretch=100,min_area_ratio=.99,max_area_ratio=1.01)
    assert result["gates"]["edge_stretch"] and not result["gates"]["triangle_area"]
    with pytest.raises(ValueError,match="parent-first"):
        fit([{"id":"root","parent":[],"position":[0,0,0],"aim":None}])
