"""External Cycles reference adapter for a semantic world graph.

This is a comparison backend, NOT FORGE's native renderer. It always starts
Blender afresh, never substitutes an existing image, and records its losses.
The OIDN executable and Blender are explicit local dependencies.
"""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import tempfile
import time

import numpy as np
from PIL import Image

from .world_assets import file_hash
from .world_graph import load_graph, edit_tree_scale, verify_tree_edit
from .world_closure import closure

ROOT = Path(__file__).resolve().parents[1]


def run_command(cmd, log):
    with log.open("ab") as f:
        f.write(("\nCOMMAND " + json.dumps(list(map(str, cmd))) + "\n").encode())
        f.flush()
        subprocess.run(list(map(str, cmd)), stdout=f, stderr=subprocess.STDOUT, check=True)


def write_world(graph, target):
    """Lossless array adapter for the existing external reference backend."""
    g = load_graph(graph)
    n = g["nodes"]
    attrs = n["world/root"]["attributes"]
    src = n["world/source"]["attributes"]
    terrain = n["world/terrain"]["attributes"]
    camera = n["world/camera"]["attributes"]
    materials = n["world/materials"]["attributes"]["bindings"]
    light = n["world/light"]["attributes"]
    if (materials["terrain"]["model"] != "principled"
            or materials["water"]["model"] != "dielectric" or light["model"] != "nishita"):
        raise ValueError("reference backend does not support the requested material or sky model")
    manifest = json.loads((Path(graph) / "assets.json").read_text())["assets"]
    paths = [materials["terrain"][k] for k in ("ground", "grass", "rock")]
    paths += [materials[k]["asset"] for k in ("trees", "broadleaf", "grass", "ferns", "rocks")]
    if any(p not in manifest for p in paths):
        raise ValueError("reference backend requested an unpinned asset")
    payload = {name: desc for node in n.values() for name, desc in node["payload"].items()}
    arrays = {name: np.load(Path(graph) / "objects" / (d["object"] + ".npy"),
                            allow_pickle=False) for name, d in payload.items()}
    target = Path(target)
    target.mkdir(parents=True, exist_ok=False)
    np.savez_compressed(target / "world.npz", **arrays)
    Image.fromarray(np.uint8(np.clip(arrays["forest"], 0, 1)*255)).save(target / "forest-mask.png")
    Image.fromarray(np.uint8(arrays["water"])*255).save(target / "water-mask.png")
    # Reference adapter consumes exactly the same editable arrays as the graph.
    scene = {"protocol": "forge.world-recipe/1", "name": attrs["name"],
             "seed": attrs["seed"], "extent": src["extent"],
             "height_origin_m": src["height_origin_m"],
             "width_m": terrain["width_m"], "height_m": terrain["height_m"],
             "camera": camera, "materials": materials, "light": light,
             "source_manifest_sha256": src["manifest_sha256"],
             "world_npz_sha256": file_hash(target / "world.npz")[0]}
    (target / "scene.json").write_text(json.dumps(scene, indent=2) + "\n")
    return g


