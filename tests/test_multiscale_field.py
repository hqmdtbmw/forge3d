from decimal import Decimal, localcontext
import pytest
from forge.scenegraph import compile_graph
from forge.kernel_transactions import commit
from forge.multiscale import sample_field


def doc():
    def n(id,kind,params=None,inputs=()):
        return {"id":id,"kind":kind,"params":params or {},"inputs":list(inputs)}
    desc={"object":"0"*64,"bytes":32,"dtype":"<f4","shape":[4,4]}
    sky={"model":"nishita","altitude_m":1200,"sun_elevation_deg":30,
         "sun_rotation_deg":225,"sun_angular_diameter_deg":.65,"sun_strength":3.4,
         "sky_strength":.6,"air_density":1,"dust_density":1.1,"ozone_density":1}
    return {"version":1,"nodes":[
        n("terrain","layer",{"type":"heightfield","payload":{"height":desc,"original_height":desc},
                             "attributes":{"width_m":4,"height_m":4}}),
        n("layers","layer_set",{"format":"forge.world-graph/1"},["terrain"]),
        n("camera","camera",{"position":[0,0,5],"look_at":[1,0,0],"lens_mm":22},["terrain"]),
        n("sky","environment",sky,["terrain"]),
        n("field","field",{"algorithm":"value-noise-fbm/1","seed":52,
                             "base_cell_m":"8","amplitude_m":"2","hurst":.7}),
        n("detail","detail_layer",{"mode":"add-height","units":"metres"},["terrain","field"]),
        n("stage","composition",{"coordinates":"z-up-metres"},["layers","detail"]),
        n("world","world",{"time_seconds":0},["stage","camera","sky"])],
        "outputs":["world"]}


def test_same_field_across_large_coordinate_seams_and_budget():
    g=compile_graph(doc())
    a=sample_field(g,"field","100000000000000000000.125","-2.75","0.01",max_octaves=32)
    b=sample_field(g,"field","100000000000000000000.1250","-2.750","0.01",max_octaves=256)
    assert abs(a.height_m-b.height_m)<Decimal("1e-60")
    assert all(abs(x-y)<Decimal("1e-60") for x,y in zip(a.gradient,b.gradient))
    assert a.octaves==b.octaves
    assert a==sample_field(g,"field","100000000000000000000.125","-2.75","0.01",max_octaves=32)


def test_lattice_and_lod_boundaries_are_continuous_with_derivatives():
    g=compile_graph(doc())
    left=sample_field(g,"field","-0.00000001","1.234","0.1")
    right=sample_field(g,"field","0.00000001","1.234","0.1")
    assert abs(left.height_m-right.height_m)<Decimal("1e-6")
    assert abs(left.gradient[0]-right.gradient[0])<Decimal("1e-5")
    # The base octave has zero weight at footprint=base/2; the next
    # infinitesimal footprint cannot introduce a finite height jump.
    coarse=sample_field(g,"field","1.25","2.5","4")
    near=sample_field(g,"field","1.25","2.5","3.99999999")
    assert coarse.height_m==0 and abs(near.height_m)<Decimal("1e-15")


def test_budget_failure_and_input_change_invalidation():
    g=compile_graph(doc())
    with pytest.raises(ValueError,match="octave budget"):sample_field(g,"field",0,0,"1e-30",max_octaves=8)
    with pytest.raises(ValueError,match="positive"):sample_field(g,"field",0,0,0)
    with pytest.raises(ValueError,match="decimal"):sample_field(g,"field",.1,0,"1")
    change=commit(g,[{"op":"set","node":"field","path":["params","seed"],"value":53}],
                  expected_source_hash=g.source_hash)
    assert {"field","detail","stage","world"}<=set(change.graph.rebuilt)
    assert change.graph.nodes["terrain"].content_hash==g.nodes["terrain"].content_hash
    assert sample_field(change.graph,"field","1","2","0.1").height_m!=sample_field(g,"field","1","2","0.1").height_m


def test_detail_must_target_existing_heightfield_once():
    d=doc()
    d["nodes"].append({"id":"duplicate","kind":"detail_layer","params":{"mode":"add-height","units":"metres"},
                        "inputs":["terrain","field"]})
    next(n for n in d["nodes"] if n["id"]=="stage")["inputs"].append("duplicate")
    with pytest.raises(ValueError,match="exactly once"):compile_graph(d)


def test_loss_inventory_covers_world_field_and_rejects_unsupported_targets():
    from forge.features import inventory_graph,plan_target
    inv=inventory_graph(compile_graph(doc()))
    assert {"world.world","world.composition","world.layer_heightfield","world.layer_set",
            "field.procedural_fbm","field.continuous_filter","terrain.height_detail",
            "scene.camera","light.physical_sky"}<=set(inv.features)
    profile={"id":"legacy-analytic","capabilities":{"scene.camera":"exact"}}
    result=plan_target(inv,profile)
    assert result["status"]=="blocked" and "field.continuous_filter" in result["blockers"]


def test_world_inventory_includes_character_and_physics():
    import json
    from pathlib import Path
    from forge.features import inventory_graph
    d=json.loads((Path(__file__).resolve().parents[1]/"examples/canonical-world.json").read_text())
    inv=inventory_graph(compile_graph(d))
    assert {"character.body","character.garment","character.character","animation.rig",
            "physics.solver","agent.intelligence","scene.camera","scene.environment"}<=set(inv.features)


def test_gradient_matches_central_difference_and_fixture_assets_are_real():
    from pathlib import Path
    import json,hashlib,numpy as np
    root=Path(__file__).resolve().parents[1]
    raw=(root/"examples/semantic-multiscale.json").read_text()
    g=compile_graph(raw)
    desc=g.nodes["terrain"].spec()["params"]["payload"]["height"]
    path=root/"examples/multiscale-assets/objects"/(desc["object"]+".npy")
    data=path.read_bytes()
    assert hashlib.sha256(data).hexdigest()==desc["object"] and len(data)==desc["bytes"]
    assert list(np.load(path,allow_pickle=False).shape)==desc["shape"]
    x=Decimal("1.234");y=Decimal("-2.345");eps=Decimal("0.000001")
    center=sample_field(g,"field",x,y,"0.001")
    dx=(sample_field(g,"field",x+eps,y,"0.001").height_m-
        sample_field(g,"field",x-eps,y,"0.001").height_m)/(2*eps)
    dy=(sample_field(g,"field",x,y+eps,"0.001").height_m-
        sample_field(g,"field",x,y-eps,"0.001").height_m)/(2*eps)
    assert abs(center.gradient[0]-dx)<Decimal("0.00001")
    assert abs(center.gradient[1]-dy)<Decimal("0.00001")
