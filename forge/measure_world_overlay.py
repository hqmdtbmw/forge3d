"""Measure sparse edit storage against the flat path on a rebuilt source world.

This measures new edit objects, not total world size, visual fidelity, device
performance, or physical capture. Both outputs must match a clean source rebuild.
"""
import argparse
import json
from pathlib import Path
import tempfile

from .kernel_transactions import replay
from .measure_world_instances import verify_source_assets
from .world_instances import select_region, scale_instances
from .world_kernel_bridge import _api, import_world, export_world


def measure(source_world, source_assets, center, radius, factor):
    api = _api()
    source = Path(source_world).resolve(strict=True)
    meta = json.loads((source / "scene.json").read_text())
    pins = verify_source_assets(source_assets, meta)
    with tempfile.TemporaryDirectory(prefix="forge-overlay-check-") as td:
        tmp = Path(td)
        baseline = api.pack_world(source, tmp/"baseline")
        base_graph = api.load_graph(baseline)
        graph = import_world(baseline)
        addresses = select_region(graph, baseline, "world/trees", center, radius)
        if not addresses:
            raise ValueError("empty region")
        cases = []
        for label, selected in (("one", addresses[:1]), ("region", addresses)):
            flat, fi = scale_instances(graph, baseline, tmp/(label+"-flat"), "world/trees",
                selected, factor, expected_source_hash=graph.source_hash)
            sparse, si = scale_instances(graph, baseline, tmp/(label+"-sparse"), "world/trees",
                selected, factor, expected_source_hash=graph.source_hash, sparse=True)
            if replay(graph, [sparse.receipt]).source_hash != sparse.graph.source_hash:
                raise ValueError("sparse replay mismatch")
            a = export_world(flat.graph, baseline, tmp/(label+"-flat-export"),
                             object_store=tmp/(label+"-flat"))
            b = export_world(sparse.graph, baseline, tmp/(label+"-sparse-export"),
                             object_store=tmp/(label+"-sparse"))
            ag, bg = api.load_graph(a), api.load_graph(b)
            if ag != bg:
                raise ValueError("sparse and flat export differ")
            clean = None
            if label == "region":
                p = api.pack_world(source, tmp/"clean", tree_edit=(factor, center, radius))
                clean = api.load_graph(p)["root"]
                if clean != bg["root"]:
                    raise ValueError("sparse result differs from full source rebuild")
            cases.append({"case": label, "selected": len(selected),
                "flat_new_object_bytes": flat.graph.nodes["world/trees"].spec()["params"]["payload"]["trees"]["bytes"],
                "sparse_new_manifest_bytes": si["storage_bytes"],
                "sparse_changed_scales": si["changed_scales"], "export_root": bg["root"],
                "clean_source_rebuild_root": clean, "kernel_replay_verified": True})
        return {"protocol": "forge.instance-overlay-check/1", "compiler_check_passed": True,
            "source_rebuild_verified": True, "source_input_pins": pins,
            "source_world_npz_sha256": meta["world_npz_sha256"],
            "source_manifest_sha256": meta["source_manifest_sha256"], "seed": meta["seed"],
            "baseline_root": base_graph["root"], "center_m": list(center), "radius_m": radius,
            "scale_factor": factor, "cases": cases, "physical_proof": False, "visual_proof": False,
            "frontier_comparison": False,
            "note": "Only new edit-object bytes are compared. Baseline assets are still required. "
                    "No latency, total compression, rendering, device or AI superiority claim."}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source-world", type=Path, required=True)
    p.add_argument("--source-assets", type=Path, required=True)
    p.add_argument("--center", type=float, nargs=2, required=True)
    p.add_argument("--radius", type=float, required=True)
    p.add_argument("--factor", type=float, required=True)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    report = measure(args.source_world, args.source_assets, tuple(args.center), args.radius, args.factor)
    with args.out.open("x", encoding="utf-8") as f:
        json.dump(report, f, indent=2, sort_keys=True, allow_nan=False)
        f.write("\n")
    print(args.out)


if __name__ == "__main__":
    main()
