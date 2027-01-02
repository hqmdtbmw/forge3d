"""Kernel/CAS integration tests; #25 supplies the optional legacy format."""
import importlib.util
import json
import numpy as np
import pytest

from forge.kernel_transactions import replay
from forge.world_instances import select_region, scale_instances
from forge.world_kernel_bridge import import_world, export_world


@pytest.fixture
def world(tmp_path):
    if importlib.util.find_spec("forge.world_graph") is None:
        pytest.skip("requires pinned #25 world_graph integration")
    from forge import world_graph as api
    from forge.world_assets import MANIFEST, file_hash
    src = tmp_path / "source"
    src.mkdir()
    h = np.arange(16, dtype=np.float32).reshape(4, 4)
    rows = np.array([[0, 0, 2, 0, 1, 0, 1], [3, 3, 4, .5, 2, 1, 5],
                     [12, 0, 3, 1, .75, 2, 12]], dtype=np.float32)
    np.savez_compressed(src / "world.npz", height=h, original_height=h.copy(), forest=h/16,
        water=np.zeros((4,4), np.uint8), water_vertices=np.zeros((3,3), np.float32),
        water_faces=np.array([[0,1,2]], np.int32),
        **{k: rows.copy() for k in ("trees", "grass", "ferns", "young", "broadleaf", "rocks")})
    (src / "scene.json").write_text(json.dumps({
        "protocol": "forge.world-recipe/1", "name": "test", "seed": 3,
        "extent": {"xmin": 0, "ymin": 0, "xmax": 4, "ymax": 4}, "height_origin_m": 1200,
        "width_m": 4, "height_m": 4,
        "camera": {"position": [0,0,1], "look_at": [0,1,1], "lens_mm": 22},
        "source_manifest_sha256": file_hash(MANIFEST)[0],
        "world_npz_sha256": file_hash(src / "world.npz")[0]}))
    return api, src, api.pack_world(src, tmp_path / "baseline")


def test_kernel_edit_replays_and_matches_independent_source_rebuild(world, tmp_path):
    api, source, baseline = world
    graph = import_world(baseline)
    store = tmp_path / "cas"
    addresses = select_region(graph, baseline, "world/trees", (0, 0), 5)
    assert len(addresses) == 2
    result, explanation = scale_instances(graph, baseline, store, "world/trees", addresses, 1.125,
                                          expected_source_hash=graph.source_hash)
    assert explanation["kernel_receipt"] == result.receipt["receipt_hash"]
    assert replay(graph, [result.receipt]).source_hash == result.graph.source_hash
    assert result.graph.nodes["world/terrain"].content_hash == graph.nodes["world/terrain"].content_hash
    assert result.graph.nodes["world/trees"].content_hash != graph.nodes["world/trees"].content_hash
    assert select_region(result.graph, baseline, "world/trees", (0,0), 5, object_store=store) == addresses
    exported = export_world(result.graph, baseline, tmp_path / "export", object_store=store)
    api.pack_world(source, tmp_path / "clean", tree_edit=(1.125, (0,0), 5))
    assert api.load_graph(exported) == api.load_graph(tmp_path / "clean")
    # Stable addresses can be edited again without creating new identities.
    second, _ = scale_instances(result.graph, baseline, store, "world/trees", addresses[:1], 2,
        expected_source_hash=result.graph.source_hash, parent_receipt=result.receipt["receipt_hash"])
    assert replay(graph, [result.receipt, second.receipt]).source_hash == second.graph.source_hash


def test_reject_stale_wrong_baseline_duplicate_and_unrepresentable(world, tmp_path):
    _, _, baseline = world
    graph = import_world(baseline)
    store = tmp_path / "cas"
    addresses = select_region(graph, baseline, "world/trees", (0,0), 5)
    for selection, factor, head in (
        (addresses, 2, "0"*64), (addresses + addresses[:1], 2, graph.source_hash),
        (["world/trees/instance/"+"0"*64+"/0"], 2, graph.source_hash),
        (addresses, float("inf"), graph.source_hash), (addresses, 1e100, graph.source_hash),
        (addresses, 1, graph.source_hash),
    ):
        with pytest.raises(ValueError):
            scale_instances(graph, baseline, store, "world/trees", selection, factor,
                            expected_source_hash=head)
    with pytest.raises(ValueError):
        select_region(graph, baseline, "world/trees", (0,0), -1)
    assert not store.exists()


