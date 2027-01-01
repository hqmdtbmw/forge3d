from types import SimpleNamespace
import pytest
from forge.scene_evidence import bind_scene,map_defects,reconcile_sphere_repair
from forge.scenegraph import compile_graph
from forge.render import Scene, Sphere
from forge.engine_scene import UnsupportedScene


def graph():
    def n(id,kind,params=None,inputs=()):
        return dict(id=id,kind=kind,params=params or {},inputs=list(inputs))
    return compile_graph(dict(version=1,nodes=[
        n("shape","sphere",dict(center=[0,0,0],radius=1)),
        n("dark","material",dict(albedo=[0,0,0])),
        n("a","instance",dict(translation=[0,0,0]),["shape","dark"]),
        n("b","instance",dict(translation=[1,0,0]),["shape","dark"]),
        n("root","group",inputs=["b","a"])],outputs=["root"]))


def d(kind,target=None):
    return SimpleNamespace(kind=kind,target=target,detail="not an ID",amount=.1)


def test_object_and_material_domains_do_not_confuse_indices():
    b=bind_scene(graph(),native_only=True)
    out=map_defects(b,[d("interpenetration",0),d("impossible_material",0),
                       d("camera_inside"),d("no_ground")],related_indices={0:[1]})
    assert out[0]["subject"]==dict(domain="object",id="b")
    assert out[0]["related"]==[dict(domain="object",id="a")]
    assert out[0]["relations_complete"]
    assert out[1]["subject"]==dict(domain="material",id="dark")
    assert out[2]["subject"] is None
    assert not map_defects(b,[d("interpenetration",0)])[0]["relations_complete"]


def test_unknown_or_out_of_range_defects_fail_closed():
    b=bind_scene(graph(),native_only=True)
    for defect in (d("mystery",0),d("floating",2),d("impossible_material",2),d("noise",0)):
        with pytest.raises(ValueError):map_defects(b,[defect])
    with pytest.raises(ValueError):map_defects(b,[d("noise")],related_indices={4:[0]})


def test_repair_all_moved_spheres_and_reject_unrepresentable_change():
    g=graph();b=bind_scene(g,native_only=True)
    s=b.scene
    moved=[Sphere((x.center[0],x.center[1]+.5,x.center[2]),x.radius,x.material) for x in s.spheres]
    repaired=Scene(camera=s.camera,materials=s.materials,spheres=moved,planes=[],environment=s.environment)
    r=reconcile_sphere_repair(g,b,repaired,expected_source_hash=g.source_hash)
    assert set(r.graph.rebuilt)=={"a","b","root"}
    assert r.graph.source_hash==compile_graph(r.document).source_hash
    repaired.camera=type(s.camera)(position=(1,2,3))
    repaired.environment=(.4,.5,.6)
    settings=reconcile_sphere_repair(g,b,repaired,expected_source_hash=g.source_hash)
    rebound=bind_scene(settings.graph,native_only=True)
    assert rebound.scene.camera==repaired.camera
    assert rebound.scene.environment==repaired.environment
    assert settings.graph.source_hash==compile_graph(settings.document).source_hash
    with pytest.raises(ValueError,match="stale"):
        reconcile_sphere_repair(g,b,repaired,expected_source_hash="0"*64)


def test_mutated_binding_is_not_mapped():
    b=bind_scene(graph(),native_only=True)
    b.scene.spheres[0].radius=2
    with pytest.raises(ValueError,match="mutated"):
        map_defects(b,[d("floating",0)])


def test_real_engine_detector_targets_when_available():
    D=pytest.importorskip("forge.perfect.defects")
    b=bind_scene(graph(),native_only=True)
    defects=D.detect_geometry(b.scene)+D.detect_materials(b.scene)
    mapped=map_defects(b,defects)
    assert any(x["kind"]=="interpenetration" and x["subject"]["domain"]=="object" for x in mapped)
    assert any(x["kind"]=="impossible_material" and x["subject"]["id"]=="dark" for x in mapped)
    assert any(x["kind"]=="no_ground" and x["subject"] is None for x in mapped)