def render(args):
    out = Path(args.out).absolute()
    if out.exists() or out.with_suffix(".receipt.json").exists():
        raise FileExistsError("refuse to reuse an output as a live render")
    out.parent.mkdir(parents=True, exist_ok=True)
    log = out.with_suffix(".backend.log")
    t0 = time.perf_counter_ns()
    stamp = datetime.now(timezone.utc).isoformat()
    source = Path(args.graph).absolute()
    g = load_graph(source)
    asset_closure = closure(source, args.assets, derivations=args.derived_manifest)
    edit_check = None
    with tempfile.TemporaryDirectory(prefix="forge-cycles-", dir=out.parent) as td:
        td = Path(td)
        if args.scale is not None:
            center = g["nodes"]["world/camera"]["attributes"]["position"][:2]
            changed = td / "edited"
            edit_tree_scale(source, changed, args.scale, center, args.radius)
            edit_check = verify_tree_edit(source, changed, args.scale, center,
                                          args.radius, args.source_world)
            source = changed
            g = load_graph(source)
        world = td / "world"
        write_world(source, world)
        raw = td / "raw.exr"
        events = td / "events.jsonl"
        blender = [args.blender, "-b", "-noaudio", "--factory-startup",
                   "--python-exit-code", "1", "-t", str(args.threads)]
        run_command(blender + ["-P", str(ROOT / "forge/blender_valley.py"), "--",
                    "--world", str(world), "--assets", str(Path(args.assets).absolute()),
                    "--out", str(raw), "--events", str(events), "--width", str(args.width),
                    "--height", str(args.height), "--samples", str(args.samples),
                    "--threads", str(args.threads)], log)
        for file, name in [("raw.exr", "color"), ("raw-albedo-0001.exr", "albedo"),
                           ("raw-normal-0001.exr", "normal")]:
            run_command(blender + ["-P", str(ROOT / "forge/oidn_bridge.py"), "--", "to-pfm",
                        "--input", str(td / file), "--out", str(td / (name+".pfm")),
                        "--noncolor"], log)
        run_command([args.oidn, "--device", "cpu", "--threads", str(args.threads),
                    "--hdr", str(td/"color.pfm"), "--alb", str(td/"albedo.pfm"),
                    "--nrm", str(td/"normal.pfm"), "-o", str(td/"denoised.pfm")], log)
        run_command(blender + ["-P", str(ROOT / "forge/oidn_bridge.py"), "--", "to-png",
                    "--input", str(td/"denoised.pfm"), "--out", str(td/"result.png")], log)
        with Image.open(td/"result.png") as im:
            if im.size != (args.width, args.height):
                raise ValueError("unexpected render size")
            im.verify()
        # Preserve the exact newly rendered pixels; no crop or thumbnail.
        (td/"result.png").replace(out)
        event_text = events.read_text()
    sha, size = file_hash(out)
    receipt = {"protocol": "forge.reference-render/1", "backend": "Blender Cycles CPU + OIDN CPU",
               "native_forge_backend": False, "input_root": load_graph(args.graph)["root"],
               "render_root": g["root"], "output_sha256": sha, "output_bytes": size,
               "resolution": [args.width, args.height], "samples": args.samples,
               "threads": args.threads, "start_utc": stamp,
               "asset_closure": {"bytes": asset_closure["bytes"],
                                 "count": len(asset_closure["inventory"]),
                                 "inventory_sha256": asset_closure["inventory_sha256"],
                                 "derived_manifest_sha256": asset_closure["derived_manifest_sha256"],
                                 "note": asset_closure["note"]},
               "end_utc": datetime.now(timezone.utc).isoformat(),
               "elapsed_ms": (time.perf_counter_ns()-t0)/1e6, "edit_check": edit_check,
               "source_to_target_losses": g["source_to_target_losses"],
               "visual_review": "not evaluated; never infer realism from file existence",
               "model_calls": 0, "tokens": 0, "backend_events": event_text.splitlines()}
    out.with_suffix(".receipt.json").write_text(json.dumps(receipt, indent=2)+"\n")
    print(json.dumps({"output_sha256": sha, "render_root": g["root"],
                      "resolution": receipt["resolution"]}), flush=True)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--graph", required=True)
    p.add_argument("--assets", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--blender", default="blender")
    p.add_argument("--oidn", required=True)
    p.add_argument("--width", type=int, default=1920)
    p.add_argument("--height", type=int, default=1080)
    p.add_argument("--samples", type=int, default=64)
    p.add_argument("--threads", type=int, default=8)
    p.add_argument("--scale", type=float)
    p.add_argument("--radius", type=float, default=120.)
    p.add_argument("--source-world", help="optional original world for full clean-rebuild check")
    p.add_argument("--derived-manifest", help="verified provenance for a pruned asset closure")
    a = p.parse_args()
    if min(a.width, a.height, a.samples, a.threads) <= 0:
        p.error("resolution, samples and threads must be positive")
    render(a)

if __name__ == "__main__":
    main()
