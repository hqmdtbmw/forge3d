"""Fit three pinned CC0 Flight Helmet texture roles, without bundling pixels."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import time
from pathlib import Path

import numpy as np

from forge.assets import AssetRoot, AssetPathError
from forge.gltf_inventory import inventory
from forge.texture_codec import MAX_SOURCE, _read_image, encode

ROOT = Path(__file__).resolve().parents[1]
ROLES = {"base_color": "BaseColor", "normal": "Normal", "metal_rough": "OcclusionRoughMetal"}


def run(asset):
    expected = json.loads((ROOT / "benchmarks/flighthelmet-source.json").read_text())
    asset = Path(asset)
    source_root = AssetRoot(asset.parent)
    manifest = inventory(asset, source_root.root)
    if (manifest["source"]["sha256"] != expected["source_sha256"] or
            manifest["inventory_sha256"] != expected["inventory_sha256"] or
            not manifest["core_resources_complete"]):
        raise ValueError("Flight Helmet source closure does not match the pinned fixture")
    source_name = source_root.source_name(asset)
    base = str(Path(source_name).parent).replace("\\", "/")
    if base == ".":
        base = ""
    records = []
    for role, suffix in ROLES.items():
        name = f"FlightHelmet_Materials_GlassPlasticMat_{suffix}.png"
        path = source_root.reference(name, base)
        resource = next((r for r in manifest["resources"] if r.get("path") == path), None)
        if not resource or resource["status"] != "present":
            raise ValueError(f"missing pinned resource {name}")
        with source_root.open(path) as stream:
            data = stream.read(MAX_SOURCE + 1)
        if len(data) > MAX_SOURCE or hashlib.sha256(data).hexdigest() != resource["sha256"]:
            raise ValueError("texture changed after source inventory")
        pixels, locked = _read_image(data)
        t0 = time.perf_counter()
        _, report = encode(pixels, role, source_bytes=data, metadata_locked=locked)
        report.update(source_sha256=resource["sha256"], elapsed_seconds=time.perf_counter()-t0,
                      source_path=path)
        records.append(report)
    return {"protocol": "forge.flighthelmet-texture-fit/0", "source_revision": expected["revision"],
            "source_inventory_sha256": manifest["inventory_sha256"],
            "profile": {"os": platform.system(), "machine": platform.machine(), "numpy": np.__version__},
            "scope": "three source textures only; no material/mesh reconstruction or rendered fidelity",
            "textures": records}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("asset", type=Path)
    p.add_argument("--out", required=True, type=Path)
    a = p.parse_args(argv)
    try:
        # The benchmark report must not overwrite any input in the asset root.
        root = AssetRoot(a.asset.parent)
        if a.out.resolve().is_relative_to(root.root):
            raise AssetPathError("write the report outside the source asset root")
        if a.out.exists():
            manifest = inventory(a.asset)
            inputs = [a.asset] + [root.root / r["path"] for r in manifest["resources"]
                                  if r["storage"] == "external" and r["status"] == "present"]
            if any(os.path.samefile(a.out, p) for p in inputs):
                raise AssetPathError("report would overwrite a source resource")
        report = run(a.asset)
        a.out.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        print(json.dumps({"passed": all(t["quality"]["passed"] for t in report["textures"]),
                          "textures": [{"role": t["role"], "mode": t["selected_mode"],
                                        "input": t["source_bytes"], "output": t["encoded_bytes"],
                                        "size_improved": t["size_improved"]} for t in report["textures"]]}, indent=2))
        return 0 if all(t["quality"]["passed"] for t in report["textures"]) else 1
    except (ValueError, OSError) as exc:
        p.exit(2, f"texture benchmark: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
