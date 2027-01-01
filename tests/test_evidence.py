import copy
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from forge.evidence import adapt_reality_report, read_json, validate_envelope, verify
from forge.score import combine, score_image

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "examples/evidence-contract"


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write(path, obj):
    Path(path).write_text(json.dumps(obj, separators=(",", ":"), allow_nan=False))


@pytest.fixture
def sample(tmp_path):
    root = tmp_path / "fixture"
    shutil.copytree(FIX, root)
    return root


def invoke(root, manifest=None, **overrides):
    m = read_json(root / "manifest.json") if manifest is None else manifest
    args = dict(suite_path=root / "suite.json", profile_path=root / "profile.json",
                source_path=root / "source.txt", artifact_path=root / "artifact.txt",
                evidence_root=root, suite_sha256=sha(root / "suite.json"),
                profile_sha256=sha(root / "profile.json"), engine_revision="synthetic-example-only")
    args.update(overrides)
    return verify(m, **args)


def patch(doc, operations):
    doc = copy.deepcopy(doc)
    for op in operations:
        parts = op["path"].strip("/").split("/")
        target = doc
        for p in parts[:-1]:
            target = target[int(p)] if isinstance(target, list) else target[p]
        key = parts[-1]
        if isinstance(target, list):
            if key == "-":
                target.append(copy.deepcopy(op["value"]))
            else:
                target[int(key)] = copy.deepcopy(op["value"])
        else:
            target[key] = copy.deepcopy(op["value"])
    return doc


def test_all_published_contract_vectors(sample):
    m = read_json(sample / "manifest.json")
    cases = read_json(sample / "cases.json")
    for case in cases:
        result = invoke(sample, patch(m, case["patch"]))
        expected = case["expected"]
        verdict = ("pass" if expected == "fixture_rule_pass" else
                   "blocked" if expected.startswith("blocked_") else "rejected")
        assert result["verdict"] == verdict, (case["name"], result)
    assert len(cases) == 8


def test_pins_and_artifact_source_binding(sample):
    assert invoke(sample)["verdict"] == "pass"
    assert invoke(sample, suite_sha256="0" * 64)["verdict"] == "rejected"
    assert invoke(sample, profile_sha256="0" * 64)["verdict"] == "rejected"
    assert invoke(sample, engine_revision="different")["verdict"] == "rejected"
    (sample / "artifact.txt").write_bytes(b"changed")
    assert invoke(sample)["verdict"] == "rejected"
    (sample / "artifact.txt").write_bytes(b"abc")
    (sample / "source.txt").write_bytes(b"changed")
    assert invoke(sample)["verdict"] == "rejected"


def test_actual_gate_failure_is_not_a_pass(sample):
    suite = read_json(sample / "suite.json")
    suite["rule"]["threshold"] = 2
    write(sample / "suite.json", suite)
    m = read_json(sample / "manifest.json")
    m["suite"]["sha256"] = sha(sample / "suite.json")
    assert invoke(sample, m)["verdict"] == "rejected"  # false pass
    m["results"][0]["status"] = "fail"
    result = invoke(sample, m)
    assert result["verdict"] == "fail" and not result["certified"]


def test_evidence_paths_and_links(sample, tmp_path):
    m = read_json(sample / "manifest.json")
    m["results"][0]["evidence"][0]["path"] = "../outside"
    assert invoke(sample, m)["verdict"] == "rejected"
    outside = tmp_path / "outside"
    outside.write_bytes((sample / "evidence/size.json").read_bytes())
    link = sample / "evidence/link.json"
    try:
        link.symlink_to(outside)
    except OSError:
        pytest.skip("symlinks unavailable")
    m["results"][0]["evidence"][0]["path"] = "evidence/link.json"
    assert invoke(sample, m)["verdict"] == "rejected"


def test_untrusted_or_unsupported_metrics_block(sample):
    suite = read_json(sample / "suite.json")
    suite["evaluator_revision"] = "unknown-candidate-evaluator/1"
    write(sample / "suite.json", suite)
    m = read_json(sample / "manifest.json")
    m["suite"]["sha256"] = sha(sample / "suite.json")
    m["execution"]["evaluator_revision"] = suite["evaluator_revision"]
    result = invoke(sample, m)
    assert result["verdict"] == "blocked" and not result["certified"]


def test_synthetic_evaluator_cannot_certify_a_production_profile(sample):
    profile = read_json(sample / "profile.json")
    profile["id"] = "production"
    write(sample / "profile.json", profile)
    m = read_json(sample / "manifest.json")
    m["profile"] = {"id": "production", "descriptor_sha256": sha(sample / "profile.json")}
    assert invoke(sample, m)["verdict"] == "rejected"


def test_optional_waiver_never_waives_a_required_claim(sample):
    suite = read_json(sample / "suite.json")
    suite["evaluator_revision"] = "forge.artifact-metrics/1"
    rule = suite.pop("rule")
    suite["rules"] = {"size.total_delivery": rule, "size.optional": dict(rule, allow_na=True)}
    write(sample / "suite.json", suite)
    m = read_json(sample / "manifest.json")
    m["suite"]["sha256"] = sha(sample / "suite.json")
    m["execution"]["evaluator_revision"] = suite["evaluator_revision"]
    m["results"].append(dict(claim_id="size.optional", status="not_applicable",
                             measurements=[], evidence=[], reason="target has no optional output"))
    assert invoke(sample, m)["verdict"] == "pass"
    m["results"][0] = dict(claim_id="size.total_delivery", status="not_applicable",
                           measurements=[], evidence=[], reason="attempted waiver")
    assert invoke(sample, m)["verdict"] == "blocked"


