"""FORGE benchmark-law gate. Evaluate pinned, independently collected run records.

This is a policy/evidence gate, not a benchmark runner or a proof of authorship.
The caller must obtain policy and evidence digests from a trusted coordinator.
Candidate-authored JSON, synthetic timings and unpinned data cannot certify a run.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import re

SHA = re.compile(r"[0-9a-f]{64}\Z")
LIMIT_BYTES = 8 * 1024 * 1024
TIME_FIELDS = ("build_ms", "first_preview_ms", "verified_ms", "export_ms", "video_seconds")
BUDGET_FIELDS = ("build_ms", "first_preview_ms", "verified_ms", "edit_p95_ms",
                 "export_ms", "export_video_seconds", "cost_fraction", "energy_joules",
                 "frame_p95_ms", "frame_p99_ms", "frame_window_s", "cold_bytes", "size_fraction",
                 "max_user_attempts", "max_human_interventions")


class Invalid(ValueError):
    pass


def _pairs(pairs):
    d = dict(pairs)
    if len(d) != len(pairs):
        raise Invalid("duplicate JSON field")
    return d


def _bad(v):
    raise Invalid("non-finite JSON: " + v)


def load(path, expected_sha256):
    if not isinstance(expected_sha256, str) or not SHA.fullmatch(expected_sha256):
        raise Invalid("a trusted SHA-256 pin is required")
    with Path(path).open("rb") as f:
        b = f.read(LIMIT_BYTES + 1)
    if len(b) > LIMIT_BYTES or hashlib.sha256(b).hexdigest() != expected_sha256:
        raise Invalid("input size or digest mismatch")
    try:
        return json.loads(b, object_pairs_hook=_pairs, parse_constant=_bad)
    except (ValueError, UnicodeError, RecursionError) as exc:
        raise Invalid(f"invalid JSON: {exc}") from exc


def fields(x, required, optional=()):
    if not isinstance(x, dict) or not set(required) <= x.keys() or x.keys() - set(required) - set(optional):
        raise Invalid(f"expected {sorted(required)}, optional {sorted(optional)}")


def string(x):
    if not isinstance(x, str) or not x.strip() or len(x) > 1024:
        raise Invalid("expected nonempty bounded string")


def digest(x):
    if not isinstance(x, str) or not SHA.fullmatch(x):
        raise Invalid("invalid SHA-256")


def number(x, *, minimum=0):
    try:
        valid = type(x) in (int, float) and math.isfinite(x) and x >= minimum
    except OverflowError:
        valid = False
    if not valid:
        raise Invalid(f"expected finite number >= {minimum}")


def names(x):
    if not isinstance(x, list) or not x or len(x) > 256:
        raise Invalid("expected nonempty bounded name list")
    for n in x:
        string(n)
    if len(set(x)) != len(x):
        raise Invalid("duplicate name")


def model(x):
    fields(x, ("id", "version", "tier"))
    string(x["id"]); string(x["version"])
    if type(x["tier"]) is not int or not 0 <= x["tier"] <= 100:
        raise Invalid("invalid model tier")


def key(x):
    return (x["id"], x["version"], x["tier"])


def validate_policy(p):
    fields(p, ("protocol", "suite", "input_sha256", "profile_sha256", "profile_kind",
               "frontier", "frontier_selection_sha256", "execution_mode", "models", "limits",
               "quality", "part_kinds", "transforms"))
    if p["protocol"] != "forge.benchmark-law-policy/1" or p["profile_kind"] not in ("physical", "simulated"):
        raise Invalid("unsupported policy or profile")
    string(p["suite"])
    if p["execution_mode"] not in ("cold", "warm"):
        raise Invalid("invalid execution mode")
    for k in ("input_sha256", "profile_sha256", "frontier_selection_sha256"):
        digest(p[k])
    model(p["frontier"])
    if not isinstance(p["models"], list) or not 1 <= len(p["models"]) <= 32:
        raise Invalid("invalid tested model ladder")
    for m in p["models"]:
        model(m)
    tiers = [m["tier"] for m in p["models"]]
    if tiers != sorted(set(tiers)) or len({(m["id"], m["version"]) for m in p["models"]}) != len(tiers):
        raise Invalid("model ladder must have distinct models and increasing tiers")
    fields(p["limits"], BUDGET_FIELDS)
    for v in p["limits"].values():
        number(v)
    for k in ("max_user_attempts", "max_human_interventions"):
        if type(p["limits"][k]) is not int:
            raise Invalid("attempt and intervention limits must be integers")
    if p["limits"]["max_user_attempts"] < 1:
        raise Invalid("at least one user attempt must be permitted")
    if p["limits"]["export_video_seconds"] <= 0:
        raise Invalid("export duration must be positive")
    names(p["part_kinds"])
    if not isinstance(p["quality"], dict) or not p["quality"]:
        raise Invalid("quality metrics required")
    for name, q in p["quality"].items():
        string(name); fields(q, ("direction", "floor", "max_regression"))
        if q["direction"] not in ("higher", "lower"):
            raise Invalid("invalid metric direction")
        number(q["floor"], minimum=-1e300); number(q["max_regression"])
    if not isinstance(p["transforms"], dict):
        raise Invalid("invalid transform policy")
    for name, t in p["transforms"].items():
        string(name); fields(t, ("context", "metric", "direction", "min_gain"))
        string(t["context"]); string(t["metric"]); number(t["min_gain"])
        if t["direction"] not in ("higher", "lower") or t["min_gain"] <= 0:
            raise Invalid("transform needs a positive gain and metric direction")
        if t["metric"] in p["quality"] and t["direction"] != p["quality"][t["metric"]]["direction"]:
            raise Invalid("transform metric direction contradicts protected metric")
    return p


def p95(values):
    # Nearest-rank; no interpolation or filtering of slow samples.
    return sorted(values)[math.ceil(.95 * len(values)) - 1]


def validate_run(r, policy):
    fields(r, ("run_id", "model", "artifact_sha256", "timing", "cost", "quality",
               "parts", "transforms", "transform_inventory_complete", "size", "interaction"))
    string(r["run_id"]); model(r["model"]); digest(r["artifact_sha256"])
    fields(r["interaction"], ("user_attempts", "human_interventions", "model_calls"))
    for v in r["interaction"].values():
        if type(v) is not int or v < 0:
            raise Invalid("invalid interaction count")
    if r["interaction"]["user_attempts"] < 1:
        raise Invalid("at least one user attempt is required")
    fields(r["timing"], (*TIME_FIELDS, "edit_samples_ms", "frame_samples_ms", "frame_window_s"))
    for k in TIME_FIELDS:
        number(r["timing"][k])
    t = r["timing"]
    if t["video_seconds"] <= 0 or t["verified_ms"] < max(t["build_ms"], t["first_preview_ms"]):
        raise Invalid("inconsistent timing milestones")
    samples = t["edit_samples_ms"]
    if not isinstance(samples, list) or not 20 <= len(samples) <= 100000:
        raise Invalid("at least 20 edit samples required")
    for v in samples:
        number(v)
    frames = t["frame_samples_ms"]
    number(t["frame_window_s"])
    if (not isinstance(frames, list) or not 120 <= len(frames) <= 100000
            or t["frame_window_s"] <= 0):
        raise Invalid("a sustained frame interval trace is required")
    for v in frames:
        number(v)
        if v <= 0:
            raise Invalid("frame intervals must be positive")
    if abs(sum(frames)/1000 - t["frame_window_s"]) > max(.05, .01*t["frame_window_s"]):
        raise Invalid("frame trace duration does not match observation window")
    fields(r["size"], ("source_bytes", "artifact_bytes", "dependency_bytes", "warm_delta_bytes"))
    for v in r["size"].values():
        if type(v) is not int or v < 0:
            raise Invalid("invalid size count")
    if r["size"]["source_bytes"] <= 0 or r["size"]["warm_delta_bytes"] > (
            r["size"]["artifact_bytes"] + r["size"]["dependency_bytes"]):
        raise Invalid("invalid source or warm size")
    fields(r["cost"], ("input_tokens", "output_tokens", "cached_tokens", "api_usd",
                       "local_usd", "energy_joules", "pricing_revision"))
    c = r["cost"]
    for k in ("input_tokens", "output_tokens", "cached_tokens"):
        if type(c[k]) is not int or c[k] < 0:
            raise Invalid("invalid token count")
    if c["cached_tokens"] > c["input_tokens"]:
        raise Invalid("cached tokens exceed total input")
    for k in ("api_usd", "local_usd", "energy_joules"):
        number(c[k])
    string(c["pricing_revision"])
    fields(r["quality"], policy["quality"].keys())
    for v in r["quality"].values():
        number(v, minimum=-1e300)
    if not isinstance(r["parts"], dict):
        raise Invalid("parts must be a map")
    for k, part in r["parts"].items():
        string(k); fields(part, ("object_id", "replacement_verified", "roundtrip_verified"))
        string(part["object_id"])
        if any(type(part[f]) is not bool for f in ("replacement_verified", "roundtrip_verified")):
            raise Invalid("invalid part verification")
    if not isinstance(r["transforms"], list) or type(r["transform_inventory_complete"]) is not bool:
        raise Invalid("invalid transformation inventory")
    seen = set()
    for t in r["transforms"]:
        fields(t, ("id", "before", "after", "context"))
        string(t["id"]); string(t["context"])
        for snapshot in ("before", "after"):
            values = t[snapshot]
            if not isinstance(values, dict) or not set(policy["quality"]) <= values.keys():
                raise Invalid("transform must measure every protected quality metric")
            for k, v in values.items():
                string(k); number(v, minimum=-1e300)
        if t["before"].keys() != t["after"].keys():
            raise Invalid("transform snapshots must measure the same metrics")
        rule = policy["transforms"].get(t["id"])
        if rule and rule["metric"] not in t["before"]:
            raise Invalid("transform is missing its contextual gain metric")
        if t["id"] in seen:
            raise Invalid("duplicate transformation")
        seen.add(t["id"])


def _run_gates(r, baseline, p):
    t, c, b = r["timing"], r["cost"], p["limits"]
    base_cost = baseline["cost"]["api_usd"] + baseline["cost"]["local_usd"]
    cost = c["api_usd"] + c["local_usd"]
    failures = []
    def check(ok, reason):
        if not ok:
            failures.append(reason)
    for k in ("build_ms", "first_preview_ms", "verified_ms"):
        check(t[k] <= b[k], k)
    check(r["interaction"]["user_attempts"] <= b["max_user_attempts"], "user_attempts")
    check(r["interaction"]["human_interventions"] <= b["max_human_interventions"], "human_interventions")
    latency = p95(t["edit_samples_ms"])
    check(latency <= b["edit_p95_ms"], "edit_p95_ms")
    # Normalize to the target video duration. Do not extrapolate a tiny clip:
    # the observed export must itself cover at least the policy duration.
    check(t["video_seconds"] >= b["export_video_seconds"], "export_duration_coverage")
    check(t["export_ms"] <= b["export_ms"], "export_ms")
    check(cost <= base_cost * b["cost_fraction"], "cost_fraction")
    check(c["energy_joules"] <= b["energy_joules"], "energy_joules")
    size = r["size"]
    cold = size["artifact_bytes"] + size["dependency_bytes"]
    check(size["source_bytes"] == baseline["size"]["source_bytes"], "source_size_mismatch")
    check(cold <= b["cold_bytes"], "cold_bytes")
    check(cold <= size["source_bytes"] * b["size_fraction"], "size_fraction")
    check(t["frame_window_s"] >= b["frame_window_s"], "frame_window_s")
    f95 = p95(t["frame_samples_ms"])
    f99 = sorted(t["frame_samples_ms"])[math.ceil(.99 * len(t["frame_samples_ms"])) - 1]
    check(f95 <= b["frame_p95_ms"], "frame_p95_ms")
    check(f99 <= b["frame_p99_ms"], "frame_p99_ms")
    for name, q in p["quality"].items():
        value, ref = r["quality"][name], baseline["quality"][name]
        sign = 1 if q["direction"] == "higher" else -1
        check(sign * value >= sign * q["floor"], "quality_floor:" + name)
        check(sign * (value - ref) >= -q["max_regression"], "quality_vs_frontier:" + name)
    ids = []
    for kind in p["part_kinds"]:
        part = r["parts"].get(kind)
        check(part is not None and part["replacement_verified"] and part["roundtrip_verified"],
              "separability:" + kind)
        if part:
            ids.append(part["object_id"])
    check(len(ids) == len(set(ids)), "parts_baked_together")
    check(r["transform_inventory_complete"], "transform_inventory")
    for tr in r["transforms"]:
        rule = p["transforms"].get(tr["id"])
        if not rule or rule["context"] != tr["context"]:
            failures.append("unapproved_transform:" + tr["id"])
            continue
        sign = 1 if rule["direction"] == "higher" else -1
        metric = rule["metric"]
        check(sign * (tr["after"][metric] - tr["before"][metric]) >= rule["min_gain"],
              "no_contextual_gain:" + tr["id"])
        for name, q in p["quality"].items():
            direction = 1 if q["direction"] == "higher" else -1
            check(direction * (tr["after"][name] - tr["before"][name]) >= -q["max_regression"],
                  "transform_quality_regression:" + tr["id"] + ":" + name)
    return {"passed": not failures, "failures": failures, "edit_p95_ms": latency,
            "total_usd": cost, "frontier_usd": base_cost,
            "frame_p95_ms": f95, "frame_p99_ms": f99, "cold_bytes": cold,
            "warm_delta_bytes": size["warm_delta_bytes"],
            "timing": {k: t[k] for k in TIME_FIELDS}, "model": r["model"],
            "cost": c, "size": size, "interaction": r["interaction"],
            "artifact_sha256": r["artifact_sha256"], "quality": r["quality"]}


def evaluate(policy, record, policy_sha256):
    validate_policy(policy)
    fields(record, ("protocol", "policy_sha256", "suite", "input_sha256", "profile_sha256",
                    "profile_kind", "execution_mode", "collector_revision", "frontier", "candidates", "selected"))
    if record["protocol"] != "forge.benchmark-law-record/1":
        raise Invalid("unsupported evidence protocol")
    digest(policy_sha256)
    for k in ("policy_sha256", "input_sha256", "profile_sha256"):
        digest(record[k])
    string(record["collector_revision"]); string(record["suite"])
    if (record["policy_sha256"] != policy_sha256 or record["suite"] != policy["suite"]
            or any(record[k] != policy[k] for k in ("input_sha256", "profile_sha256", "profile_kind", "execution_mode"))):
        raise Invalid("record does not match pinned policy, input or profile")
    validate_run(record["frontier"], policy)
    if record["frontier"]["size"]["source_bytes"] <= 0:
        raise Invalid("frontier source size is required")
    if key(record["frontier"]["model"]) != key(policy["frontier"]):
        raise Invalid("frontier comparator mismatch")
    if not isinstance(record["candidates"], list) or len(record["candidates"]) > 32:
        raise Invalid("invalid candidate runs")
    runs = {}
    run_ids = {record["frontier"]["run_id"]}
    for r in record["candidates"]:
        validate_run(r, policy)
        k = key(r["model"])
        if k in runs or r["run_id"] in run_ids:
            raise Invalid("duplicate model or run ID")
        runs[k] = r
        run_ids.add(r["run_id"])
    expected = [key(m) for m in policy["models"]]
    if set(runs) - set(expected):
        raise Invalid("unregistered model run")
    string(record["selected"])
    results = {k: _run_gates(runs[k], record["frontier"], policy) for k in expected if k in runs}
    missing = [k[0] for k in expected if k not in runs]
    passing = [k for k in expected if k in results and results[k]["passed"]]
    selected = [k for k in expected if k[0] == record["selected"]]
    if len(selected) != 1:
        raise Invalid("selected model must identify exactly one registered tier")
    chosen = selected[0]
    reasons = []
    if missing:
        reasons.append("missing_model_runs")
    if policy["profile_kind"] != "physical":
        reasons.append("physical_profile_required_for_release")
    if not passing or chosen != passing[0]:
        reasons.append("selected_not_lowest_passing_tier")
    if chosen in results and not results[chosen]["passed"]:
        reasons.append("selected_failed_gates")
    return {"protocol": "forge.benchmark-law-verdict/1", "passed": not reasons,
            "reasons": reasons, "missing_models": missing,
            "scope": policy["suite"], "profile_kind": policy["profile_kind"],
            "frontier": policy["frontier"], "selected": record["selected"],
            "policy_sha256": policy_sha256, "input_sha256": policy["input_sha256"],
            "profile_sha256": policy["profile_sha256"], "execution_mode": policy["execution_mode"],
            "collector_revision": record["collector_revision"],
            "frontier_measurements": {
                "run_id": record["frontier"]["run_id"],
                "artifact_sha256": record["frontier"]["artifact_sha256"],
                "timing": {k: record["frontier"]["timing"][k] for k in TIME_FIELDS},
                "cost": record["frontier"]["cost"], "size": record["frontier"]["size"],
                "quality": record["frontier"]["quality"]},
            "runs": {k[0] + "@" + k[1]: v for k, v in results.items()},
            "trust": "requires independently pinned policy and collector evidence"}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--policy", required=True); ap.add_argument("--policy-sha256", required=True)
    ap.add_argument("--record", required=True); ap.add_argument("--record-sha256", required=True)
    a = ap.parse_args(argv)
    try:
        p = load(a.policy, a.policy_sha256)
        r = load(a.record, a.record_sha256)
        result = evaluate(p, r, a.policy_sha256)
        # This unsigned evaluator is diagnostic only. Release requires the
        # trusted signature and fresh challenge enforced by forge.release_gate.
        result["release_authorized"] = False
        result["next"] = "use forge.release_gate with a trusted collector attestation"
        print(json.dumps(result, indent=2, allow_nan=False))
        return 1
    except (Invalid, OSError) as exc:
        print(json.dumps({"passed": False, "error": str(exc)}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
