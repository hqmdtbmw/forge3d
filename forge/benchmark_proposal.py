"""Validate a benchmark-law declaration in a plan or pull request.

Completeness only. A measured declaration is NOT a release certificate; use
forge.benchmark_law with independently pinned policy and collector evidence.
"""
import argparse
import json
from pathlib import Path
import re

from .benchmark_law import Invalid, fields, string, digest, number, names, _pairs, _bad

START = "<!-- forge-benchmark-law:start -->"
END = "<!-- forge-benchmark-law:end -->"
TIMES = ("build_ms", "first_preview_ms", "verified_ms", "edit_p95_ms",
         "export_ms", "video_seconds")
COST = ("input_tokens", "output_tokens", "cached_tokens", "api_usd", "local_usd",
        "energy_joules")
SIZE = ("source_bytes", "artifact_bytes", "dependency_bytes", "warm_delta_bytes")


def validate(d):
    fields(d, ("protocol", "claim_id", "scope", "status", "comparator", "profile",
               "targets", "measurements", "model", "cost", "size", "parts",
               "quality_metrics", "enhancements", "record_sha256"))
    if d["protocol"] != "forge.benchmark-proposal/1" or d["status"] not in ("planned", "measured"):
        raise Invalid("unsupported proposal protocol or status")
    string(d["claim_id"]); string(d["scope"])
    c = d["comparator"]
    fields(c, ("kind", "model_id", "version", "selection_record_sha256"))
    if c["kind"] != "frontier_ai":
        raise Invalid("the comparator must be a preregistered frontier AI, not a human")
    string(c["model_id"])
    if c["version"] is not None:
        string(c["version"])
    if c["selection_record_sha256"] is not None:
        digest(c["selection_record_sha256"])
    fields(d["profile"], ("id", "kind"))
    string(d["profile"]["id"])
    if d["profile"]["kind"] not in ("physical", "simulated", "pending"):
        raise Invalid("invalid device profile kind")
    fields(d["targets"], TIMES)
    for v in d["targets"].values():
        number(v)
    if d["targets"]["video_seconds"] <= 0:
        raise Invalid("target video duration must be positive")
    for field, keys in (("measurements", TIMES), ("cost", COST), ("size", SIZE)):
        fields(d[field], keys)
        for v in d[field].values():
            if v is not None:
                number(v)
            elif d["status"] == "measured":
                raise Invalid("measured proposal has missing " + field)
    fields(d["model"], ("target_tier", "lowest_tested", "selected", "tiers_tested"))
    m = d["model"]
    string(m["target_tier"])
    if not isinstance(m["tiers_tested"], list):
        raise Invalid("tested tiers must be an array")
    if m["tiers_tested"]:
        names(m["tiers_tested"])
    for k in ("lowest_tested", "selected"):
        if m[k] is not None:
            string(m[k])
            if m[k] not in m["tiers_tested"]:
                raise Invalid("tested/selected model must be in the tested tier list")
        elif d["status"] == "measured":
            raise Invalid("measured proposal requires tested and selected models")
    names(d["parts"]); names(d["quality_metrics"])
    if not isinstance(d["enhancements"], list):
        raise Invalid("enhancements must be an array, empty only if no transforms are claimed")
    seen = set()
    for e in d["enhancements"]:
        fields(e, ("id", "context", "metric", "direction", "before", "after"))
        for k in ("id", "context", "metric"):
            string(e[k])
        if e["id"] in seen or e["metric"] not in d["quality_metrics"] or e["direction"] not in ("higher", "lower"):
            raise Invalid("invalid enhancement descriptor")
        seen.add(e["id"])
        for k in ("before", "after"):
            if e[k] is not None:
                number(e[k], minimum=-1e300)
            elif d["status"] == "measured":
                raise Invalid("measured enhancement missing evidence")
        if d["status"] == "measured":
            sign = 1 if e["direction"] == "higher" else -1
            if sign * (e["after"] - e["before"]) <= 0:
                raise Invalid("measured apparent downgrade has no contextual gain")
    if d["record_sha256"] is not None:
        digest(d["record_sha256"])
    if d["status"] == "measured" and (not c["version"] or not c["selection_record_sha256"] or not d["record_sha256"]
                                      or d["profile"]["kind"] == "pending"):
        raise Invalid("measured declaration requires comparator and record pins and profile")
    return d


def parse_body(body):
    if not isinstance(body, str) or body.count(START) != 1 or body.count(END) != 1:
        raise Invalid("PR body needs exactly one benchmark-law block")
    a, b = body.index(START) + len(START), body.index(END)
    if b < a:
        raise Invalid("invalid block order")
    m = re.fullmatch(r"\s*```json\s*(.*?)\s*```\s*", body[a:b], re.S)
    if not m:
        raise Invalid("benchmark-law block must contain fenced JSON")
    try:
        return validate(json.loads(m.group(1), object_pairs_hook=_pairs, parse_constant=_bad))
    except (ValueError, RecursionError) as exc:
        raise Invalid(f"invalid benchmark-law block: {exc}") from exc


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--proposal"); g.add_argument("--event")
    a = p.parse_args(argv)
    try:
        if a.event:
            event = json.loads(Path(a.event).read_text(encoding="utf-8"))
            result = parse_body(event["pull_request"]["body"])
            serialized = json.dumps(result).lower()
            if any(marker in serialized for marker in ("replace.this", "replace with", "replace-with-")):
                raise Invalid("replace template placeholders with the actual task")
        else:
            result = validate(json.loads(Path(a.proposal).read_text(encoding="utf-8"),
                                         object_pairs_hook=_pairs, parse_constant=_bad))
        print(json.dumps({"declaration_valid": True, "status": result["status"],
                          "release_verified": False}, indent=2))
        return 0
    except (Invalid, OSError, KeyError, TypeError, ValueError) as exc:
        print(json.dumps({"declaration_valid": False, "error": str(exc)}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