def array_case(root, metric, unit, threshold, operator, candidate, reference):
    np.save(root / "artifact.npy", candidate, allow_pickle=False)
    np.save(root / "reference.npy", reference, allow_pickle=False)
    suite = {"id": "array-test", "required": ["quality.metric"],
             "evaluator_revision": "forge.array-metrics/1",
             "rule": {"metric": metric, "unit": unit, "operator": operator, "threshold": threshold,
                      "reference": {"path": "reference.npy", "sha256": sha(root / "reference.npy")}}}
    write(root / "suite.json", suite)
    return suite


def invoke_array(root, value):
    m = read_json(root / "manifest.json")
    suite = read_json(root / "suite.json")
    m["suite"] = {"id": suite["id"], "sha256": sha(root / "suite.json")}
    m["execution"]["evaluator_revision"] = suite["evaluator_revision"]
    m["candidate"].update(artifact_sha256=sha(root / "artifact.npy"),
                          artifact_bytes=(root / "artifact.npy").stat().st_size)
    m["results"][0]["claim_id"] = "quality.metric"
    m["results"][0]["measurements"] = [dict(metric=suite["rule"]["metric"], value=value,
                                               unit=suite["rule"]["unit"])]
    return invoke(root, m, artifact_path=root / "artifact.npy")


@pytest.mark.parametrize("metric,value", [("image.ssim", 1.), ("image.delta_e2000", 0.)])
def test_recomputes_image_metrics_from_pinned_reference(sample, metric, value):
    image = np.full((12, 16, 3), .3)
    array_case(sample, metric, "1" if metric.endswith("ssim") else "deltaE2000",
               value, "==", image, image)
    result = invoke_array(sample, value)
    assert result["verdict"] == "pass", result
    assert invoke_array(sample, .123)["verdict"] == "rejected"


def test_recomputes_trajectory_and_checks_reference_hash(sample):
    reference = np.array([[0, 0, 1, 0], [1, 0, 0, 0]], dtype=float)
    candidate = reference.copy()
    candidate[:, 1] += .01
    array_case(sample, "physics.trajectory_rmse_m", "m", .02, "<=", candidate, reference)
    assert invoke_array(sample, .01)["verdict"] == "pass"
    (sample / "reference.npy").write_bytes(b"tampered")
    assert invoke_array(sample, .01)["verdict"] == "rejected"


def test_npy_object_and_oversized_headers_rejected(sample):
    array_case(sample, "image.ssim", "1", 1., ">=", np.zeros((2, 2, 3)), np.zeros((2, 2, 3)))
    np.save(sample / "artifact.npy", np.array([{"evil": "not loaded"}], dtype=object))
    assert invoke_array(sample, 1.)["verdict"] == "rejected"
    with (sample / "artifact.npy").open("wb") as f:
        np.lib.format.write_array_header_1_0(f, {"descr": "<f8", "fortran_order": False,
                                                "shape": (10**12, 3)})
    assert invoke_array(sample, 1.)["verdict"] == "rejected"


def test_invalid_json_and_duplicate_keys(tmp_path):
    p = tmp_path / "bad.json"
    p.write_text('{"a":1,"a":2}')
    with pytest.raises(ValueError, match="duplicate"):
        read_json(p)
    p.write_text('{"a":NaN}')
    with pytest.raises(ValueError, match="non-finite"):
        read_json(p)


def test_legacy_score_adapter_is_observation_only():
    image = np.full((12, 12, 3), .25)
    report = combine("test", [score_image(image, image)])
    result = adapt_reality_report(report)
    assert result["certified"] is False
    assert any(x["metric"] == "image.ssim" for x in result["observations"])


def test_cli_verifies_fixture_and_returns_nonzero_on_bad_pin(sample):
    cmd = [sys.executable, "-m", "forge.evidence", "verify", str(sample / "manifest.json"),
           "--suite", str(sample / "suite.json"), "--profile", str(sample / "profile.json"),
           "--source", str(sample / "source.txt"), "--artifact", str(sample / "artifact.txt"),
           "--evidence-root", str(sample), "--suite-sha256", sha(sample / "suite.json"),
           "--profile-sha256", sha(sample / "profile.json"), "--engine-revision", "synthetic-example-only"]
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    assert p.returncode == 0 and json.loads(p.stdout)["verdict"] == "pass", p.stderr
    cmd[cmd.index("--suite-sha256") + 1] = "0" * 64
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    assert p.returncode == 2 and json.loads(p.stdout)["verdict"] == "rejected"


def test_large_integer_counts_are_exact_and_timing_cannot_self_certify(sample):
    from forge.evidence import _matches
    assert not _matches(10_000_000_000, 10_000_000_001)
    suite = read_json(sample / "suite.json")
    suite["evaluator_revision"] = "forge.artifact-metrics/1"
    suite["rule"] = dict(metric="cost.seconds", unit="s", operator="<=", threshold=1.)
    write(sample / "suite.json", suite)
    m = read_json(sample / "manifest.json")
    m["suite"]["sha256"] = sha(sample / "suite.json")
    m["execution"]["evaluator_revision"] = suite["evaluator_revision"]
    m["results"][0]["measurements"] = [dict(metric="cost.seconds", value=.1, unit="s")]
    assert invoke(sample, m)["verdict"] == "blocked"


def test_analytic_demonstration(tmp_path):
    out = tmp_path / "analytic"
    p = subprocess.run([sys.executable, "-m", "examples.verify_analytic", "--out", str(out)],
                       cwd=ROOT, capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    summary = json.loads(p.stdout)
    assert [c["verdict"] for c in summary["cases"]] == ["pass", "pass", "fail"]
