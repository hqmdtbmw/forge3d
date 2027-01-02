"""Structural/history tests only; no visual or physical proof is claimed."""
from concurrent.futures import ThreadPoolExecutor
import copy
import json
from pathlib import Path
import subprocess
import sys

import pytest

from forge.dissection import DissectionJournal, Radix, wire_features
from forge.scenegraph import compile_graph, digest
from forge.scenegraph_edits import graph_document

ROOT = Path(__file__).resolve().parents[1]


def scene(name="semantic-scene.json"):
    return compile_graph((ROOT/"examples"/name).read_text())


def test_wire_features_distinguish_geometry_from_guides_and_csg():
    graph = scene()
    box = wire_features(graph.nodes["plate.blank"].spec())
    assert sum(f["kind"] == "rectangle" for f in box) == 6
    assert sum(f["kind"] == "segment" for f in box) == 12
    assert sum(f["key"].startswith("corner/") for f in box) == 8
    sphere = wire_features(graph.nodes["ball"].spec())
    assert sum(f["kind"] == "great-circle-guide" for f in sphere) == 3
    assert any(f.get("boundary") == "smooth-no-intrinsic-edges" for f in sphere)
    cylinder = wire_features(graph.nodes["plate.bore"].spec())
    assert sum(f["kind"] == "circle" for f in cylinder) == 2
    csg = wire_features(graph.nodes["plate.drilled"].spec())
    assert [f["target"] for f in csg if f["kind"] == "construction-link"] == [
        "plate.blank", "plate.bore"]
    plane = wire_features(scene("canonical-world.json").nodes["floor.geometry"].spec())
    assert any(f["kind"] == "unbounded-plane" for f in plane)


def test_wire_edit_persists_and_replays_to_real_geometry(tmp_path):
    graph = scene()
    journal = DissectionJournal(tmp_path/"journal")
    base = journal.create(graph)
    view = journal.pin_wire(base, "plate.blank")
    assert journal.head() == base
    result = journal.apply_wire(base, view, {"op":"offset_box", "feature":"face/x+",
                                            "delta":[.02,0,0]})
    reopened = DissectionJournal(tmp_path/"journal")
    assert reopened.head() == result
    changed = reopened.checkout(result)
    assert changed.nodes["plate.blank"].spec()["params"]["size"][0] == pytest.approx(.10)
    assert reopened.checkout(base).source_hash == graph.source_hash
    assert reopened.read_wire(view)["revision"] == base
    assert reopened.verify_history(result)["revisions"] == 2
    assert changed.nodes["ball"].content_hash == graph.nodes["ball"].content_hash
    assert reopened.node_fingerprint(result, "plate.drilled") == changed.nodes["plate.drilled"].content_hash
    assert len(list(reopened.node_history(result, "plate.drilled"))) == 2
    # The analytic solid actually changed; no display-only transform.
    solid = changed.nodes["plate.blank"].artifact
    assert solid.hit((.045, .02, 0), (0,-1,0)) is not None
    assert graph.nodes["plate.blank"].artifact.hit((.045,.02,0),(0,-1,0)) is None


def test_instance_local_csg_edit_does_not_mutate_shared_definition(tmp_path):
    doc = graph_document(scene())
    doc["nodes"].append({"id":"second.instance","kind":"instance",
                         "params":{"translation":[1,0,0]},"inputs":["plate.drilled","steel"]})
    next(n for n in doc["nodes"] if n["id"]=="assembly")["inputs"].append("second.instance")
    graph = compile_graph(doc)
    journal = DissectionJournal(tmp_path)
    base = journal.create(graph)
    view = journal.pin_wire(base, "plate.blank")
    head = journal.apply_wire(base, view, {"op":"offset_box_instance","instance":"plate.instance",
        "operand_path":[0],"feature":"edge/x+,z-","delta":[.02,0,-.01]})
    result = journal.checkout(head)
    assert result.nodes["second.instance"].spec()["inputs"][0] == "plate.drilled"
    assert result.nodes["plate.blank"].content_hash == graph.nodes["plate.blank"].content_hash
    assert result.nodes["plate.instance"].spec()["inputs"][0] != "plate.drilled"
    assert result.nodes["plate.drilled"].content_hash == graph.nodes["plate.drilled"].content_hash
    assert journal.verify_history(head)["verified"]


