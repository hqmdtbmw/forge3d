"""Generate and independently recheck analytic image/contact claim bundles.

Run: python -m examples.verify_analytic --out /tmp/forge-analytic-demo
The output directory must be new or empty. This is a local analytic smoke test,
not a real-device or photographic benchmark.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import platform
from pathlib import Path

import numpy as np

from forge.bench import SCENES_DIR, baselines, reference_for
from forge.evidence import verify
from forge.score import delta_e2000, trajectory_rmse


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save_json(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n",
                    encoding="utf-8")


def run_case(root, scene_id, solver, metric, unit, operator, threshold, measure, engine_revision):
    root.mkdir(parents=True)
    source = root / "source.json"
    source.write_bytes((SCENES_DIR / (scene_id + ".json")).read_bytes())
    scene = json.loads(source.read_text())
    reference = reference_for(scene)
    candidate = baselines(scene)[solver]()
    np.save(root / "reference.npy", reference, allow_pickle=False)
    np.save(root / "artifact.npy", candidate, allow_pickle=False)
    save_json(root / "profile.json", {"id": "local-analytic-cpu", "os": platform.system(),
                                      "machine": platform.machine(), "numpy": np.__version__})
    suite = {"id": scene_id + "-gate", "required": ["quality.reference"],
             "evaluator_revision": "forge.array-metrics/1",
             "rule": {"metric": metric, "unit": unit, "operator": operator, "threshold": threshold,
                      "reference": {"path": "reference.npy", "sha256": sha(root / "reference.npy")}}}
    save_json(root / "suite.json", suite)
    value = float(measure(candidate, reference))
    if operator != "<=":
        raise ValueError("analytic demo supports upper-bound rules")
    passed = value <= threshold
    (root / "evidence").mkdir()
    save_json(root / "evidence/metric.json", {"metric": metric, "value": value, "unit": unit})
    manifest = {"protocol": "forge.claim-evidence/0", "run_id": scene_id + "-" + solver,
                "execution": {"mode": "cold", "seed": 0, "evaluator_revision": "forge.array-metrics/1"},
                "candidate": {"source_sha256": sha(source), "engine_revision": engine_revision,
                              "artifact_sha256": sha(root / "artifact.npy"),
                              "artifact_bytes": (root / "artifact.npy").stat().st_size},
                "profile": {"id": "local-analytic-cpu", "descriptor_sha256": sha(root / "profile.json")},
                "suite": {"id": suite["id"], "sha256": sha(root / "suite.json")},
                "results": [{"claim_id": "quality.reference", "status": "pass" if passed else "fail",
                             "measurements": [{"metric": metric, "value": value, "unit": unit}],
                             "evidence": [{"path": "evidence/metric.json", "sha256": sha(root / "evidence/metric.json"),
                                           "kind": "comparison", "origin": "evaluator"}]}]}
    save_json(root / "manifest.json", manifest)
    # The harness pins the suite/profile it created, not candidate-supplied pins.
    report = verify(manifest, suite_path=root / "suite.json", profile_path=root / "profile.json",
                    source_path=source, artifact_path=root / "artifact.npy", evidence_root=root,
                    suite_sha256=sha(root / "suite.json"), profile_sha256=sha(root / "profile.json"),
                    engine_revision=engine_revision)
    save_json(root / "verified.json", report)
    return {"scene": scene_id, "solver": solver, "metric": metric, "value": value,
            "threshold": threshold, "verdict": report["verdict"]}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--engine-revision", default="analytic-demo-local")
    a = p.parse_args(argv)
    if a.out.exists() and any(a.out.iterdir()):
        p.error("output must be a new or empty directory")
    a.out.mkdir(parents=True, exist_ok=True)
    cases = [
        ("furnace", "furnace-grey-sphere", "pathtracer", "image.delta_e2000", "deltaE2000", "<=", .01, delta_e2000),
        ("contact-event", "sphere-drop", "event-driven", "physics.trajectory_rmse_m", "m", "<=", 1e-6, trajectory_rmse),
        ("contact-naive", "sphere-drop", "naive-euler", "physics.trajectory_rmse_m", "m", "<=", 1e-6, trajectory_rmse),
    ]
    reports = [run_case(a.out / name, scene, solver, metric, unit, op, threshold, fn, a.engine_revision)
               for name, scene, solver, metric, unit, op, threshold, fn in cases]
    expected = ["pass", "pass", "fail"]
    result = {"scope": "analytic smoke test; not physical-device evidence", "cases": reports,
              "expected_verdicts": expected,
              "passed": [r["verdict"] for r in reports] == expected}
    save_json(a.out / "summary.json", result)
    print(json.dumps(result, indent=2))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
