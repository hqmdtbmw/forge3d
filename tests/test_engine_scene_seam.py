import copy
import json
from dataclasses import replace
from pathlib import Path
import numpy as np
import pytest

from forge.engine_scene import AnalyticEngineScene, UnsupportedScene, to_engine_scene
from forge.graph_render import GraphScene
from forge.graph_actions import apply_graph, scene_delta
from forge.scenegraph import compile_graph
from forge.scenegraph_edits import apply_patches, graph_document
from forge.render import Scene, Sphere, Material, Camera, render

ROOT=Path(__file__).resolve().parents[1]


def n(id,kind,params=None,inputs=()):
    return dict(id=id,kind=kind,params=params or {},inputs=list(inputs))


def balls():
    return compile_graph(dict(version=1,nodes=[
        n("shape","sphere",dict(center=[.1,0,0],radius=.2)),
        n("red","material",dict(albedo=[.7,.2,.1])),
        n("left","instance",dict(translation=[-1,0,0]),["shape","red"]),
        n("right","instance",dict(translation=[1,0,0]),["shape","red"]),
        n("root","group",inputs=["right","left"])],outputs=["root"]))


def test_native_ids_and_render_match_graph():
    g=balls()
    cam=Camera(position=(0,1,4),look_at=(0,0,0),width=20,height=16)
    scene,ids=to_engine_scene(g,camera=cam,native_only=True)
    assert isinstance(scene,Scene) and scene.geometry_mode=="native"
    assert ids==("right","left")
    exact=GraphScene(g,cam)
    np.testing.assert_allclose(render(scene,spp=2,seed=4,pixel_centres=True),
                               render(exact,spp=2,seed=4,pixel_centres=True),atol=1e-12)
    origins=np.array([[-.4,2.,0],[.6,2.,0],[10.,2.,0]])
    directions=np.array([[0.,-2.,0],[0.,-.25,0],[0.,-3.,0]])
    t,ids=scene.intersect(origins,directions)
    ref_t,ref_ids=exact.intersect(origins,directions)
    np.testing.assert_array_equal(ids,ref_ids)
    np.testing.assert_allclose(t,ref_t,atol=1e-12)
    with pytest.raises(ValueError):
        scene.intersect(origins,np.zeros_like(directions))
    # The first surface is > epsilon in ray t but < epsilon in metres.
    one=compile_graph(dict(version=1,nodes=[
        n("s","sphere",dict(center=[0,0,0],radius=.2)),
        n("m","material",dict(albedo=[.5,.5,.5])),
        n("i","instance",dict(translation=[0,0,0]),["s","m"])],outputs=["i"]))
    native,_=to_engine_scene(one,native_only=True)
    o=np.array([[0,0,.2+0.75e-6]])
    d=np.array([[0,0,-.25]])
    t,ids=native.intersect(o,d)
    rt,ri=GraphScene(one).intersect(o,d)
    np.testing.assert_array_equal(ids,ri)
    np.testing.assert_allclose(t,rt,atol=1e-12)


def test_csg_exact_adapter_and_native_rejection():
    g=compile_graph((ROOT/"examples/semantic-scene.json").read_text())
    scene,ids=to_engine_scene(g,root="plate.instance")
    assert isinstance(scene,Scene) and isinstance(scene,AnalyticEngineScene)
    assert ids==("plate.instance",)
    with pytest.raises(UnsupportedScene,match="cannot represent"):
        to_engine_scene(g,root="plate.instance",native_only=True)
    o=np.array([[0,1,0],[.03,1,0],[.011,1,0]])
    d=np.tile([0.,-1.,0.],(len(o),1))
    a,ai=scene.intersect(o,d);b,bi=GraphScene(g).intersect(o,d)
    assert ai.tolist()==[ -1,0,0 ]
    np.testing.assert_array_equal(a,b)
    np.testing.assert_array_equal(ai,bi)
    mask=ai>=0
    np.testing.assert_allclose(scene.normal(o[mask]+a[mask,None]*d[mask],ai[mask],d[mask]),
                               GraphScene(replace(g,outputs=("plate.instance",))).normal(
                                   o[mask]+a[mask,None]*d[mask],
                                   np.array([0,0]),d[mask]))


