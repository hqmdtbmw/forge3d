"""Reproducible *compiler* timings. Never reports a file write as a visible frame.

Process-cold means a fresh Python interpreter with no scene output cache. OS
page cache is uncontrolled. Warm means a resident Python process and verified
source files, not reuse of a compiled scene. Visual/device gates remain untested
until a real presentation collector supplies evidence.
"""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile
import time

import numpy as np
from .world import compile_world
from .world_assets import check, file_hash
from .world_graph import (pack_world, load_graph, edit_tree_scale,
                          verify_tree_edit, target_manifest, canonical, digest)


def utc():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def stats(xs):
    a = np.asarray(xs, dtype=np.float64)
    if not len(a):
        return None
    # Nearest-rank percentiles: p99 of 20 is the worst observed run.
    ordered = np.sort(a)
    rank = lambda p: float(ordered[max(0, math.ceil(p * len(a)) - 1)])
    return {"n": len(a), "min_ms": float(ordered[0]),
            "median_ms": float(np.median(a)), "p95_ms": rank(.95),
            "p99_ms": rank(.99), "max_ms": float(ordered[-1])}


def build(assets, out, verify):
    out = Path(out)
    compile_world(assets, out / "world", verify=verify)
    pack_world(out / "world", out / "graph")
    return load_graph(out / "graph")["root"]


def edit(source, out, factor, center, radius):
    result = edit_tree_scale(source, out, factor, center, radius)
    return result["after"]


def worker(args):
    if args.operation == "build":
        result = build(args.assets, args.out, True)
    else:
        result = edit(args.source, args.out, args.factor, args.center, args.radius)
    print(json.dumps({"root": result}), flush=True)


