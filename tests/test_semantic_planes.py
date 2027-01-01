import numpy as np
import pytest
from forge.scenegraph import compile_graph
from forge.graph_render import GraphScene
from forge.engine_scene import to_engine_scene,UnsupportedScene
from forge.scene_evidence import bind_scene,map_defects,reconcile_sphere_repair
from forge.scenegraph_edits import graph_document
from forge.graph_actions import apply_graph
from forge.render import Camera
from forge.features import inventory_graph, plan_target


def n(id,kind,params=None,inputs=()):
    return dict(id=id,kind=kind,params=params or {},inputs=list(inputs))

def doc():
    return dict(version=1,nodes=[
        n("ball","sphere",dict(center=[0,0,0],radius=.5)),
        n("red","material",dict(albedo=[.7,.2,.1])),
        n("ball.i","instance",dict(translation=[0,1,0]),["ball","red"]),
        n("ground","plane",dict(point=[0,0,0],normal=[0,2,0])),
        n("floor","material",dict(albedo=[.3,.3,.3])),
        n("ground.i","instance",dict(translation=[0,-.5,0]),["ground","floor"]),
        n("root","group",inputs=["ball.i","ground.i"])],outputs=["root"])


def test_plane_native_and_analytic_agree_for_scaled_and_parallel_rays():
    g=compile_graph(doc()); native,ids=to_engine_scene(g,native_only=True)
    assert ids==("ball.i","ground.i") and len(native.planes)==1
    exact=GraphScene(g)
    o=np.array([[2,2,0],[0,2,0],[2,0,0],[0,-2,0],[1,1,0]],float)
    d=np.array([[0,-2,0],[0,-.5,0],[1,0,0],[0,3,0],[0,-1,0]],float)
    a,ai=native.intersect(o,d);b,bi=exact.intersect(o,d)
    np.testing.assert_array_equal(ai,bi)
    np.testing.assert_allclose(a,b,atol=1e-12)
    hit=ai>=0
    np.testing.assert_allclose(native.normal(o[hit]+a[hit,None]*d[hit],ai[hit],d[hit]),
                               exact.normal(o[hit]+a[hit,None]*d[hit],ai[hit],d[hit]))
    with pytest.raises(ValueError,match="unbounded"):
        g.as_crr("ground")


def test_planes_are_surfaces_not_csg_volumes():
    d=doc()
    next(x for x in d["nodes"] if x["id"]=="root")["inputs"]=["ball.i"]
    d["nodes"].append(n("bad","difference",inputs=["ball","ground"]))
    with pytest.raises(ValueError,match="finite solid"):
        compile_graph(d)
    d=doc()
    next(x for x in d["nodes"] if x["id"]=="ground")["params"]["normal"]=[0,0,0]
    with pytest.raises(ValueError,match="normal"):
        compile_graph(d)


def test_plane_is_in_the_feature_and_loss_inventory():
    inv=inventory_graph(compile_graph(doc()))
    assert inv.features["geometry.plane"]==1
    plan=plan_target(inv,{"id":"finite-only","capabilities":{
        k:"exact" for k in inv.features if k!="geometry.plane"}})
    assert "geometry.plane" in plan["blockers"]


def test_plane_order_tie_uses_exact_fallback():
    d=doc()
    next(x for x in d["nodes"] if x["id"]=="root")["inputs"]=["ground.i","ball.i"]
    next(x for x in d["nodes"] if x["id"]=="ball.i")["params"]["translation"]=[0,-.5,0]
    g=compile_graph(d)
    with pytest.raises(UnsupportedScene,match="overlapping"):
        to_engine_scene(g,native_only=True)
    s,ids=to_engine_scene(g)
    assert s.geometry_mode=="analytic" and ids==("ground.i","ball.i")


def test_real_ground_repair_roundtrips_without_fake_box():
    R=pytest.importorskip("forge.perfect.repair")
    D=pytest.importorskip("forge.perfect.defects")
    d=doc()
    next(x for x in d["nodes"] if x["id"]=="root")["inputs"]=["ball.i"]
    g=compile_graph(d)
    binding=bind_scene(g,native_only=True)
    grounded,_=R.add_ground(binding.scene)
    repaired,_=R.settle(grounded)
    result=reconcile_sphere_repair(g,binding,repaired,expected_source_hash=g.source_hash)
    rebound=bind_scene(result.graph,native_only=True)
    assert len(rebound.scene.planes)==1
    assert rebound.object_ids[0]=="ball.i"
    assert result.graph.nodes[rebound.object_ids[1]].kind=="instance"
    assert result.graph.nodes[result.graph.nodes[rebound.object_ids[1]].inputs[0]].kind=="plane"
    assert not D.detect_geometry(rebound.scene)
    assert result.graph.source_hash==compile_graph(result.document).source_hash
    # The original graph remains untouched.
    assert not binding.scene.planes


def test_actions_preserve_ground_and_real_repair():
    pytest.importorskip("forge.act")
    g=compile_graph(doc())
    result,_=apply_graph(g,"make ball 1 blue",expected_source_hash=g.source_hash)
    scene,ids=to_engine_scene(result.graph,native_only=True)
    assert len(scene.planes)==1 and ids==("ball.i","ground.i")
    assert result.graph.nodes["ground.i"].content_hash==g.nodes["ground.i"].content_hash
    moved,_=apply_graph(g,"move ball 1 right 0.2",expected_source_hash=g.source_hash)
    binding=bind_scene(moved.graph,native_only=True)
    D=pytest.importorskip("forge.perfect.defects")
    assert not D.detect_geometry(binding.scene)
    assert moved.graph.nodes["ground.i"].content_hash==g.nodes["ground.i"].content_hash
    assert moved.graph.source_hash==compile_graph(moved.document).source_hash
