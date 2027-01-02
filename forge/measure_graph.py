"""Compare the graph renderer's conservative broad phase with brute-force rays.

Measures CPU ray queries only, not displayed FPS, device energy or full render
latency. A performance ratio is informational; correctness is the hard gate.
"""
from __future__ import annotations

import argparse
import json
import platform
import time
from pathlib import Path

import numpy as np

from .graph_render import GraphScene, fit_camera
from .render.camera import primary_rays
from .scenegraph import compile_graph


def measure(source: str, width=160, height=120, repeats=3) -> dict:
    if (type(width) is not int or type(height) is not int or type(repeats) is not int
            or not 1 <= width <= 1024 or not 1 <= height <= 1024 or not 1 <= repeats <= 20):
        raise ValueError("width/height must be 1..1024 and repeats 1..20")
    graph = compile_graph(source)
    scene = GraphScene(graph, fit_camera(graph, width, height))
    origins, directions = primary_rays(scene.camera)
    timings = {"reference": [], "broad_phase": []}
    max_error = 0.0
    mismatch = 0
    for _ in range(repeats):
        start = time.perf_counter()
        rt, ri = scene.intersect_reference(origins, directions)
        timings["reference"].append((time.perf_counter() - start) * 1000)
        start = time.perf_counter()
        ft, fi = scene.intersect(origins, directions)
        timings["broad_phase"].append((time.perf_counter() - start) * 1000)
        mismatch += int(np.count_nonzero(ri != fi))
        both = (ri >= 0) & (fi >= 0)
        if np.any(both):
            max_error = max(max_error, float(np.max(np.abs(rt[both] - ft[both]))))
    summaries = {k: {"samples_ms": v, "p50_ms": float(np.percentile(v, 50)),
                     "p95_ms": float(np.percentile(v, 95))} for k, v in timings.items()}
    return {"protocol": "forge.graph-ray-bench/0", "source_sha256": graph.source_hash,
            "profile": {"os": platform.system(), "machine": platform.machine(),
                        "python": platform.python_version(), "numpy": np.__version__,
                        "width": width, "height": height, "repeats": repeats},
            "scope": "CPU primary-ray intersection only; not full frame time",
            "rays_per_run": len(origins), "instances": len(scene.instances),
            "mismatched_hit_ids": mismatch, "max_t_error": max_error,
            "passed": mismatch == 0 and max_error <= 1e-9, "timings": summaries,
            "p50_speedup": summaries["reference"]["p50_ms"] / summaries["broad_phase"]["p50_ms"]}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("scene", type=Path)
    p.add_argument("--width", type=int, default=160)
    p.add_argument("--height", type=int, default=120)
    p.add_argument("--repeats", type=int, default=3)
    p.add_argument("--json", type=Path)
    a = p.parse_args(argv)
    try:
        report = measure(a.scene.read_text(encoding="utf-8"), a.width, a.height, a.repeats)
        text = json.dumps(report, indent=2, allow_nan=False)
        if a.json:
            a.json.write_text(text + "\n", encoding="utf-8")
        print(text)
        return 0 if report["passed"] else 1
    except (ValueError, OSError) as exc:
        p.exit(2, f"graph benchmark: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
