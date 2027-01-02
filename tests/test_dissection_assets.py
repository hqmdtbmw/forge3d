"""Asset-closure tests with nonvisual byte fixtures; not a realism proof."""
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil

import numpy as np
import pytest

from forge.dissection import DissectionJournal


@pytest.fixture
def world_assets(tmp_path):
    if importlib.util.find_spec("forge.world_graph") is None:
        pytest.skip("requires pinned #25 world_graph integration")
    from forge.world_graph import pack_world
    from forge.world_kernel_bridge import import_world
    from forge.world_assets import file_hash
    source = tmp_path/"source"
    source.mkdir()
    h = np.arange(16, dtype=np.float32).reshape(4,4)
    rows = np.array([[0,0,2,0,1,0,1], [3,3,4,0,2,0,5]], np.float32)
    np.savez_compressed(source/"world.npz", height=h, original_height=h.copy(),
        forest=h/16, water=np.zeros((4,4),np.uint8), water_vertices=np.zeros((3,3),np.float32),
        water_faces=np.array([[0,1,2]],np.int32),
        **{k:rows.copy() for k in ("trees","grass","ferns","young","broadleaf","rocks")})
    asset_root = tmp_path/"source-assets"
    (asset_root/"textures").mkdir(parents=True)
    raw = b"nonvisual asset byte fixture"
    (asset_root/"textures"/"a.bin").write_bytes(raw)
    manifest = tmp_path/"manifest.json"
    manifest.write_text(json.dumps({"protocol":"forge.world-assets/1","assets":{
        "textures/a.bin":{"sha256":hashlib.sha256(raw).hexdigest(),"bytes":len(raw)}}}))
    (source/"scene.json").write_text(json.dumps({"protocol":"forge.world-recipe/1","name":"fixture",
        "seed":3,"extent":{"xmin":0,"ymin":0,"xmax":4,"ymax":4},"height_origin_m":1200,
        "width_m":4,"height_m":4,"camera":{"position":[0,0,1],"look_at":[0,1,1],"lens_mm":22},
        "source_manifest_sha256":file_hash(manifest)[0],
        "world_npz_sha256":file_hash(source/"world.npz")[0]}))
    baseline = pack_world(source, tmp_path/"baseline", source_manifest=manifest)
    return import_world(baseline), baseline, asset_root, hashlib.sha256(raw).hexdigest()


def test_external_closure_is_required_or_explicitly_missing(world_assets, tmp_path):
    graph, baseline, assets, _ = world_assets
    journal = DissectionJournal(tmp_path/"journal")
    with pytest.raises(ValueError, match="missing required asset"):
        journal.create(graph, asset_roots=[baseline])
    assert journal.head() is None
    rev = journal.create(graph, asset_roots=[baseline], require_external=False)
    assert len(journal.asset_catalog(rev)["missing"]) == 1
    assert journal.verify_history(rev)["missing_external"] == 1
    with pytest.raises(ValueError, match="external assets are missing"):
        journal.restore_assets(rev, tmp_path/"incomplete")
    journal.restore_assets(rev, tmp_path/"partial", require_complete=False)
    assert (tmp_path/"partial"/"assets.json").is_file()
    assert not (tmp_path/"partial"/"textures"/"a.bin").exists()


def test_complete_closure_survives_source_removal_and_detects_corruption(world_assets, tmp_path):
    graph, baseline, assets, sha = world_assets
    journal = DissectionJournal(tmp_path/"journal")
    rev = journal.create(graph, asset_roots=[baseline, assets])
    assert not journal.asset_catalog(rev)["missing"]
    shutil.rmtree(baseline)
    shutil.rmtree(assets)
    assert journal.asset_path(rev, sha).read_bytes() == b"nonvisual asset byte fixture"
    edited = journal.apply(rev, [{"op":"set_parameter","node":"world/camera",
                                 "path":["lens_mm"],"value":44}])
    assert journal.verify_history(edited)["missing_external"] == 0
    restored = journal.restore_assets(rev, tmp_path/"restored")
    assert (restored/"textures/a.bin").read_bytes() == b"nonvisual asset byte fixture"
    assert (restored/"assets.json").is_file()
    assert list((restored/"objects").glob("*.npy"))
    journal.blobs.path(sha).write_bytes(b"corrupt")
    with pytest.raises(ValueError, match="corrupt archived asset"):
        journal.verify_history(edited)


def test_sparse_overlay_assets_are_archived_and_restored(world_assets, tmp_path):
    graph, baseline, assets, _ = world_assets
    from forge.world_instances import select_region, scale_instances
    journal = DissectionJournal(tmp_path/"journal")
    rev = journal.create(graph, asset_roots=[baseline, assets])
    ids = select_region(graph, baseline, "world/trees", (0,0), 1)
    edit, info = scale_instances(graph, baseline, tmp_path/"cas", "world/trees", ids, 2,
                                 expected_source_hash=graph.source_hash, sparse=True)
    head = journal.apply(rev, [{"op":"import_kernel_receipt","receipt":edit.receipt,
        "source_ref":"world-instance transaction"}], asset_roots=[baseline, tmp_path/"cas"])
    assert journal.checkout(head).source_hash == edit.graph.source_hash
    restored = journal.restore_assets(head, tmp_path/"restored")
    assert (restored/"objects"/(info["after_object"]+".json")).is_file()
    assert journal.verify_history(head)["revisions"] == 2