def test_parameter_physics_history_and_historical_fork(tmp_path):
    journal = DissectionJournal(tmp_path)
    base = journal.create(scene("canonical-world.json"))
    original = journal.physics_at(base, .1)
    view = journal.pin_wire(base, "contact")
    changed = journal.apply_wire(base, view, {"op":"set_parameter","path":["gravity",1],"value":-3})
    projected = journal.physics_at(changed, .1)
    assert original["instance_translations"]["body.instance"][1] == pytest.approx(2-.5*9.81*.1**2)
    assert projected["instance_translations"]["body.instance"][1] == pytest.approx(2-.5*3*.1**2)
    assert journal.physics_at(base, .1) == original
    branch = journal.fork(base, "alternative")
    forked = branch.apply(base, [{"op":"set_parameter","node":"contact","path":["gravity",1],"value":-5}])
    assert journal.head() == changed and branch.head() == forked
    assert branch.verify_history(forked)["revisions"] == 2
    assert branch.physics_at(forked, .1)["instance_translations"]["body.instance"][1] == pytest.approx(2-.5*5*.1**2)
    with pytest.raises(ValueError, match="already exists"):
        journal.fork(base, "alternative")
    with pytest.raises(ValueError, match="invalid dissection branch"):
        journal.fork(base, "../escape")


def test_stale_invalid_or_display_only_edits_never_publish(tmp_path):
    journal = DissectionJournal(tmp_path)
    base = journal.create(scene())
    view = journal.pin_wire(base, "plate.blank")
    with pytest.raises(ValueError, match="collapses"):
        journal.apply_wire(base, view, {"op":"offset_box","feature":"face/x+","delta":[-1,0,0]})
    with pytest.raises(ValueError, match="only the selected"):
        journal.apply_wire(base, view, {"op":"offset_box","feature":"face/x+","delta":[0,1,0]})
    with pytest.raises(ValueError, match="does not support"):
        journal.apply_wire(base, view, {"op":"offset_box","feature":"face/not-real","delta":[1,0,0]})
    assert journal.head() == base
    head = journal.apply_wire(base, view, {"op":"offset_box","feature":"face/x+","delta":[.01,0,0]})
    with pytest.raises(ValueError, match="stale wire"):
        journal.apply_wire(head, view, {"op":"offset_box","feature":"face/x+","delta":[.01,0,0]})
    with pytest.raises(ValueError, match="stale journal head"):
        journal.apply(base, [{"op":"set_parameter","node":"ball","path":["radius"],"value":.02}])
    assert journal.head() == head


def test_competing_writers_compare_and_swap(tmp_path):
    journal = DissectionJournal(tmp_path)
    base = journal.create(scene())
    def writer(value):
        try:
            return DissectionJournal(tmp_path).apply(base, [
                {"op":"set_parameter","node":"ball","path":["radius"],"value":value}])
        except ValueError as exc:
            assert "stale journal head" in str(exc)
            return None
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(writer, (.02, .03)))
    assert sum(r is not None for r in results) == 1
    assert journal.head() in results
    assert journal.verify_history(journal.head())["revisions"] == 2


def test_tampered_objects_and_forged_history_fail(tmp_path):
    journal = DissectionJournal(tmp_path)
    base = journal.create(scene())
    head = journal.apply(base, [{"op":"set_parameter","node":"ball","path":["radius"],"value":.02}])
    r = journal.revision(head)
    r["operations"][0]["value"] = .04
    forged = journal.objects.put(r)
    with pytest.raises(ValueError, match="differ from kernel patches"):
        journal.verify_history(forged)
    wire = journal.pin_wire(head, "ball")
    path = journal.objects.path(wire)
    path.write_bytes(b"{}")
    with pytest.raises(ValueError, match="hash mismatch"):
        journal.read_wire(wire)


class MemoryObjects:
    def __init__(self):
        self.values = {}
        self.writes = 0
    def put(self, obj):
        h = digest(obj)
        self.values[h] = copy.deepcopy(obj)
        self.writes += 1
        return h
    def get(self, h):
        return copy.deepcopy(self.values[h])


