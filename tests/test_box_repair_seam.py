import pytest
from forge.scenegraph import compile_graph
from forge.scene_evidence import bind_scene,reconcile_engine_repair
from forge.engine_scene import UnsupportedScene


def graph():
    def n(id,kind,params=None,inputs=()):
        return dict(id=id,kind=kind,params=params or {},inputs=list(inputs))
    return compile_graph(dict(version=1,nodes=[
        n("ball","sphere",dict(center=[0,0,0],radius=.5)),
        n("mat","material",dict(albedo=[.5,.5,.5])),
        n("ball.i","instance",dict(translation=[-2,.5,0]),["ball","mat"]),
        n("floor","plane",dict(point=[0,0,0],normal=[0,1,0])),
        n("floor.i","instance",dict(translation=[0,0,0]),["floor","mat"]),
        n("box","box",dict(center=[0,0,0],size=[1,1,1])),
        n("box.i","instance",dict(translation=[2,2,0]),["box","mat"]),
        n("root","group",inputs=["ball.i","floor.i","box.i"])],outputs=["root"]))


def test_actual_rigid_box_settle_roundtrip():
    from forge.render import scene as native
    if not hasattr(native,"Box"):pytest.skip("engine Box not integrated")
    from forge.perfect import repair
    g=graph();b=bind_scene(g,native_only=True)
    repaired,_=repair.settle(b.scene)
    assert repaired.boxes[0].center[1]==pytest.approx(.5)
    r=reconcile_engine_repair(g,b,repaired,expected_source_hash=g.source_hash)
    rebound=bind_scene(r.graph,native_only=True)
    assert rebound.scene.boxes[0].center[1]==pytest.approx(.5)
    assert rebound.object_ids==("ball.i","floor.i","box.i")
    assert r.graph.nodes["ball.i"].content_hash==g.nodes["ball.i"].content_hash
    assert r.graph.nodes["floor.i"].content_hash==g.nodes["floor.i"].content_hash
    assert r.graph.source_hash==compile_graph(r.document).source_hash


def test_box_shape_and_material_are_copy_on_write():
    from forge.render import scene as native
    if not hasattr(native,"Box"):pytest.skip("engine Box not integrated")
    from forge.render import Material
    g=graph();b=bind_scene(g,native_only=True)
    s=b.scene
    repaired=native.Scene(camera=s.camera,materials=list(s.materials)+[Material((.2,.4,.8))],
        spheres=s.spheres,planes=s.planes,environment=s.environment,
        boxes=[native.Box((2,3,0),(.5,1,.5),len(s.materials))])
    r=reconcile_engine_repair(g,b,repaired,expected_source_hash=g.source_hash)
    rb=bind_scene(r.graph,native_only=True)
    assert rb.scene.boxes[0].center==(2,3,0)
    assert rb.scene.boxes[0].half==(.5,1,.5)
    assert rb.scene.materials[rb.scene.boxes[0].material].albedo==(.2,.4,.8)
    assert r.graph.nodes["ball.i"].content_hash==g.nodes["ball.i"].content_hash
    assert r.graph.nodes["floor.i"].content_hash==g.nodes["floor.i"].content_hash


def test_reconciliation_pins_implicit_camera_and_verifies_material():
    from forge.render import scene as native
    if not hasattr(native,"Box"):pytest.skip("engine Box not integrated")
    from forge.scene_evidence import _verify_native_result
    g=graph();b=bind_scene(g,native_only=True);s=b.scene
    moved=native.Scene(camera=s.camera,materials=s.materials,spheres=s.spheres,
        planes=s.planes,environment=s.environment,
        boxes=[native.Box((20,3,0),(.5,.5,.5),0)])
    result=reconcile_engine_repair(g,b,moved,expected_source_hash=g.source_hash)
    rebuilt=bind_scene(result.graph,native_only=True).scene
    assert rebuilt.camera==moved.camera
    assert result.document["settings"]["camera"]
    _verify_native_result(moved,rebuilt)
    wrong=native.Scene(camera=s.camera,materials=[native.Material((.1,.2,.3))],
        spheres=s.spheres,planes=s.planes,environment=s.environment,boxes=moved.boxes)
    with pytest.raises(ValueError,match="material differs"):
        _verify_native_result(moved,wrong)
