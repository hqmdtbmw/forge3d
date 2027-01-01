"""Generate a synthetic negative-control benchmark. Never a production result."""
import argparse
import hashlib
import json
from pathlib import Path

from forge.benchmark_law import evaluate


def sha(b):
    return hashlib.sha256(b).hexdigest()


def dump(path, x):
    b = (json.dumps(x, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()
    path.write_bytes(b)
    return sha(b)


def fixture():
    frontier = {"id": "fixture-frontier", "version": "synthetic", "tier": 100}
    models = [{"id": "fixture-small", "version": "synthetic", "tier": 0},
              {"id": "fixture-medium", "version": "synthetic", "tier": 1}]
    policy = {
        "protocol": "forge.benchmark-law-policy/1", "suite": "synthetic-character-v1",
        "input_sha256": sha(b"synthetic reference"), "profile_sha256": sha(b"simulated device"),
        "profile_kind": "simulated", "execution_mode": "cold", "frontier": frontier,
        "frontier_selection_sha256": sha(b"synthetic comparator selection"),
        "models": models,
        "limits": {"build_ms": 5000, "first_preview_ms": 1000, "verified_ms": 10000,
                   "edit_p95_ms": 50, "export_ms": 1800000, "export_video_seconds": 3600,
                   "cost_fraction": .01, "energy_joules": 10000, "frame_p95_ms": 33.3,
                   "frame_p99_ms": 50, "frame_window_s": 60, "cold_bytes": 5000000,
                   "size_fraction": .0005, "max_user_attempts": 1, "max_human_interventions": 0},
        "quality": {"identity": {"direction": "higher", "floor": .9, "max_regression": 0},
                    "motion_defects": {"direction": "lower", "floor": 0, "max_regression": 0},
                    "geometry": {"direction": "higher", "floor": .95, "max_regression": 0}},
        "part_kinds": ["body", "garment", "hair", "accessory", "material", "rig", "motion"],
        "transforms": {"tile": {"context": "repeated surface", "metric": "render_ms",
                                "direction": "lower", "min_gain": 1}}
    }
    def run(m, rid, cost):
        return {"run_id": rid, "model": m, "artifact_sha256": sha(rid.encode()),
                "interaction": {"user_attempts": 1, "human_interventions": 0, "model_calls": 1},
                "timing": {"build_ms": 3000, "first_preview_ms": 800, "verified_ms": 4500,
                           "export_ms": 1500000, "video_seconds": 3600,
                           "edit_samples_ms": [35]*40, "frame_samples_ms": [1000/60]*3600,
                           "frame_window_s": 60},
                "cost": {"input_tokens": 100, "output_tokens": 20, "cached_tokens": 50,
                         "api_usd": cost, "local_usd": 0, "energy_joules": 900,
                         "pricing_revision": "synthetic-price-v1"},
                "size": {"source_bytes": 10000000000, "artifact_bytes": 2000000,
                         "dependency_bytes": 1000000, "warm_delta_bytes": 2000},
                "quality": {"identity": .95, "motion_defects": 0, "geometry": .99},
                "parts": {k: {"object_id": rid + "-" + k, "replacement_verified": True,
                               "roundtrip_verified": True} for k in policy["part_kinds"]},
                "transforms": [], "transform_inventory_complete": True}
    record = {"protocol": "forge.benchmark-law-record/1", "policy_sha256": "",
              "suite": policy["suite"], "input_sha256": policy["input_sha256"],
              "profile_sha256": policy["profile_sha256"], "profile_kind": "simulated", "execution_mode": "cold",
              "collector_revision": "synthetic-fixture/1", "frontier": run(frontier, "baseline", 1),
              "candidates": [run(models[0], "small", .005), run(models[1], "medium", .008)],
              "selected": "fixture-small"}
    return policy, record


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    if any(args.out.iterdir()):
        ap.error("use an empty output directory")
    policy, record = fixture()
    ps = dump(args.out / "policy.json", policy)
    record["policy_sha256"] = ps
    rs = dump(args.out / "record.json", record)
    result = evaluate(policy, record, ps)
    dump(args.out / "verdict.json", result)
    print("SYNTHETIC ONLY: release is blocked. Pins:", ps, rs)
    print(json.dumps({"passed": result["passed"], "reasons": result["reasons"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
