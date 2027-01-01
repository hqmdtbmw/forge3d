import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import pytest

from examples.benchmark_law_demo import fixture
from forge.benchmark_law import Invalid, evaluate, load
from forge.benchmark_proposal import parse_body, validate

ROOT = Path(__file__).resolve().parents[1]
PIN = "a" * 64


def case():
    p, r = fixture()
    r["policy_sha256"] = PIN
    # Unit-test a mocked physical attestation, never a real device measurement.
    p["profile_kind"] = r["profile_kind"] = "physical"
    return p, r


def test_synthetic_never_certifies_and_mocked_physical_passes():
    p, r = fixture()
    r["policy_sha256"] = PIN
    verdict = evaluate(p, r, PIN)
    assert not verdict["passed"]
    assert "physical_profile_required_for_release" in verdict["reasons"]
    p, r = case()
    verdict = evaluate(p, r, PIN)
    assert verdict["passed"]
    assert verdict["runs"]["fixture-small@synthetic"]["cold_bytes"] == 3000000


@pytest.mark.parametrize("mutation,reason", [
    (lambda r: r["candidates"][0]["quality"].update(identity=.94), "quality_vs_frontier:identity"),
    (lambda r: r["candidates"][0]["parts"]["garment"].update(object_id=r["candidates"][0]["parts"]["body"]["object_id"]), "parts_baked_together"),
    (lambda r: r["candidates"][0]["parts"]["rig"].update(replacement_verified=False), "separability:rig"),
    (lambda r: r["candidates"][0]["timing"].update(build_ms=6000, verified_ms=6500), "build_ms"),
    (lambda r: r["candidates"][0]["timing"].update(video_seconds=30), "export_duration_coverage"),
    (lambda r: r["candidates"][0]["timing"].update(edit_samples_ms=[80]*40), "edit_p95_ms"),
    (lambda r: r["candidates"][0]["cost"].update(api_usd=.1), "cost_fraction"),
    (lambda r: r["candidates"][0]["interaction"].update(user_attempts=2), "user_attempts"),
    (lambda r: r["candidates"][0]["interaction"].update(human_interventions=1), "human_interventions"),
    (lambda r: r["candidates"][0]["size"].update(dependency_bytes=9000000), "cold_bytes"),
    (lambda r: r["candidates"][0].update(transform_inventory_complete=False), "transform_inventory"),
    (lambda r: r["candidates"][0]["transforms"].append({"id": "unknown", "context": "x",
        "before": {"identity": .95, "motion_defects": 0, "geometry": .99},
        "after": {"identity": .95, "motion_defects": 0, "geometry": .99}}), "unapproved_transform:unknown"),
])
def test_no_trade_of_quality_or_hidden_cost(mutation, reason):
    p, r = case()
    mutation(r)
    verdict = evaluate(p, r, PIN)
    assert not verdict["passed"]
    assert reason in verdict["runs"]["fixture-small@synthetic"]["failures"]


def test_reselect_only_when_lower_tier_really_fails():
    p, r = case()
    r["selected"] = "fixture-medium"
    assert "selected_not_lowest_passing_tier" in evaluate(p, r, PIN)["reasons"]
    r["candidates"][0]["quality"]["identity"] = .8
    assert evaluate(p, r, PIN)["passed"]
    r["candidates"].pop(0)
    assert "missing_model_runs" in evaluate(p, r, PIN)["reasons"]


def test_contextual_enhancement_must_preserve_other_metrics():
    p, r = case()
    tr = {"id": "tile", "context": "repeated surface",
          "before": {"identity": .95, "motion_defects": 0, "geometry": .99, "render_ms": 12},
          "after": {"identity": .95, "motion_defects": 0, "geometry": .99, "render_ms": 10}}
    r["candidates"][0]["transforms"] = [tr]
    assert evaluate(p, r, PIN)["passed"]
    tr["after"]["identity"] = .94
    assert "transform_quality_regression:tile:identity" in evaluate(p, r, PIN)["runs"]["fixture-small@synthetic"]["failures"]
    tr["after"]["identity"] = .95
    tr["after"]["render_ms"] = 12
    assert "no_contextual_gain:tile" in evaluate(p, r, PIN)["runs"]["fixture-small@synthetic"]["failures"]


def test_pins_and_trace_validation(tmp_path):
    p, r = case()
    for change in (lambda x: x.update(input_sha256="0"*64),
                   lambda x: x["frontier"]["model"].update(id="human"),
                   lambda x: x["candidates"][0]["timing"].update(frame_window_s=500),
                   lambda x: x["candidates"][0]["cost"].update(cached_tokens=999),
                   lambda x: x["candidates"][0]["quality"].update(identity=float("nan"))):
        bad = copy.deepcopy(r)
        change(bad)
        with pytest.raises(Invalid):
            evaluate(p, bad, PIN)
    path = tmp_path / "x.json"
    path.write_text('{"x":1,"x":2}')
    with pytest.raises(Invalid):
        load(path, hashlib.sha256(path.read_bytes()).hexdigest())
    with pytest.raises(Invalid):
        load(path, "0"*64)


def test_frame_spikes_and_dependencies():
    p, r = case()
    t = r["candidates"][0]["timing"]
    t["frame_samples_ms"] = [10]*3500 + [250]*100
    t["frame_window_s"] = 60
    v = evaluate(p, r, PIN)
    assert "frame_p99_ms" in v["runs"]["fixture-small@synthetic"]["failures"]
    assert not v["passed"]


def test_proposal_and_pr_block(tmp_path):
    body = (ROOT / ".github/pull_request_template.md").read_text()
    d = parse_body(body)
    assert d["status"] == "planned"
    for mutate in (lambda x: x["comparator"].update(kind="human"),
                   lambda x: x.pop("parts"),
                   lambda x: x["model"].update(selected="missing"),
                   lambda x: x.update(status="measured")):
        bad = copy.deepcopy(d); mutate(bad)
        with pytest.raises(Invalid):
            validate(bad)
    with pytest.raises(Invalid):
        parse_body(body + body)
    event = tmp_path / "event.json"
    event.write_text(json.dumps({"pull_request": {"body": body}}))
    cmd = [sys.executable, "-m", "forge.benchmark_proposal", "--event", str(event)]
    assert subprocess.run(cmd, cwd=ROOT, capture_output=True).returncode == 2
    body = (body.replace("replace.this", "compiler.test")
            .replace("Replace with exact task and reference", "Scoped compiler test")
            .replace("replace-with-task-specific-parts", "body")
            .replace("replace-with-protected-metrics", "identity"))
    event.write_text(json.dumps({"pull_request": {"body": body}}))
    run = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    assert run.returncode == 0 and not json.loads(run.stdout)["release_verified"]
    event.write_text(json.dumps({"pull_request": {"body": "missing"}}))
    assert subprocess.run([sys.executable, "-m", "forge.benchmark_proposal", "--event", str(event)],
                          cwd=ROOT, capture_output=True).returncode == 2


def test_repository_law_plans_are_valid():
    paths = list((ROOT / "benchmarks/law").glob("*.json"))
    assert paths
    for p in paths:
        validate(json.loads(p.read_text()))