def test_invalid_sparse_overlay_cannot_enter_journal(world_assets, tmp_path):
    graph, baseline, assets, _ = world_assets
    from forge.world_overlay import _put_manifest
    from forge.kernel_transactions import commit
    base = graph.nodes["world/trees"].spec()["params"]["payload"]["trees"]
    store = tmp_path/"bad-cas"
    invalid = _put_manifest(store, base, {0:"00000000"})
    result = commit(graph, [{"op":"set","node":"world/trees","path":["params","payload"],
                             "value":{"trees":invalid}}], expected_source_hash=graph.source_hash)
    journal = DissectionJournal(tmp_path/"journal")
    rev = journal.create(graph, asset_roots=[baseline, assets])
    with pytest.raises(ValueError, match="invalid archived overlay scale"):
        journal.apply(rev, [{"op":"import_kernel_receipt","receipt":result.receipt,
                             "source_ref":"malformed test"}], asset_roots=[store])
    assert journal.head() == rev


def test_heightfield_wire_edits_canonical_samples_without_mutating_history(world_assets, tmp_path):
    graph, baseline, assets, _ = world_assets
    journal = DissectionJournal(tmp_path/"journal")
    base = journal.create(graph, asset_roots=[baseline, assets])
    view_hash = journal.pin_grid(base, "world/terrain", [0,0,2,3])
    view = journal.read_grid(view_hash)
    assert len(view["vertices"]) == 6 and len(view["edges"]) == 7
    assert view["vertices"][0]["key"] == "sample/0/0"
    head = journal.apply_grid(base, view_hash, [{"row":0,"col":0,"value":7.5}])
    old = journal.checkout(base).nodes["world/terrain"].spec()["params"]["payload"]
    new = journal.checkout(head).nodes["world/terrain"].spec()["params"]["payload"]
    old_h = np.load(journal.asset_path(base, old["height"]["object"]), allow_pickle=False)
    new_h = np.load(journal.asset_path(head, new["height"]["object"]), allow_pickle=False)
    assert old_h[0,0] == 0 and new_h[0,0] == 7.5
    expected = old_h.copy()
    expected[0,0] = 7.5
    np.testing.assert_array_equal(new_h, expected)
    assert old["original_height"] == new["original_height"]
    assert journal.read_grid(view_hash) == view
    assert journal.verify_history(head)["revisions"] == 2
    with pytest.raises(ValueError, match="stale grid"):
        journal.apply_grid(head, view_hash, [{"row":0,"col":0,"value":8}])
    current = journal.pin_grid(head, "world/terrain", [0,0,2,3])
    for changes in ([{"row":2,"col":0,"value":1}],
                    [{"row":0,"col":0,"value":float("nan")}],
                    [{"row":0,"col":0,"value":7.5}],
                    [{"row":0,"col":1,"value":1},{"row":0,"col":1,"value":2}]):
        with pytest.raises(ValueError):
            journal.apply_grid(head, current, changes)
    assert journal.head() == head


def test_tiled_height_exports_to_legacy_world_without_loss(world_assets, tmp_path):
    graph, baseline, assets, _ = world_assets
    from forge.world_kernel_bridge import export_world
    from forge.world_graph import load_graph
    j = DissectionJournal(tmp_path/"journal")
    base = j.create(graph, asset_roots=[baseline, assets])
    tiled = j.tile_grid(base, "world/terrain", [2,3])
    view = j.pin_grid(tiled, "world/terrain", [1,1,3,3])
    head = j.apply_grid(tiled, view, [{"row":2,"col":3,"value":17.25}])
    restored = j.restore_assets(head, tmp_path/"restored")
    exported = export_world(j.checkout(head), baseline, tmp_path/"export", object_store=restored)
    legacy = load_graph(exported)
    payload = legacy["nodes"]["world/terrain"]["payload"]
    actual = np.load(exported/"objects"/(payload["height"]["object"]+".npy"), allow_pickle=False)
    expected = np.arange(16,dtype=np.float32).reshape(4,4)
    expected[2,3] = 17.25
    np.testing.assert_array_equal(actual, expected)
    assert payload["original_height"] == graph.nodes["world/terrain"].spec()["params"]["payload"]["original_height"]
    assert j.verify_history(head)["revisions"] == 3


def test_paged_height_and_instances_export_exact_legacy_world(world_assets,tmp_path):
    graph,baseline,assets,_=world_assets
    from forge.world_kernel_bridge import export_world
    from forge.world_graph import load_graph
    from forge.merkle_arrays import ArrayPages
    j=DissectionJournal(tmp_path/"journal")
    base=j.create(graph,asset_roots=[baseline,assets])
    h=j.page_array(base,"world/terrain","height",[2,3])
    p=j.page_array(h,"world/trees","trees",[1,7])
    j.index_closure(p)
    v=j.pin_grid(p,"world/terrain",[1,2,2,2])
    edited=j.apply_grid(p,v,[{"row":2,"col":3,"value":17.25}])
    w=j.pin_instances(edited,"world/trees","trees",[0,2])
    head=j.apply_instances(edited,w,[{"row":1,"scale":3.5}])
    restored=j.restore_assets(head,tmp_path/"restored")
    out=export_world(j.checkout(head),baseline,tmp_path/"export",object_store=restored)
    legacy=load_graph(out)
    for node,field in (("world/terrain","height"),("world/trees","trees")):
        d=legacy["nodes"][node]["payload"][field]
        actual=np.load(out/"objects"/(d["object"]+".npy"),allow_pickle=False)
        expected=ArrayPages(j.checkout(head).nodes[node].spec()["params"]["payload"][field],j.blobs).materialize()
        assert actual.dtype==expected.dtype and actual.tobytes()==expected.tobytes()
    assert j.verify_history(head)["verified"]