def test_corrupt_cas_never_exports_or_reuses(world, tmp_path):
    _, _, baseline = world
    graph = import_world(baseline)
    store = tmp_path / "cas"
    addresses = select_region(graph, baseline, "world/trees", (0,0), 5)
    result, e = scale_instances(graph, baseline, store, "world/trees", addresses, 2,
                                expected_source_hash=graph.source_hash)
    (store / "objects" / (e["after_object"] + ".npy")).write_bytes(b"corrupt")
    with pytest.raises(ValueError, match="hash mismatch"):
        export_world(result.graph, baseline, tmp_path / "bad", object_store=store)
    assert not (tmp_path / "bad").exists()
    with pytest.raises(ValueError, match="corrupt"):
        scale_instances(graph, baseline, store, "world/trees", addresses, 2,
                        expected_source_hash=graph.source_hash)


def test_other_layers_keep_independent_payloads_and_reject_reordered_rows(world, tmp_path):
    _, _, baseline = world
    graph = import_world(baseline)
    store = tmp_path / "cas"
    ids = select_region(graph, baseline, "world/grass", (3,3), 1)
    changed, _ = scale_instances(graph, baseline, store, "world/grass", ids, .5,
                                expected_source_hash=graph.source_hash)
    assert changed.graph.nodes["world/trees"].content_hash == graph.nodes["world/trees"].content_hash
    assert changed.graph.nodes["world/grass"].content_hash != graph.nodes["world/grass"].content_hash
    # Simulate an unsupported replacement of row order, not a valid scale edit.
    from forge.world_instances import _store_array, _population
    old = graph.nodes["world/grass"].spec()["params"]["payload"]["grass"]
    a = np.load(baseline / "objects" / (old["object"] + ".npy"), allow_pickle=False)
    replacement = _store_array(store, a[::-1].copy())
    payload = graph.nodes["world/grass"].spec()["params"]["payload"]
    payload["grass"] = replacement
    from forge.kernel_transactions import commit
    reordered = commit(graph, [{"op":"set", "node":"world/grass", "path":["params","payload"],
                                "value":payload}], expected_source_hash=graph.source_hash)
    with pytest.raises(ValueError, match="topology changed"):
        _population(reordered.graph, baseline, store, "world/grass")


def test_reject_source_identity_change_and_extreme_numbers(world, tmp_path):
    _, _, baseline = world
    graph = import_world(baseline)
    from forge.kernel_transactions import commit
    attributes = graph.nodes["world/source"].spec()["params"]["attributes"]
    attributes["height_origin_m"] += 1
    changed = commit(graph, [{"op":"set", "node":"world/source", "path":["params","attributes"],
                              "value":attributes}], expected_source_hash=graph.source_hash)
    with pytest.raises(ValueError, match="different source worlds"):
        select_region(changed.graph, baseline, "world/trees", (0,0), 5)
    with pytest.raises(ValueError):
        select_region(graph, baseline, "world/trees", (0,0), 10**1000)
    ids = select_region(graph, baseline, "world/trees", (0,0), 5)
    with pytest.raises(ValueError):
        scale_instances(graph, baseline, tmp_path/"cas", "world/trees", ids, 10**1000,
                        expected_source_hash=graph.source_hash)


def test_sparse_overlay_replay_export_and_reversal(world, tmp_path):
    api, source, baseline = world
    graph = import_world(baseline)
    store = tmp_path / "cas"
    ids = select_region(graph, baseline, "world/trees", (0,0), 5)
    first, info = scale_instances(graph, baseline, store, "world/trees", ids, 2,
                                 expected_source_hash=graph.source_hash, sparse=True)
    assert info["protocol"] == "instance-scale-overlay/1"
    assert info["changed_scales"] == 2
    assert list((store/"objects").glob("*.npy")) == []
    assert select_region(first.graph, baseline, "world/trees", (0,0), 5, object_store=store) == ids
    second, _ = scale_instances(first.graph, baseline, store, "world/trees", ids[:1], .5,
        expected_source_hash=first.graph.source_hash, parent_receipt=first.receipt["receipt_hash"])
    third, _ = scale_instances(second.graph, baseline, store, "world/trees", ids[1:], .5,
        expected_source_hash=second.graph.source_hash, parent_receipt=second.receipt["receipt_hash"])
    assert third.graph.source_hash == graph.source_hash
    assert replay(graph, [first.receipt, second.receipt, third.receipt]).source_hash == graph.source_hash
    exported = export_world(first.graph, baseline, tmp_path/"export", object_store=store)
    api.pack_world(source, tmp_path/"clean", tree_edit=(2, (0,0), 5))
    assert api.load_graph(exported) == api.load_graph(tmp_path/"clean")
    from forge.features import inventory_graph
    assert inventory_graph(first.graph).features["storage.instance_scale_overlay"] == 1


