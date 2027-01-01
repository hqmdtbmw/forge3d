"""Verify scoped FORGE claim envelopes against independently supplied inputs.

The caller must pin the suite/profile and run this in an evaluator environment
that the candidate cannot modify. Hashes bind bytes; they do not prove who
created them. This v0 recomputes supported metrics and never trusts a reported
score, timing, or evidence origin as proof.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import stat
from pathlib import Path

import numpy as np

from .score import delta_e2000, ssim, trajectory_rmse, rest_position_error

ID = re.compile(r"[a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*)+\Z")
SHA = re.compile(r"[a-f0-9]{64}\Z")
PATH = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_./-]*\Z")
JSON_LIMIT = 8 * 1024 * 1024
ARRAY_LIMIT = 256 * 1024 * 1024
UNITS = {"artifact.bytes": "B", "source.bytes": "B", "artifact.sha256": "sha256",
         "image.ssim": "1", "image.delta_e2000": "deltaE2000",
         "physics.trajectory_rmse_m": "m", "physics.rest_error_m": "m"}
BYTE_METRICS = {"artifact.bytes", "source.bytes", "artifact.sha256"}
ARRAY_METRICS = set(UNITS) - BYTE_METRICS


class Invalid(ValueError):
    """Invalid, inconsistent, or tampered input."""


class Unverifiable(ValueError):
    """The requested claim cannot be recomputed by this evaluator."""


def _pairs(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise Invalid("duplicate JSON field")
    return obj


def _bad_constant(value):
    raise Invalid(f"non-finite JSON value {value}")


def _read_json_stream(f):
    f.seek(0)
    data = f.read(JSON_LIMIT + 1)
    if len(data) > JSON_LIMIT:
        raise Invalid("JSON exceeds size limit")
    try:
        return json.loads(data, object_pairs_hook=_pairs, parse_constant=_bad_constant)
    except (UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise Invalid(f"invalid JSON: {exc}") from exc


def read_json(path):
    with Path(path).open("rb") as f:
        return _read_json_stream(f)


def _fields(obj, required, optional=()):
    if (not isinstance(obj, dict) or not set(required) <= set(obj)
            or not set(obj) <= set(required) | set(optional)):
        raise Invalid(f"expected fields {sorted(required)}; optional {sorted(optional)}")


def _string(s):
    return isinstance(s, str) and bool(s)


def _sha(s):
    return isinstance(s, str) and bool(SHA.fullmatch(s))


def _id(s):
    return isinstance(s, str) and bool(ID.fullmatch(s))


def _number(x):
    try:
        return type(x) in (int, float) and math.isfinite(x)
    except OverflowError:
        return False


def _rel(path):
    if (not isinstance(path, str) or not PATH.fullmatch(path)
            or any(p in ("", ".", "..") for p in path.split("/"))):
        raise Invalid("unsafe relative evidence path")
    return path.split("/")


def _open_under(root, path):
    """Open a regular file below a caller-selected root without following links.

    POSIX uses directory descriptors and O_NOFOLLOW. The portable fallback
    rejects links and checks the opened file against the resolved path; use a
    read-only, isolated evidence directory for hostile multi-user workloads.
    """
    parts = _rel(path)
    root = Path(root).resolve(strict=True)
    if os.name == "posix" and hasattr(os, "O_NOFOLLOW") and os.open in os.supports_dir_fd:
        flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
        fd = os.open(root, flags)
        try:
            for part in parts[:-1]:
                nxt = os.open(part, flags, dir_fd=fd)
                os.close(fd)
                fd = nxt
            leaf = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
        finally:
            os.close(fd)
        if not stat.S_ISREG(os.fstat(leaf).st_mode):
            os.close(leaf)
            raise Invalid("evidence is not a regular file")
        return os.fdopen(leaf, "rb")
    path = root
    for part in parts:
        path = path / part
        if path.is_symlink():
            raise Invalid("symlink in evidence path")
    resolved = path.resolve(strict=True)
    if not resolved.is_relative_to(root) or not resolved.is_file():
        raise Invalid("evidence escapes root or is not a file")
    f = resolved.open("rb")
    if not os.path.samestat(os.fstat(f.fileno()), resolved.stat()):
        f.close()
        raise Invalid("evidence changed while opening")
    return f


def fingerprint(stream):
    stream.seek(0)
    before = os.fstat(stream.fileno())
    if not stat.S_ISREG(before.st_mode):
        raise Invalid("input is not a regular file")
    h, count = hashlib.sha256(), 0
    for block in iter(lambda: stream.read(1024 * 1024), b""):
        h.update(block)
        count += len(block)
    after = os.fstat(stream.fileno())
    if (before.st_size, before.st_mtime_ns, before.st_ino) != (after.st_size, after.st_mtime_ns, after.st_ino):
        raise Invalid("input changed while hashing")
    stream.seek(0)
    return h.hexdigest(), count


def validate_envelope(m):
    """Strict v0 envelope validation, matching the published JSON Schema."""
    _fields(m, ("protocol", "run_id", "execution", "candidate", "profile", "suite", "results"))
    if m["protocol"] != "forge.claim-evidence/0" or not _string(m["run_id"]):
        raise Invalid("unsupported protocol or invalid run ID")
    ex, c, p, s = (m[k] for k in ("execution", "candidate", "profile", "suite"))
    _fields(ex, ("mode", "seed", "evaluator_revision"))
    if (ex["mode"] not in ("cold", "warm", "replay") or type(ex["seed"]) is not int
            or ex["seed"] < 0 or not _string(ex["evaluator_revision"])):
        raise Invalid("invalid execution descriptor")
    _fields(c, ("source_sha256", "engine_revision", "artifact_sha256", "artifact_bytes"))
    if (not _sha(c["source_sha256"]) or not _sha(c["artifact_sha256"]) or not _string(c["engine_revision"])
            or type(c["artifact_bytes"]) is not int or c["artifact_bytes"] < 0):
        raise Invalid("invalid candidate descriptor")
    _fields(p, ("id", "descriptor_sha256"))
    _fields(s, ("id", "sha256"))
    if not (_string(p["id"]) and _sha(p["descriptor_sha256"]) and _string(s["id"]) and _sha(s["sha256"])):
        raise Invalid("invalid profile or suite descriptor")
    if not isinstance(m["results"], list) or not m["results"]:
        raise Invalid("results must be nonempty")
    seen = set()
    for r in m["results"]:
        _fields(r, ("claim_id", "status", "measurements", "evidence"), ("reason",))
        key, status = r["claim_id"], r["status"]
        if not _id(key) or key in seen:
            raise Invalid("invalid or duplicate claim ID")
        seen.add(key)
        if status not in ("pass", "fail", "blocked", "not_applicable"):
            raise Invalid("unknown claim status")
        if "reason" in r and not _string(r["reason"]):
            raise Invalid("invalid reason")
        if status in ("blocked", "not_applicable") and not _string(r.get("reason")):
            raise Invalid("blocked/inapplicable claim requires reason")
        ms, ev = r["measurements"], r["evidence"]
        if not isinstance(ms, list) or not isinstance(ev, list):
            raise Invalid("measurements and evidence must be arrays")
        if status in ("pass", "fail") and (not ms or not ev):
            raise Invalid("evaluated claims require measurements and evidence")
        metric_ids = set()
        for x in ms:
            _fields(x, ("metric", "value", "unit"))
            v = x["value"]
            if (not _id(x["metric"]) or x["metric"] in metric_ids or not _string(x["unit"])
                    or not (isinstance(v, (str, bool)) or _number(v))):
                raise Invalid("invalid or duplicate measurement")
            metric_ids.add(x["metric"])
        for x in ev:
            _fields(x, ("path", "sha256", "kind", "origin"))
            _rel(x["path"])
            if (not _sha(x["sha256"]) or x["kind"] not in ("artifact", "telemetry", "comparison", "review")
                    or x["origin"] not in ("candidate", "evaluator", "independent")):
                raise Invalid("invalid evidence descriptor")
    return m


def _suite_rules(suite):
    _fields(suite, ("id", "required", "evaluator_revision"), ("rule", "rules"))
    if not _string(suite["id"]) or not _string(suite["evaluator_revision"]):
        raise Invalid("invalid suite identity")
    required = suite["required"]
    if (not isinstance(required, list) or not required or any(not _id(x) for x in required)
            or len(set(required)) != len(required)):
        raise Invalid("suite required claims must be distinct IDs")
    if ("rule" in suite) == ("rules" in suite):
        raise Invalid("suite must have exactly one of rule or rules")
    if "rule" in suite:
        if len(required) != 1:
            raise Invalid("single rule requires one required claim")
        rules = {required[0]: suite["rule"]}
    else:
        rules = suite["rules"]
    if not isinstance(rules, dict) or not set(required) <= set(rules):
        raise Invalid("suite is missing required rules")
    for key, rule in rules.items():
        if not _id(key):
            raise Invalid("invalid suite claim ID")
        _fields(rule, ("metric", "operator", "threshold", "unit"), ("reference", "allow_na"))
        if (not _id(rule["metric"]) or rule["operator"] not in ("<=", ">=", "==")
                or not _string(rule["unit"]) or not (_number(rule["threshold"]) or isinstance(rule["threshold"], str))
                or ("allow_na" in rule and type(rule["allow_na"]) is not bool)):
            raise Invalid("invalid suite rule")
        if "reference" in rule:
            _fields(rule["reference"], ("path", "sha256"))
            _rel(rule["reference"]["path"])
            if not _sha(rule["reference"]["sha256"]):
                raise Invalid("invalid reference hash")
    return set(required), rules


def _load_array(stream):
    file_size = os.fstat(stream.fileno()).st_size
    if file_size > ARRAY_LIMIT:
        raise Unverifiable("array exceeds evaluator size limit")
    stream.seek(0)
    # Inspect the header before allocating. Never enable pickle or accept NPZ.
    try:
        version = np.lib.format.read_magic(stream)
        if version == (1, 0):
            shape, _, dtype = np.lib.format.read_array_header_1_0(stream, max_header_size=10000)
        elif version == (2, 0):
            shape, _, dtype = np.lib.format.read_array_header_2_0(stream, max_header_size=10000)
        else:
            raise Invalid("only NPY v1/v2 is supported")
    except (ValueError, EOFError) as exc:
        raise Invalid(f"invalid NPY header: {exc}") from exc
    if (not 1 <= len(shape) <= 3 or any(type(n) is not int or n < 1 for n in shape)
            or math.prod(shape) > 16_000_000 or dtype.kind not in "fiu"
            or dtype.hasobject or stream.tell() + math.prod(shape) * dtype.itemsize != file_size):
        raise Invalid("expected bounded numeric NPY data with exact payload length")
    stream.seek(0)
    arr = np.load(stream, allow_pickle=False, max_header_size=10000)
    if not np.isfinite(arr).all():
        raise Invalid("array contains non-finite values")
    return arr


def _metric(rule, revision, source_info, artifact_info, artifact, suite_root):
    metric = rule["metric"]
    if metric not in UNITS:
        raise Unverifiable(f"unsupported metric {metric}")
    if rule["unit"] != UNITS[metric]:
        raise Invalid(f"wrong unit for {metric}")
    if revision in ("forge.artifact-metrics/1", "synthetic-byte-counter/1"):
        if metric not in BYTE_METRICS:
            raise Unverifiable(f"{revision} cannot evaluate {metric}")
        return {"artifact.bytes": artifact_info[1], "source.bytes": source_info[1],
                "artifact.sha256": artifact_info[0]}[metric]
    if revision != "forge.array-metrics/1" or metric not in ARRAY_METRICS:
        raise Unverifiable(f"{revision} cannot evaluate {metric}")
    if "reference" not in rule:
        raise Unverifiable("array metric needs a pinned reference")
    ref = rule["reference"]
    with _open_under(suite_root, ref["path"]) as f:
        if fingerprint(f)[0] != ref["sha256"]:
            raise Invalid("reference digest mismatch")
        reference = _load_array(f)
    candidate = _load_array(artifact)
    functions = {"image.ssim": ssim, "image.delta_e2000": delta_e2000,
                 "physics.trajectory_rmse_m": trajectory_rmse,
                 "physics.rest_error_m": rest_position_error}
    if metric.startswith("physics."):
        # Validate body counts and timeline coverage even for the final-position metric.
        try:
            trajectory_rmse(candidate, reference)
            if metric == "physics.rest_error_m" and abs(candidate[-1, 0] - reference[-1, 0]) > 1e-9:
                raise ValueError("final timestamps differ")
        except (ValueError, IndexError) as exc:
            raise Invalid(f"invalid trajectory: {exc}") from exc
    try:
        value = float(functions[metric](candidate, reference))
    except (ValueError, IndexError, FloatingPointError) as exc:
        raise Invalid(f"invalid arrays for {metric}: {exc}") from exc
    if not math.isfinite(value):
        raise Invalid("non-finite recomputed metric")
    return value


def _matches(a, b):
    if _number(a) and _number(b):
        # Integer counts (especially multi-GB byte sizes) must match exactly.
        if type(a) is int or type(b) is int:
            return a == b
        return math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-12)
    return type(a) is type(b) and a == b


def _passes(value, op, threshold):
    if op == "==":
        return _matches(value, threshold)
    if not (_number(value) and _number(threshold)):
        raise Invalid("ordered rule requires finite numbers")
    return value <= threshold if op == "<=" else value >= threshold


def verify(manifest, *, suite_path, profile_path, source_path, artifact_path, evidence_root,
           suite_sha256, profile_sha256, engine_revision):
    """Return a scoped verdict. Caller-supplied pins must come from a trusted runner."""
    try:
        return _verify(manifest, suite_path=Path(suite_path), profile_path=Path(profile_path),
                       source_path=Path(source_path), artifact_path=Path(artifact_path),
                       evidence_root=Path(evidence_root), suite_sha256=suite_sha256,
                       profile_sha256=profile_sha256, engine_revision=engine_revision)
    except (Invalid, OSError, ValueError, TypeError, OverflowError, EOFError) as exc:
        return {"protocol": "forge.verified-claims/0", "verdict": "rejected", "reason": str(exc),
                "certified": False}


def _verify(m, *, suite_path, profile_path, source_path, artifact_path, evidence_root,
            suite_sha256, profile_sha256, engine_revision):
    validate_envelope(m)
    if not _sha(suite_sha256) or not _sha(profile_sha256) or not _string(engine_revision):
        raise Invalid("trusted suite/profile pins and engine revision are required")
    with suite_path.open("rb") as f:
        suite_hash = fingerprint(f)[0]
        suite = _read_json_stream(f)
        if fingerprint(f)[0] != suite_hash:
            raise Invalid("suite changed during evaluation")
    with profile_path.open("rb") as f:
        profile_hash = fingerprint(f)[0]
        profile = _read_json_stream(f)
        if fingerprint(f)[0] != profile_hash:
            raise Invalid("profile changed during evaluation")
    if suite_hash != suite_sha256 or profile_hash != profile_sha256:
        raise Invalid("trusted suite/profile pin mismatch")
    required, rules = _suite_rules(suite)
    if not isinstance(profile, dict) or not _string(profile.get("id")):
        raise Invalid("profile needs an ID")
    if (m["suite"] != {"id": suite["id"], "sha256": suite_hash}
            or m["profile"] != {"id": profile["id"], "descriptor_sha256": profile_hash}
            or m["execution"]["evaluator_revision"] != suite["evaluator_revision"]
            or m["candidate"]["engine_revision"] != engine_revision):
        raise Invalid("manifest identity differs from trusted invocation")
    revision = suite["evaluator_revision"]
    if revision == "synthetic-byte-counter/1" and not (suite["id"].startswith("fixture-")
                                                        and profile["id"].startswith("fixture-")):
        raise Invalid("synthetic evaluator is restricted to fixture profiles")
    with source_path.open("rb") as source, artifact_path.open("rb") as artifact:
        source_info, artifact_info = fingerprint(source), fingerprint(artifact)
        if (m["candidate"]["source_sha256"] != source_info[0]
                or m["candidate"]["artifact_sha256"] != artifact_info[0]
                or m["candidate"]["artifact_bytes"] != artifact_info[1]):
            raise Invalid("source/artifact identity or byte count mismatch")
        observed, blocked, failed = {}, [], []
        for result in m["results"]:
            key = result["claim_id"]
            for evidence in result["evidence"]:
                with _open_under(evidence_root, evidence["path"]) as f:
                    if fingerprint(f)[0] != evidence["sha256"]:
                        raise Invalid(f"{key}: evidence digest mismatch")
            if key not in rules:
                continue  # Unknown extra claims cannot satisfy a required gate.
            rule = rules[key]
            if result["status"] == "not_applicable":
                if key in required or not rule.get("allow_na", False):
                    blocked.append(key)
                observed[key] = {"status": "not_applicable", "reason": result["reason"]}
                continue
            if result["status"] == "blocked":
                blocked.append(key)
                observed[key] = {"status": "blocked", "reason": result["reason"]}
                continue
            try:
                actual = _metric(rule, revision, source_info, artifact_info, artifact, suite_path.parent)
            except Unverifiable as exc:
                blocked.append(key)
                observed[key] = {"status": "blocked", "reason": str(exc)}
                continue
            expected_measurement = result["measurements"]
            if (len(expected_measurement) != 1 or expected_measurement[0]["metric"] != rule["metric"]
                    or expected_measurement[0]["unit"] != rule["unit"]
                    or not _matches(expected_measurement[0]["value"], actual)):
                raise Invalid(f"{key}: claimed measurement differs from recomputation")
            passed = _passes(actual, rule["operator"], rule["threshold"])
            if result["status"] != ("pass" if passed else "fail"):
                raise Invalid(f"{key}: claimed status differs from recomputation")
            observed[key] = {"status": "pass" if passed else "fail", "metric": rule["metric"],
                             "value": actual, "unit": rule["unit"]}
            if not passed:
                failed.append(key)
        for key in sorted(required - set(observed)):
            blocked.append(key)
            observed[key] = {"status": "blocked", "reason": "required claim missing"}
        # Detect modification during evaluation. Isolation is still required
        # against a hostile writer able to race reads or alter the runner.
        if fingerprint(source) != source_info or fingerprint(artifact) != artifact_info:
            raise Invalid("source or artifact changed during evaluation")
    hard_fail = bool(required.intersection(failed))
    hard_block = bool(required.intersection(blocked))
    return {"protocol": "forge.verified-claims/0",
            "verdict": "fail" if hard_fail else "blocked" if hard_block else "pass",
            "certified": not hard_fail and not hard_block,
            "scope": {"suite": suite["id"], "suite_sha256": suite_hash,
                      "profile": profile["id"], "profile_sha256": profile_hash,
                      "source_sha256": source_info[0], "artifact_sha256": artifact_info[0],
                      "engine_revision": engine_revision, "evaluator_revision": revision},
            "required": sorted(required), "blocked": sorted(set(blocked)),
            "failed": sorted(set(failed)), "claims": observed}


def adapt_reality_report(report):
    """Expose legacy metrics for inspection, never convert a report into proof."""
    data = report.to_dict() if hasattr(report, "to_dict") else report
    observations, omitted = [], []
    for axis in data.get("axes", []):
        for name, value in axis.get("metrics", {}).items():
            metric = f"{axis.get('axis')}.{name}"
            if metric == "physics.rmse_m":
                metric = "physics.trajectory_rmse_m"
            if isinstance(value, np.generic):
                value = value.item()
            if _number(value) or isinstance(value, (str, bool)):
                observations.append({"metric": metric, "value": value})
            else:
                omitted.append({"metric": metric, "reason": "non-finite or unsupported value"})
    return {"protocol": "forge.legacy-score-observations/0", "scene": data.get("scene"),
            "observations": observations, "omitted": omitted, "certified": False,
            "reason": "legacy report is not independently recomputed evidence"}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    v = sub.add_parser("verify")
    v.add_argument("manifest", type=Path)
    for name in ("suite", "profile", "source", "artifact", "evidence-root"):
        v.add_argument("--" + name, type=Path, required=True)
    for name in ("suite-sha256", "profile-sha256", "engine-revision"):
        v.add_argument("--" + name, required=True)
    v.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    try:
        report = verify(read_json(args.manifest), suite_path=args.suite, profile_path=args.profile,
                        source_path=args.source, artifact_path=args.artifact, evidence_root=args.evidence_root,
                        suite_sha256=args.suite_sha256, profile_sha256=args.profile_sha256,
                        engine_revision=args.engine_revision)
    except (ValueError, OSError) as exc:
        report = {"protocol": "forge.verified-claims/0", "verdict": "rejected",
                  "certified": False, "reason": str(exc)}
    text = json.dumps(report, indent=2, allow_nan=False)
    if args.out:
        args.out.write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0 if report["verdict"] == "pass" else 1 if report["verdict"] in ("fail", "blocked") else 2


if __name__ == "__main__":
    raise SystemExit(main())
