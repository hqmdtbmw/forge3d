import importlib.util
import json
import numpy as np
import pytest
from forge.kernel_transactions import commit, zoom
from forge.graph_render import GraphScene
from forge.world_kernel_bridge import import_world, export_world


@pytest.fixture
def legacy(tmp_path):
    if importlib.util.find_spec("forge.world_graph") is None:
        pytest.skip("requires integrated #25 world_graph")
    from forge import world_graph as api
    from forge.world_assets import MANIFEST, file_hash
    src=tmp_path/"source";src.mkdir()
    h=np.arange(16,dtype=np.float32).reshape(4,4)
    instances=np.array([[0,0,2,0,1,0,1],[3,3,4,0,1,0,5]],dtype=np.float32)
    np.savez_compressed(src/"world.npz",height=h,original_height=h.copy(),forest=h/16,
        water=np.zeros((4,4),np.uint8),water_vertices=np.zeros((3,3),np.float32),
        water_faces=np.array([[0,1,2]],np.int32),
        **{k:instances.copy() for k in ("trees","grass","ferns","young","broadleaf","rocks")})
    meta={"protocol":"forge.world-recipe/1","name":"fixture","seed":3,
          "extent":{"xmin":0,"ymin":0,"xmax":4,"ymax":4},"height_origin_m":1200,
          "width_m":4,"height_m":4,"camera":{"position":[0,0,1],"look_at":[0,1,1],"lens_mm":22},
          "source_manifest_sha256":file_hash(MANIFEST)[0],
          "world_npz_sha256":file_hash(src/"world.npz")[0]}
    (src/"scene.json").write_text(json.dumps(meta))
    return api,api.pack_world(src,tmp_path/"legacy")


def test_legacy_roundtrip_and_canonical_edits(legacy,tmp_path):
    api,package=legacy
    graph=import_world(package)
    out=export_world(graph,package,tmp_path/"roundtrip")
    assert api.load_graph(out)==api.load_graph(package)
    with pytest.raises(ValueError,match="compatible world backend"):
        GraphScene(graph)
    camera=zoom(graph,2)
    edit=commit(camera.graph,[{"op":"set","node":"world/light","path":["params","sun_elevation_deg"],
                               "value":42}],expected_source_hash=camera.graph.source_hash)
    actual=export_world(edit.graph,package,tmp_path/"edited")
    c=api.edit_attributes(package,tmp_path/"cam", "world/camera",{"lens_mm":44})
    api.edit_attributes(tmp_path/"cam",tmp_path/"expected","world/light",{"sun_elevation_deg":42})
    assert api.load_graph(actual)==api.load_graph(tmp_path/"expected")
    assert graph.nodes["world/terrain"].content_hash==edit.graph.nodes["world/terrain"].content_hash


def test_legacy_bridge_rejects_unrepresentable_changes(legacy,tmp_path):
    api,package=legacy
    graph=import_world(package)
    changed=commit(graph,[{"op":"set","node":"world/terrain","path":["params","attributes"],
                           "value":{"width_m":999,"height_m":4}}],expected_source_hash=graph.source_hash)
    with pytest.raises(ValueError,match="immutable legacy attributes"):
        export_world(changed.graph,package,tmp_path/"bad")
    from forge.kernel_transactions import advance_world
    with pytest.raises(ValueError,match="no timeline"):
        export_world(advance_world(graph,1).graph,package,tmp_path/"timed")
    assert not (tmp_path/"bad").exists()


def test_legacy_bridge_rejects_asset_tampering(legacy,tmp_path):
    api,package=legacy
    graph=import_world(package)
    desc=graph.nodes["world/terrain"].spec()["params"]["payload"]["height"]
    (package/"objects"/(desc["object"]+".npy")).write_bytes(b"corrupt")
    with pytest.raises(ValueError):import_world(package)
    with pytest.raises(ValueError):export_world(graph,package,tmp_path/"bad")


def test_legacy_asset_edit_is_not_duplicated_or_silently_missing(legacy,tmp_path):
    api,package=legacy
    api.edit_tree_scale(package,tmp_path/"tree-edit",1.2,center=(0,0),radius=1)
    graph=import_world(tmp_path/"tree-edit")
    result=export_world(graph,tmp_path/"tree-edit",tmp_path/"export")
    assert api.load_graph(result)==api.load_graph(tmp_path/"tree-edit")
    with pytest.raises((ValueError,FileNotFoundError)):
        export_world(graph,package,tmp_path/"missing-object")
    assert not (tmp_path/"missing-object").exists()


def test_legacy_layers_and_character_share_a_world_without_flattening(legacy,tmp_path):
    api,package=legacy
    from forge.scenegraph_edits import graph_document
    from forge.kernel_transactions import replay
    graph=import_world(package)
    d=graph_document(graph)
    def add(id,kind,params=None,inputs=()):
        d["nodes"].append({"id":id,"kind":kind,"params":params or {},"inputs":list(inputs)})
    add("char.sphere","sphere",{"center":[0,0,0],"radius":.5})
    add("char.coat","box",{"center":[0,0,0],"size":[.8,.8,.8]})
    add("char.mat","material",{"albedo":[.7,.2,.1]})
    add("char.coatmat","material",{"albedo":[.1,.2,.7]})
    add("char.body.i","instance",{"translation":[0,0,2]},["char.sphere","char.mat"])
    add("char.coat.i","instance",{"translation":[0,0,2]},["char.coat","char.coatmat"])
    add("char.rig","rig",{"joints":[{"id":"root","parent":None,
        "translation":[0,0,0],"rotation":[0,0,0,1]}]})
    add("char.body","body",inputs=["char.body.i","char.rig"])
    add("char.coat.part","garment",inputs=["char.coat.i","char.rig"])
    add("char","character",inputs=["char.body","char.coat.part"])
    add("char.stage","group",inputs=["char.body.i","char.coat.i"])
    add("world/composed","composition",{"coordinates":"z-up-metres"},["world/layers","char.stage"])
    root=next(n for n in d["nodes"] if n["id"]=="world/root")
    root["inputs"]=["world/composed","world/camera","world/light","char"]
    from forge.scenegraph import compile_graph
    composed=compile_graph(d)
    change=commit(composed,[{"op":"set","node":"char.coatmat","path":["params","albedo"],
                              "value":[.2,.8,.3]}],expected_source_hash=composed.source_hash)
    assert change.graph.nodes["world/terrain"].content_hash==graph.nodes["world/terrain"].content_hash
    assert change.graph.nodes["char.body"].content_hash==composed.nodes["char.body"].content_hash
    assert replay(composed,[change.receipt]).source_hash==change.graph.source_hash
    with pytest.raises(ValueError,match="compatible world backend"):GraphScene(change.graph)
    with pytest.raises(ValueError,match="discard additional"):export_world(change.graph,package,tmp_path/"lossy")