def test_radix_structural_sharing_and_canonical_delete():
    objects = MemoryObjects()
    index = Radix(objects)
    entries = {f"node.{i}":digest({"i":i}) for i in range(5000)}
    root = index.build(entries)
    assert dict(index.items(root)) == entries
    before = objects.writes
    changed = index.change(root, "node.42", digest({"new":1}))
    assert objects.writes - before <= 65
    assert index.lookup(root, "node.42") == entries["node.42"]
    assert index.lookup(changed, "node.42") == digest({"new":1})
    restored = index.change(changed, "node.42", entries["node.42"])
    assert restored == root
    removed = index.change(root, "node.42", None)
    expected = dict(entries)
    del expected["node.42"]
    assert removed == index.build(expected)


def test_cli_entry_points(tmp_path):
    base = [sys.executable, "-m", "forge.dissection", "--store", str(tmp_path)]
    def run(*args):
        return json.loads(subprocess.check_output(base + list(args), text=True))
    rev = run("init", str(ROOT/"examples/semantic-scene.json"))["revision"]
    view = run("wire", "ball", "--revision", rev)
    action = tmp_path/"action.json"
    action.write_text(json.dumps({"op":"set_parameter","path":["radius"],"value":.02}))
    head = run("apply-wire", "--expected", rev, "--view", view["view_hash"],
               "--action", str(action))["revision"]
    assert run("verify", "--revision", head)["revisions"] == 2
    assert run("fork", "prior", "--revision", rev)["revision"] == rev
    branch = json.loads(subprocess.check_output(base + ["--branch","prior","history"], text=True))
    assert len(branch) == 1


def test_import_existing_kernel_history_and_reject_wrong_chain(tmp_path):
    from forge.kernel_transactions import commit
    graph = scene()
    first = commit(graph, [{"op":"set","node":"ball","path":["params","radius"],"value":.02}],
                   expected_source_hash=graph.source_hash)
    second = commit(first.graph, [{"op":"set","node":"ball","path":["params","radius"],"value":.03}],
                    expected_source_hash=first.graph.source_hash,
                    parent_receipt=first.receipt["receipt_hash"])
    journal = DissectionJournal(tmp_path)
    base = journal.create(graph)
    def adopt(expected, receipt):
        return journal.apply(expected, [{"op":"import_kernel_receipt","receipt":receipt,
                                         "source_ref":"prior kernel journal"}])
    with pytest.raises(ValueError, match="base mismatch"):
        adopt(base, second.receipt)
    a = adopt(base, first.receipt)
    b = adopt(a, second.receipt)
    assert journal.checkout(b).source_hash == second.graph.source_hash
    assert journal.verify_history(b)["receipt_head"] == second.receipt["receipt_hash"]
    bad = copy.deepcopy(second.receipt)
    bad["parent_receipt"] = None
    bad["receipt_hash"] = digest({k:v for k,v in bad.items() if k!="receipt_hash"})
    branch = journal.fork(a, "wrongchain")
    with pytest.raises(ValueError, match="does not match"):
        branch.apply(a, [{"op":"import_kernel_receipt","receipt":bad,"source_ref":"test"}])
    assert branch.head() == a


def test_pinned_engine_and_archived_source_are_required(tmp_path):
    journal = DissectionJournal(tmp_path)
    base = journal.create(scene())
    rev = journal.revision(base)
    engine = journal.objects.get(rev["engine"])
    assert "physics/contact.py" in engine["modules"]
    assert journal.objects.get(engine["modules"]["scenegraph.py"])["path"] == "scenegraph.py"
    engine["runtime"]["numpy"] = "different"
    rev["engine"] = journal.objects.put(engine)
    forged = journal.objects.put(rev)
    with pytest.raises(ValueError, match="pinned engine/runtime"):
        journal.checkout(forged)
    assert journal.head() == base


def test_streaming_radix_matches_bulk_and_rejects_duplicate():
    objects = MemoryObjects()
    index = Radix(objects)
    entries = [(f"part.{i}", digest({"i":i})) for i in range(500)]
    assert index.build_stream(reversed(entries)) == index.build(entries)
    with pytest.raises(ValueError, match="duplicate streamed ID"):
        index.build_stream(entries + entries[:1])
