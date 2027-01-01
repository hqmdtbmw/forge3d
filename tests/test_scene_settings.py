import copy
from dataclasses import asdict
import numpy as np
import pytest
from forge.render import Camera
from forge.scenegraph import compile_graph
from forge.scenegraph_edits import apply_patches,graph_document
from forge.engine_scene import to_engine_scene
from forge.graph_render import GraphScene
from forge.graph_actions import apply_graph
from forge.features import inventory_graph, plan_target


def graph():
    def n(id,kind,params=None,inputs=()):
        return dict(id=id,kind=kind,params=params or {},inputs=list(inputs))
    return compile_graph(dict(version=1,nodes=[
        n("shape","sphere",dict(center=[0,0,0],radius=.3)),
        n("mat","material",dict(albedo=[.5,.3,.2])),
        n("ball","instance",dict(translation=[0,0,0]),["shape","mat"]),
        n("root","group",inputs=["ball"])],outputs=["root"]))


def camera():
    return dict(position=[2,1,4],look_at=[0,0,0],up=[0,1,0],fov_deg=45,width=48,height=32)


def test_settings_are_hashed_reused_and_lowered():
    g=graph()
    patches=[dict(op="set",node="$scene",path=["camera"],value=camera()),
             dict(op="set",node="$scene",path=["environment"],value=[.2,.4,.6])]
    r=apply_patches(g,patches,expected_source_hash=g.source_hash)
    assert not r.graph.rebuilt and set(r.graph.reused)==set(g.nodes)
    assert r.graph.source_hash!=g.source_hash
    inv=inventory_graph(r.graph)
    assert inv.features["scene.camera"]==1 and inv.features["scene.environment"]==1
    plan=plan_target(inv,{"id":"no-camera","capabilities":{
        k:"exact" for k in inv.features if k!="scene.camera"}})
    assert "scene.camera" in plan["blockers"]
    assert compile_graph(graph_document(r.graph)).source_hash==r.graph.source_hash
    for s in (GraphScene(r.graph),to_engine_scene(r.graph,native_only=True)[0]):
        assert s.camera.width==48 and tuple(s.camera.position)==(2,1,4)
        assert s.environment==(.2,.4,.6)
    override=Camera(position=(1,2,3))
    s,_=to_engine_scene(r.graph,camera=override,environment=(1,1,1))
    assert s.camera is override and s.environment==(1,1,1)
    removed=apply_patches(r.graph,[dict(op="remove",node="$scene",path=["camera"]),
        dict(op="remove",node="$scene",path=["environment"])],expected_source_hash=r.graph.source_hash)
    assert removed.graph.source_hash==g.source_hash


def test_invalid_settings_and_stale_patch_fail_atomically():
    g=graph()
    for field,value in (("environment",[-1,0,0]),("environment",[float("nan"),0,0]),
                        ("camera",dict(camera(),up=[0,0,0])),
                        ("camera",dict(camera(),width=0))):
        with pytest.raises(ValueError):
            apply_patches(g,[dict(op="set",node="$scene",path=[field],value=value)],
                          expected_source_hash=g.source_hash)
    assert not g.settings()


def test_real_brightness_action_roundtrips_when_engine_is_present():
    pytest.importorskip("forge.act")
    g=graph()
    r,_=apply_graph(g,"brighter",expected_source_hash=g.source_hash)
    scene,_=to_engine_scene(r.graph,native_only=True)
    assert scene.environment==(1.4,1.4,1.4)
    assert not r.graph.rebuilt
    assert r.graph.source_hash==compile_graph(r.document).source_hash


def test_real_camera_exposure_repair_roundtrip():
    R=pytest.importorskip("forge.perfect.repair")
    from forge.scene_evidence import bind_scene,reconcile_engine_repair
    g=graph()
    bad=dict(position=[0,0,4],look_at=[0,0,5],up=[0,1,0],fov_deg=40,width=24,height=18)
    g=apply_patches(g,[dict(op="set",node="$scene",path=["camera"],value=bad)],
                    expected_source_hash=g.source_hash).graph
    b=bind_scene(g,native_only=True)
    framed,_=R.auto_camera(b.scene)
    lit,_=R.auto_exposure(framed,np.full((18,24,3),.04))
    r=reconcile_engine_repair(g,b,lit,expected_source_hash=g.source_hash)
    rebound=bind_scene(r.graph,native_only=True)
    assert rebound.scene.camera==lit.camera
    assert rebound.scene.environment==lit.environment
    assert rebound.scene.camera!=b.scene.camera
    assert rebound.scene.environment!=b.scene.environment
    assert not r.graph.rebuilt
    assert r.graph.source_hash==compile_graph(r.document).source_hash