def run(args):
    if args.runs < 1:
        raise ValueError("runs must be positive")
    output = Path(args.out).absolute()
    output.mkdir(parents=True, exist_ok=False)
    events = output / "runs.jsonl"
    rows = []
    assets = Path(args.assets).absolute()
    start = utc()
    with tempfile.TemporaryDirectory(prefix="forge-bench-", dir=args.temp) as td:
        temp = Path(td)
        # Baseline graph is constructed now from the source, not a rendered cache.
        baseline = temp / "baseline"
        baseline.mkdir()
        baseline_root = build(assets, baseline, True)
        graph = baseline / "graph"
        meta = json.loads((baseline / "world/scene.json").read_text())
        center = meta["camera"]["position"][:2]
        factor, radius = 1.2, 120.
        # Source closure is verified once for the resident-process cohort.
        check(assets)
        for cohort in ("cold_build", "warm_build", "cold_edit", "warm_edit"):
            for i in range(args.runs):
                dest = temp / f"{cohort}-{i}"
                cold = cohort.startswith("cold")
                building = cohort.endswith("build")
                cmd = [sys.executable, "-m", "forge.world_bench", "worker",
                       "--operation", "build" if building else "edit",
                       "--assets", str(assets), "--source", str(graph),
                       "--out", str(dest), "--factor", str(factor),
                       "--radius", str(radius), "--center", *map(str, center)]
                wall_start, t0 = utc(), time.perf_counter_ns()
                row = {"cohort": cohort, "run": i+1, "start_utc": wall_start,
                       "cache": ("fresh-process; OS page cache uncontrolled" if cold
                                 else "resident-process; source files verified; no scene output reuse"),
                       "entrypoint": (["python", "-m", "forge.world_bench", "worker",
                                        "--operation", "build" if building else "edit",
                                        "--assets", "<assets>", "--source", "<baseline-graph>",
                                        "--out", "<fresh-run-directory>", "--factor", str(factor),
                                        "--radius", str(radius), "--center", *map(str, center)]
                                      if cold else ("build(..., verify=False)" if building else "edit(...)")),
                       "execution_argv_sha256": digest(cmd) if cold else None,
                       "input_root": baseline_root if not building else meta["source_manifest_sha256"]}
                try:
                    if cold:
                        p = subprocess.run(cmd, capture_output=True, text=True, check=True)
                        root = json.loads(p.stdout)["root"]
                    elif building:
                        dest.mkdir()
                        root = build(assets, dest, False)
                    else:
                        root = edit(graph, dest, factor, center, radius)
                    row.update(root=root, success=True)
                except Exception as e:
                    row.update(success=False, error=repr(e), root=None)
                row.update(elapsed_ms=(time.perf_counter_ns()-t0)/1e6, end_utc=utc())
                rows.append(row)
                with events.open("a") as f:
                    f.write(json.dumps(row, sort_keys=True) + "\n")
                    f.flush()
                print(cohort, i+1, round(row["elapsed_ms"], 1), row["success"], flush=True)
                import shutil
                shutil.rmtree(dest, ignore_errors=True)
        # Independent full source-to-graph rebuild vs incremental edit.
        edited = temp / "edit-check"
        edit_tree_scale(graph, edited, factor, center, radius)
        clean_check = verify_tree_edit(graph, edited, factor, center, radius, baseline / "world")
        graph_data = load_graph(graph)
        native = target_manifest(graph_data, capabilities=[])
        manifest = json.loads((graph / "assets.json").read_text())["assets"]
        runtime_assets = {k:v for k,v in manifest.items()
                          if not k.startswith(("usgs/", "reference/"))}
        graph_bytes = sum(p.stat().st_size for p in graph.rglob("*") if p.is_file())
        runtime_bytes = sum(x["bytes"] for x in runtime_assets.values())
        sizes = {"source_assets_bytes": sum(x["bytes"] for x in manifest.values()),
                 "retained_runtime_asset_bytes": runtime_bytes,
                 "graph_plus_retained_runtime_asset_bytes": graph_bytes + runtime_bytes,
                 "size_note": "Graph alone excludes external pinned PBR/mesh assets. No self-contained compression ratio claimed.",
                 "graph_logical_bytes": graph_bytes,
                 "world_npz_bytes": (baseline / "world/world.npz").stat().st_size,
                 "source_asset_count": len(manifest)}
    summary = {c: stats([r["elapsed_ms"] for r in rows if r["cohort"] == c])
               for c in ("cold_build", "warm_build", "cold_edit", "warm_edit")}
    all_ok = all(r["success"] for r in rows)
    builds = {r["root"] for r in rows if r["cohort"].endswith("build") and r["success"]}
    edits = {r["root"] for r in rows if r["cohort"].endswith("edit") and r["success"]}
    checks = {
        "compiler_runs_complete": all_ok and len(rows) == 4*args.runs,
        "four_cohorts_at_least_20": args.runs >= 20,
        "deterministic_build": len(builds) == 1 and builds == {baseline_root},
        "deterministic_edit": len(edits) == 1,
        "incremental_equals_full_source_rebuild": clean_check["passed"] and clean_check["full_source_rebuild_checked"],
        "native_backend_supported": native["supported"],
        "visual_realism_reference_review": None,
        "full_resolution_correct_visible_frame": None,
        "TFCV_p95_p99_le_1000ms": None, "TTFS_p95_p99_le_1000ms": None,
        "ETV_p95_p99_le_1000ms": None, "ETS_p95_p99_le_1000ms": None,
        "physical_device_fps": None, "largest_ai_paired_comparator": None,
        "smallest_model_quality_and_cost": None, "export_quality_and_time": None,
        "all_parts_editable_and_replaceable": None, "no_quality_regression": None,
        "apparent_downgrades_are_enhancements": None,
        "signed_physical_capture": None, "billion_fold_measured": None,
    }
    report = {"protocol": "forge.compiler-benchmark/1", "start_utc": start, "end_utc": utc(),
              "scope": "compiler file/graph wall time only; not visible frame, render, or export",
              "device": {"kind": "cloud-or-local-unverified", "platform": platform.platform(),
                         "machine": platform.machine(), "logical_cpu_count": os.cpu_count(),
                         "physical_budget_device": False},
              "percentile": "nearest-rank p95/p99; median midpoint",
              "code_sha256": {name: file_hash(Path(__file__).parent / name)[0] for name in
                              ("world.py", "world_assets.py", "world_graph.py", "world_bench.py")},
              "runs_per_cohort": args.runs, "summary": summary, "checks": checks,
              "proof_passed": all(v is True for v in checks.values()),
              "source_root": baseline_root, "clean_edit_check": clean_check,
              "sizes": sizes, "native_target": native,
              "model": {"tier": "none; deterministic compiler", "calls": 0, "tokens": 0,
                        "api_cost_usd": 0, "largest_ai_comparator": None,
                        "relative_cost": None},
              "billion_fold_target": 10**9, "raw_runs_sha256": file_hash(events)[0]}
    report["report_sha256"] = digest(report)
    (output / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"report": str(output / "report.json"), "proof_passed": report["proof_passed"],
                      "summary": summary}, indent=2), flush=True)


def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="action", required=True)
    r = sub.add_parser("run")
    r.add_argument("--assets", required=True)
    r.add_argument("--out", required=True)
    r.add_argument("--runs", type=int, default=20)
    r.add_argument("--temp", default=None)
    w = sub.add_parser("worker")
    w.add_argument("--operation", choices=["build", "edit"], required=True)
    w.add_argument("--assets", required=True)
    w.add_argument("--source", required=True)
    w.add_argument("--out", required=True)
    w.add_argument("--factor", type=float, required=True)
    w.add_argument("--radius", type=float, required=True)
    w.add_argument("--center", type=float, nargs=2, required=True)
    a = p.parse_args()
    worker(a) if a.action == "worker" else run(a)

if __name__ == "__main__":
    main()
