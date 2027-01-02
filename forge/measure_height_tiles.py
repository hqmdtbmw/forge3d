"""Measure exact height storage on a supplied world package, not visual proof."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import tempfile
import time

import numpy as np

from .dissection import DissectionJournal
from .height_tiles import TileArray
from .world_kernel_bridge import export_world, import_world


def measure(package, assets, row, col, delta, tile_shape, *, require_external=True):
    graph = import_world(package)
    with tempfile.TemporaryDirectory(prefix="forge-height-study-") as td:
        root = Path(td)
        j = DissectionJournal(root/"journal")
        base = j.create(graph, asset_roots=[package,*assets], require_external=require_external)
        flat = j.fork(base, "flat")
        node = "world/terrain"
        window = [row, col, 2, 2]
        flat_view = flat.pin_grid(base, node, window)
        old_height = flat.read_grid(flat_view)["vertices"][0]["point"][2]
        changes = [{"row":row,"col":col,"value":old_height+delta}]
        flat_head = flat.apply_grid(base, flat_view, changes)
        flat_desc = flat.checkout(flat_head).nodes[node].spec()["params"]["payload"]["height"]
        flat_array = np.load(j.blobs.verify(flat_desc["object"],flat_desc["bytes"]),
                             mmap_mode="r",allow_pickle=False)

        t = time.perf_counter()
        tiled = j.tile_grid(base, node, tile_shape)
        migration_seconds = time.perf_counter()-t
        before_desc = j.checkout(tiled).nodes[node].spec()["params"]["payload"]
        before = TileArray(before_desc["height"], j.blobs)
        view = j.pin_grid(tiled, node, window)
        t = time.perf_counter()
        head = j.apply_grid(tiled, view, changes)
        edit_seconds = time.perf_counter()-t
        after_desc = j.checkout(head).nodes[node].spec()["params"]["payload"]
        after = TileArray(after_desc["height"], j.blobs)
        actual = after.materialize()
        if (actual.dtype.str != flat_array.dtype.str or actual.tobytes() != flat_array.tobytes()
                or before_desc["original_height"] != after_desc["original_height"]):
            raise ValueError("tiled edit differs from flat reference")
        changed = [(a,b) for a,b in zip(before.obj["tiles"],after.obj["tiles"]) if a != b]
        new_tile_objects = {b["object"]:b["bytes"] for _,b in changed}
        restored = j.restore_assets(head, root/"restored", require_complete=require_external)
        exported = export_world(j.checkout(head), package, root/"legacy", object_store=restored)
        legacy = import_world(exported)
        legacy_desc = legacy.nodes[node].spec()["params"]["payload"]["height"]
        legacy_array = np.load(exported/"objects"/(legacy_desc["object"]+".npy"),mmap_mode="r")
        if legacy_array.dtype.str != actual.dtype.str or legacy_array.tobytes()!=actual.tobytes():
            raise ValueError("legacy export differs from tiled scene")
        history = j.verify_history(head)
        catalog = j.asset_catalog(head)
        return {
            "protocol":"forge.height-tile-study/1", "structural_check_passed":True,
            "source_hash":graph.source_hash, "source_height":graph.nodes[node].spec()["params"]["payload"]["height"],
            "tile_shape":tile_shape, "grid_shape":list(actual.shape), "dtype":actual.dtype.str,
            "edit":{"row":row,"col":col,"before_m":old_height,"after_m":float(actual[row,col])},
            "tile_count":len(after.obj["tiles"]), "changed_tiles":len(changed),
            "new_tile_object_bytes":sum(new_tile_objects.values()),
            "new_manifest_bytes":after_desc["height"]["bytes"],
            "flat_result_npy_bytes":flat_desc["bytes"],
            "logical_bitwise_equal_to_flat":True, "legacy_export_bitwise_equal":True,
            "original_height_unchanged":True,
            "single_run_wall_seconds":{"migration":migration_seconds,"journal_edit":edit_seconds},
            "history_verified":history["verified"],
            "external_assets_present":sum(x["present"] for x in catalog["external"]),
            "external_assets_total":len(catalog["external"]),
            "source_input_pins":{x["path"]:x["sha256"] for x in catalog["external"]
                                 if x["present"] and x["path"].startswith("usgs/")},
            "physical_timed_instant":"FAIL", "realism":"FAIL", "frontier_comparison":False,
            "benchmark_law":{
                "largest_ai_comparator":"not measured; no paired frontier run",
                "model_tier":"none: deterministic compiler only",
                "ai_api_calls":0, "ai_token_cost":0, "local_energy_cost":"unmeasured",
                "build_preview_video_export":"not measured",
                "separability":"height, original height and other graph nodes remain separate",
                "contextual_enhancement":"bitwise-equal height samples; other quality not evaluated"},
            "scale_law":{
                "target_ratio":1_000_000_000,
                "measured_new_height_data_ratio":flat_desc["bytes"] / (
                    sum(new_tile_objects.values()) + after_desc["height"]["bytes"]),
                "scope":"new height tile objects plus full manifest vs flat edited NPY only",
                "billion_fold_achieved":False},
            "note":"Structural data study only. Byte counts exclude prior tiles, original height, "
                   "graph, receipts and archive overhead. Journal validation scans the full "
                   "asset closure; timings are one local run, not display or physical-device proof."
        }


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--package",type=Path,required=True)
    p.add_argument("--asset-root",type=Path,action="append",default=[])
    p.add_argument("--sample",type=int,nargs=2,required=True)
    p.add_argument("--delta",type=float,required=True)
    p.add_argument("--tile-shape",type=int,nargs=2,default=[64,64])
    p.add_argument("--allow-missing-external",action="store_true")
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    report=measure(a.package,a.asset_root,*a.sample,a.delta,a.tile_shape,
                   require_external=not a.allow_missing_external)
    with a.out.open("x",encoding="utf-8") as f:
        json.dump(report,f,indent=2,sort_keys=True,allow_nan=False)
        f.write("\n")


if __name__=="__main__":
    main()