def test_sparse_manifest_corruption_or_wrong_baseline_fails_closed(world, tmp_path):
    _, _, baseline = world
    graph = import_world(baseline)
    store = tmp_path / "cas"
    ids = select_region(graph, baseline, "world/trees", (0,0), 5)
    first, info = scale_instances(graph, baseline, store, "world/trees", ids[:1], 2,
                                  expected_source_hash=graph.source_hash, sparse=True)
    manifest = store/"objects"/(info["after_object"]+".json")
    manifest.write_bytes(b"corrupt")
    with pytest.raises(ValueError, match="hash mismatch"):
        export_world(first.graph, baseline, tmp_path/"bad", object_store=store)
    assert not (tmp_path/"bad").exists()
    with pytest.raises(ValueError, match="hash mismatch"):
        select_region(first.graph, baseline, "world/trees", (0,0), 5, object_store=store)
    with pytest.raises(ValueError, match="missing overlay"):
        export_world(first.graph, baseline, tmp_path/"missing")


def test_sparse_edits_cannot_change_non_scale_fields_or_flat_migration(world, tmp_path):
    _, _, baseline = world
    graph = import_world(baseline)
    store = tmp_path / "cas"
    ids = select_region(graph, baseline, "world/trees", (0,0), 5)
    flat, _ = scale_instances(graph, baseline, store, "world/trees", ids[:1], 2,
                              expected_source_hash=graph.source_hash)
    with pytest.raises(ValueError, match="explicit migration"):
        scale_instances(flat.graph, baseline, store, "world/trees", ids[:1], 2,
                        expected_source_hash=flat.graph.source_hash, sparse=True)
    from forge.kernel_transactions import commit
    payload = graph.nodes["world/terrain"].spec()["params"]["payload"]
    payload["height"]["storage"] = "instance-scale-overlay/1"
    with pytest.raises(ValueError, match="unsupported array storage"):
        commit(graph, [{"op":"set","node":"world/terrain","path":["params","payload"],
                        "value":payload}], expected_source_hash=graph.source_hash)


def test_sparse_rejects_invalid_encoded_scale_and_wrong_base(world, tmp_path):
    _, _, baseline = world
    from forge.world_overlay import _put_manifest
    from forge.kernel_transactions import commit
    graph = import_world(baseline)
    base = graph.nodes["world/trees"].spec()["params"]["payload"]["trees"]
    for label, forged_base, changes in (
        ("zero", base, {0:"00000000"}),
        ("nan", base, {0:"0000c07f"}),
        ("outside", base, {999:"00000040"}),
        ("wrong-base", dict(base, object="0"*64), {0:"00000040"}),
    ):
        store = tmp_path/label
        descriptor = _put_manifest(store, forged_base, changes)
        payload = {"trees": descriptor}
        forged = commit(graph, [{"op":"set", "node":"world/trees", "path":["params","payload"],
                                 "value":payload}], expected_source_hash=graph.source_hash)
        with pytest.raises(ValueError):
            export_world(forged.graph, baseline, tmp_path/(label+"-export"), object_store=store)
        assert not (tmp_path/(label+"-export")).exists()


def test_sparse_backend_reads_only_requested_rows(world, tmp_path):
    _, _, baseline = world
    from forge.world_overlay import read_instance_rows
    graph = import_world(baseline)
    store = tmp_path/"cas"
    ids = select_region(graph, baseline, "world/trees", (0,0), 5)
    edit, _ = scale_instances(graph, baseline, store, "world/trees", ids[:1], 2,
                              expected_source_hash=graph.source_hash, sparse=True)
    result = read_instance_rows(edit.graph, baseline, store, "world/trees", [2,0,0])
    assert result[:,4].tolist() == [0.75, 2, 2]
    assert result[:,0].tolist() == [12,0,0]
    with pytest.raises(ValueError, match="outside baseline"):
        read_instance_rows(edit.graph, baseline, store, "world/trees", [-1])
