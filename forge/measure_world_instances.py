"""Compare a canonical tree edit with a full rebuild from the original world.

This is a compiler integrity check, not visual, physical or speed evidence.
"""
import argparse
import json
from pathlib import Path
import platform
import tempfile

import numpy as np

from .kernel_transactions import replay
from .world_instances import select_region, scale_instances
from .world_kernel_bridge import _api, import_world, export_world


def verify_source_assets(assets, source_meta):
    """Verify the four original geospatial inputs, then regenerate the world."""
    from .world_assets import MANIFEST, entries, file_hash
    from .world import compile_world
    assets = Path(assets).resolve(strict=True)
    if file_hash(MANIFEST)[0] != source_meta["source_manifest_sha256"]:
        raise ValueError("source manifest does not match pinned inputs")
    names = ("usgs/yosemite_dem.tif", "usgs/ortho.jpg", "usgs/nhd9-all.json", "usgs/naip4.tif")
    pins = {}
    for name in names:
        pin = entries()[name]
        path = (assets / name).resolve(strict=True)
        if not path.is_relative_to(assets) or file_hash(path) != (pin["sha256"], pin["bytes"]):
            raise ValueError("source input does not match pin: " + name)
        pins[name] = {"sha256": pin["sha256"], "bytes": pin["bytes"], "license": pin["license"]}
    with tempfile.TemporaryDirectory(prefix="forge-source-rebuild-") as td:
        rebuilt = compile_world(assets, Path(td) / "world", seed=source_meta["seed"], verify=False)
        if rebuilt["world_npz_sha256"] != source_meta["world_npz_sha256"]:
            raise ValueError("world does not match pinned source rebuild")
    return pins


def measure(source_world, center, radius, factor, source_assets=None):
    api = _api()
    source = Path(source_world).resolve(strict=True)
    meta = json.loads((source / "scene.json").read_text())
    pins = verify_source_assets(source_assets, meta) if source_assets is not None else None
    with tempfile.TemporaryDirectory(prefix="forge-instance-check-") as td:
        root = Path(td)
        baseline = api.pack_world(source, root / "baseline")
        base = api.load_graph(baseline)
        graph = import_world(baseline)
        addresses = select_region(graph, baseline, "world/trees", center, radius)
        result, explanation = scale_instances(graph, baseline, root / "cas", "world/trees",
            addresses, factor, expected_source_hash=graph.source_hash)
        rebuilt = replay(graph, [result.receipt], expected_head=result.receipt["receipt_hash"])
        if rebuilt.source_hash != result.graph.source_hash:
            raise ValueError("kernel replay differs")
        exported = export_world(result.graph, baseline, root / "export", object_store=root / "cas")
        clean = api.pack_world(source, root / "clean", tree_edit=(factor, center, radius))
        actual, expected = api.load_graph(exported), api.load_graph(clean)
        if actual != expected:
            raise ValueError("canonical edit differs from clean source rebuild")
        changed = sorted(k for k in base["nodes"]
                         if base["nodes"][k]["revision"] != actual["nodes"][k]["revision"])
        if changed != ["world/root", "world/trees"]:
            raise ValueError("unexpected legacy dependency invalidation")
        return {"protocol": "forge.instance-compiler-check/1", "compiler_check_passed": True,
            "visual_proof": False, "physical_proof": False, "frontier_comparison": False,
            "source_manifest_sha256": meta["source_manifest_sha256"],
            "source_world_npz_sha256": meta["world_npz_sha256"],
            "source_seed": meta["seed"], "source_input_pins": pins,
            "source_rebuild_verified": pins is not None, "layer": "world/trees", "center_m": list(center),
            "radius_m": radius, "scale_factor": factor, "selected_instances": len(addresses),
            "total_tree_instances": base["nodes"]["world/trees"]["payload"]["trees"]["shape"][0],
            "baseline_legacy_root": base["root"], "baseline_kernel_root": graph.source_hash,
            "edited_kernel_root": result.graph.source_hash, "edited_legacy_root": actual["root"],
            "clean_legacy_root": expected["root"], "kernel_receipt": result.receipt["receipt_hash"],
            "changed_legacy_nodes": changed, "unchanged_legacy_nodes": len(base["nodes"])-len(changed),
            "before_object": explanation["before_object"], "after_object": explanation["after_object"],
            "python": platform.python_version(), "numpy": np.__version__,
            "note": "Compiler integrity only; vegetation placement is inferred from source rasters. "
                    "No screen, render realism, timing or AI superiority claim."}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source-world", type=Path, required=True)
    p.add_argument("--source-assets", type=Path, help="verify pinned USGS inputs and rebuild source world")
    p.add_argument("--center", type=float, nargs=2, required=True)
    p.add_argument("--radius", type=float, required=True)
    p.add_argument("--factor", type=float, required=True)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    report = measure(args.source_world, tuple(args.center), args.radius, args.factor, args.source_assets)
    with args.out.open("x", encoding="utf-8") as f:
        json.dump(report, f, indent=2, sort_keys=True, allow_nan=False)
        f.write("\n")
    print(args.out)


if __name__ == "__main__":
    main()