def test_patch_batch_is_atomic_and_matches_clean():
    g=balls()
    patches=[dict(op="set",node="left",path=["params","translation"],value=[-2,0,0])]
    r=apply_patches(g,patches,expected_source_hash=g.source_hash)
    clean=compile_graph(r.document)
    assert r.graph.source_hash==clean.source_hash
    assert set(r.graph.rebuilt)=={"left","root"}
    assert r.graph.nodes["right"] is g.nodes["right"]
    with pytest.raises(ValueError,match="stale"):
        apply_patches(g,patches,expected_source_hash="0"*64)
    bad=patches+[dict(op="remove",node="shape",path=[])]
    with pytest.raises(ValueError,match="missing input"):
        apply_patches(g,bad,expected_source_hash=g.source_hash)
    assert g.nodes["left"].spec()["params"]["translation"]==[-1,0,0]


def test_action_delta_is_copy_on_write_and_replayable():
    g=balls()
    def fake(scene,text):
        mats=list(scene.materials)+[Material((.1,.3,.8))]
        spheres=list(scene.spheres)
        old=spheres[0]
        spheres[0]=Sphere((old.center[0]+.5,*old.center[1:]),old.radius*2,len(mats)-1)
        return Scene(camera=scene.camera,materials=mats,spheres=spheres,
                     planes=[],environment=scene.environment),"changed"
    r,msg=apply_graph(g,"move and recolor",expected_source_hash=g.source_hash,action=fake)
    assert msg=="changed"
    assert r.graph.nodes["right"].artifact.geometry_id!="shape"
    assert r.graph.nodes["left"].artifact.geometry_id=="shape"
    assert r.graph.nodes["right"].artifact.material.albedo==(.1,.3,.8)
    assert r.graph.source_hash==compile_graph(r.document).source_hash
    replay=apply_patches(g,r.patches,expected_source_hash=g.source_hash)
    assert replay.graph.source_hash==r.graph.source_hash
    with pytest.raises(UnsupportedScene):
        apply_graph(g,"remove ball 1",expected_source_hash=g.source_hash,action=fake)


def test_real_legacy_action_when_engine_lane_is_present():
    pytest.importorskip("forge.act")
    g=balls()
    r,_=apply_graph(g,"make ball 1 blue",expected_source_hash=g.source_hash)
    assert r.graph.nodes["right"].artifact.material.albedo != g.nodes["right"].artifact.material.albedo
    assert r.graph.nodes["left"].artifact.material==g.nodes["left"].artifact.material
    assert r.graph.source_hash==compile_graph(r.document).source_hash


def test_native_box_order_and_ambiguous_overlap():
    from forge.render import scene as native
    if not hasattr(native,"Box"):
        pytest.skip("engine Box lands with the newer rendering lane")
    def graph(x):
        return compile_graph(dict(version=1,nodes=[
            n("box","box",dict(center=[x,0,0],size=[1,1,1])),
            n("ball","sphere",dict(center=[0,0,0],radius=.3)),
            n("mat","material",dict(albedo=[.3,.5,.7])),
            n("box.i","instance",dict(translation=[0,0,0]),["box","mat"]),
            n("ball.i","instance",dict(translation=[0,0,0]),["ball","mat"]),
            n("root","group",inputs=["box.i","ball.i"])],outputs=["root"]))
    scene,ids=to_engine_scene(graph(3),native_only=True)
    assert ids==("ball.i","box.i") and len(scene.boxes)==1
    with pytest.raises(UnsupportedScene,match="overlapping"):
        to_engine_scene(graph(0),native_only=True)
    scene,ids=to_engine_scene(graph(0))
    assert scene.geometry_mode=="analytic" and ids==("box.i","ball.i")
