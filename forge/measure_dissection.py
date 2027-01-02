"""Check persistent dissection on an imported real-world package.

This records graph/asset integrity, never physical or visual proof.
"""
import argparse
import json
from pathlib import Path
import tempfile

from .dissection import DissectionJournal
from .world_instances import select_region, scale_instances
from .world_kernel_bridge import import_world


def measure(package, asset_roots, center, radius, *, require_external=True):
    graph = import_world(package)
    with tempfile.TemporaryDirectory(prefix="forge-dissection-check-") as td:
        root = Path(td)
        journal = DissectionJournal(root/"journal")
        base = journal.create(graph, asset_roots=[package, *asset_roots],
                              require_external=require_external)
        ids = select_region(graph, package, "world/trees", center, radius)
        edited, detail = scale_instances(graph, package, root/"cas", "world/trees", ids, 1.125,
            expected_source_hash=graph.source_hash, sparse=True)
        head = journal.apply(base, [{"op":"import_kernel_receipt","receipt":edited.receipt,
                    "source_ref":"pinned world instance edit"}], asset_roots=[package, root/"cas", *asset_roots])
        pinned = journal.pin_wire(head, "world/camera")
        camera = journal.read_wire(pinned)
        after = journal.apply_wire(head, pinned, {"op":"set_parameter","path":["lens_mm"],"value":44})
        grid_hash = journal.pin_grid(after, "world/terrain", [520,410,4,4])
        grid = journal.read_grid(grid_hash)
        old_height = grid["vertices"][0]["point"][2]
        grid_head = journal.apply_grid(after, grid_hash, [{"row":520,"col":410,"value":old_height+.25}])
        check = journal.verify_history(grid_head)
        old = journal.checkout(base)
        new = journal.checkout(head)
        if old.source_hash != graph.source_hash or new.source_hash != edited.graph.source_hash:
            raise ValueError("journal checkout differs from original kernel")
        if camera["node_kind"] != "camera" or check["revisions"] != 4:
            raise ValueError("history or camera wire mismatch")
        import numpy as np
        before_grid = journal.checkout(after).nodes["world/terrain"].spec()["params"]["payload"]
        after_grid = journal.checkout(grid_head).nodes["world/terrain"].spec()["params"]["payload"]
        before = np.load(journal.asset_path(after, before_grid["height"]["object"]), mmap_mode="r")
        actual = np.load(journal.asset_path(grid_head, after_grid["height"]["object"]), mmap_mode="r")
        expected = before.copy()
        expected[520,410] = old_height+.25
        if not np.array_equal(expected, actual) or before_grid["original_height"] != after_grid["original_height"]:
            raise ValueError("terrain edit differs from independently expected samples")
        catalog = journal.asset_catalog(grid_head)
        pins = {r["path"]: {"sha256":r["sha256"], "bytes":r["bytes"]}
                for r in catalog["external"] if r["present"] and r["path"].startswith("usgs/")}
        return {"protocol":"forge.dissection-check/1", "structural_check_passed":True,
            "engine":journal.revision(grid_head)["engine"], "source_input_pins":pins,
            "external_assets_present":sum(r["present"] for r in catalog["external"]),
            "external_assets_total":len(catalog["external"]),
            "physical_proof":False, "visual_proof":False, "frontier_comparison":False,
            "proof_state":{"physical_timed_instant":"FAIL","realism":"FAIL"},
            "source_hash":graph.source_hash, "base_revision":base, "instance_revision":head,
            "camera_revision":after, "terrain_revision":grid_head, "terrain_wire":grid_hash,
            "terrain_sample":{"row":520,"col":410,"before_m":old_height,
                              "after_m":float(actual[520,410])}, "selected_instances":len(ids),
            "instance_overlay":detail["after_object"], "wire_hash":pinned,
            "verified_history":check, "asset_policy":journal.asset_catalog(after)["policy"],
            "note":"Checks canonical graph, archived bytes and replay only. "
                   "No rendered, physical, billion-node or human/animal realism claim."}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--package", type=Path, required=True)
    p.add_argument("--asset-root", type=Path, action="append", default=[])
    p.add_argument("--center", type=float, nargs=2, required=True)
    p.add_argument("--radius", type=float, required=True)
    p.add_argument("--allow-missing-external", action="store_true")
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    report = measure(args.package, args.asset_root, args.center, args.radius,
                     require_external=not args.allow_missing_external)
    with args.out.open("x", encoding="utf-8") as f:
        json.dump(report, f, indent=2, sort_keys=True, allow_nan=False)
        f.write("\n")
    print(args.out)


if __name__ == "__main__":
    main()
