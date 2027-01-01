"""Measure native-vs-Python query and preview equivalence on a declared scene."""
from __future__ import annotations

import argparse
import hashlib
import json
import platform
import time
from pathlib import Path

import numpy as np

from .graph_render import GraphScene, fit_camera, preview
from .render.camera import primary_rays
from .scenegraph import compile_graph


def measure(source, library, width=160, height=120, repeats=5):
    if not 1 <= width <= 1024 or not 1 <= height <= 1024 or not 1 <= repeats <= 20:
        raise ValueError("invalid benchmark dimensions or repeats")
    graph = compile_graph(source)
    camera = fit_camera(graph, width, height)
    python = GraphScene(graph, camera)
    native = GraphScene(graph, camera, native_library=library)
    o, d = primary_rays(camera)
    # Warm compilation of each geometry root is excluded from warm timings.
    pt, pi = python.intersect(o, d)
    nt, ni = native.intersect(o, d)
    id_errors = int(np.count_nonzero(pi != ni))
    visible = int(np.count_nonzero(pi >= 0))
    hit = (pi >= 0) & (ni >= 0)
    t_error = float(np.max(np.abs(pt[hit] - nt[hit]), initial=0))
    preview_error = float(np.max(np.abs(preview(python) - preview(native)), initial=0))
    timings = {name: {"rays": [], "preview": []} for name in ("python", "native")}
    for _ in range(repeats):
        for name, scene in (("python", python), ("native", native)):
            start = time.perf_counter()
            scene.intersect(o, d)
            timings[name]["rays"].append((time.perf_counter() - start) * 1000)
            start = time.perf_counter()
            preview(scene)
            timings[name]["preview"].append((time.perf_counter() - start) * 1000)
    summary = {name: {kind: {"samples_ms": values,
                             "p50_ms": float(np.percentile(values, 50)),
                             "p95_ms": float(np.percentile(values, 95))}
                      for kind, values in measures.items()}
               for name, measures in timings.items()}
    gates = {"has_visible_geometry": visible > 0, "hit_ids_exact": id_errors == 0,
             "t_error_le_1e_9": t_error <= 1e-9, "preview_error_le_1e_8": preview_error <= 1e-8}
    return {"protocol": "forge.native-query-bench/0", "source_sha256": graph.source_hash,
            "library_sha256": hashlib.sha256(Path(library).read_bytes()).hexdigest(),
            "profile": {"os": platform.system(), "machine": platform.machine(),
                        "python": platform.python_version(), "numpy": np.__version__,
                        "width": width, "height": height, "repeats": repeats},
            "scope": "warm CPU ray queries and direct-light preview; not display FPS or energy",
            "visible_pixels": visible, "hit_id_mismatches": id_errors, "max_t_error": t_error,
            "max_linear_preview_error": preview_error,
            "gates": gates, "passed": all(gates.values()),
            "timings": summary,
            "p50_ray_speedup": summary["python"]["rays"]["p50_ms"] / summary["native"]["rays"]["p50_ms"],
            "p50_preview_speedup": summary["python"]["preview"]["p50_ms"] / summary["native"]["preview"]["p50_ms"]}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("scene", type=Path)
    p.add_argument("--library", required=True, type=Path)
    p.add_argument("--width", type=int, default=160)
    p.add_argument("--height", type=int, default=120)
    p.add_argument("--repeats", type=int, default=5)
    p.add_argument("--json", type=Path)
    a = p.parse_args(argv)
    try:
        result = measure(a.scene.read_text(encoding="utf-8"), a.library, a.width, a.height, a.repeats)
        text = json.dumps(result, indent=2, allow_nan=False)
        if a.json:
            a.json.write_text(text + "\n", encoding="utf-8")
        print(text)
        return 0 if result["passed"] else 1
    except (ValueError, OSError) as exc:
        p.exit(2, f"native benchmark: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
