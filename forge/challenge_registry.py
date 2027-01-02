"""Validate the FORGE compiler challenge registry, not the challenges' results."""
from __future__ import annotations

import argparse
from collections import Counter
import json
import math
from pathlib import Path
import re
import sys
import unicodedata

DEFAULT = Path(__file__).resolve().parents[1] / "registries/compiler-kernel-challenges.json"
REQUIRED_DOMAINS = frozenset("IDN DEP GEO REC COD LOD MAT RIG TIM XPT RUN EVD".split())
ID = re.compile(r"CMP-([A-Z]{3})-([0-9]{3,})\Z")
METRIC = re.compile(r"[a-z][a-z0-9_]*\Z")
FIELDS = {"id", "domain", "challenge", "why_hard", "proposed_solution", "gate",
          "evidence_required", "status", "status_note", "implementation_refs"}
GATE_FIELDS = {"metric", "operator", "threshold", "unit", "scope"}


def _pairs(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate JSON object key")
    return obj


def _reject_constant(value):
    raise ValueError("non-finite JSON number: " + value)


def load_registry(path=DEFAULT):
    path = Path(path)
    if path.stat().st_size > 8 * 1024 * 1024:
        raise ValueError("registry exceeds 8 MiB")
    with path.open(encoding="utf-8") as f:
        return json.load(f, object_pairs_hook=_pairs, parse_constant=_reject_constant)


def normalized(text):
    return " ".join(re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", text).casefold()))


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _finite_number(value):
    try:
        return type(value) in (int, float) and math.isfinite(value)
    except OverflowError:
        return False


def validate_registry(registry):
    """Return structural errors. This does not evaluate or certify any gate."""
    errors = []
    top = {"schema", "project", "attribution", "owner_lane", "gate_policy", "proof_state",
           "domains", "challenges"}
    if not isinstance(registry, dict) or set(registry) != top:
        return ["invalid registry fields"]
    if registry["schema"] != "forge.compiler-challenges/1":
        errors.append("unsupported registry schema")
    for name in ("project", "attribution", "owner_lane", "gate_policy"):
        if not _text(registry[name]):
            errors.append("missing " + name)
    # This planning registry cannot certify a physical pass. A future schema
    # must consume independently verified physical evidence, not flip a flag.
    if registry["proof_state"] != {"physical_timed_instant": "FAIL", "realism": "FAIL"}:
        errors.append("v1 physical timed-instant and realism proof state must remain FAIL")
    domains = registry["domains"]
    if (not isinstance(domains, dict) or not REQUIRED_DOMAINS <= set(domains)
            or any(not isinstance(k, str) or not re.fullmatch(r"[A-Z]{3}", k) or not _text(v)
                   for k, v in domains.items())):
        errors.append("invalid or missing domain definitions")
        domains = {}
    rows = registry["challenges"]
    if not isinstance(rows, list):
        return errors + ["challenges must be a list"]
    if len(rows) <= 100:
        errors.append(f"more than 100 challenges required; got {len(rows)}")
    seen_ids, seen_titles, seen_hard, seen_solutions, seen_metrics = {}, {}, {}, {}, {}
    coverage = Counter()
    for i, row in enumerate(rows):
        label = f"challenges[{i}]"
        if not isinstance(row, dict) or set(row) != FIELDS:
            errors.append(label + ": invalid fields")
            continue
        ident = row["id"]
        match = ID.fullmatch(ident) if isinstance(ident, str) else None
        if not match:
            errors.append(label + ": invalid CMP id")
        else:
            label = ident
            if ident in seen_ids:
                errors.append("duplicate id: " + ident)
            seen_ids[ident] = i
        domain = row["domain"]
        if not isinstance(domain, str) or domain not in domains or not match or match[1] != domain:
            errors.append(label + ": invalid or mismatched domain")
        else:
            coverage[domain] += 1
        for field in ("challenge", "why_hard", "proposed_solution", "status_note"):
            if not _text(row[field]):
                errors.append(label + ": missing " + field)
        for field, seen in (("challenge", seen_titles), ("why_hard", seen_hard),
                            ("proposed_solution", seen_solutions)):
            if _text(row[field]):
                key = normalized(row[field])
                if key in seen:
                    errors.append(f"duplicate {field}: {label} and {seen[key]}")
                seen[key] = label
        gate = row["gate"]
        if not isinstance(gate, dict) or set(gate) != GATE_FIELDS:
            errors.append(label + ": invalid gate fields")
        else:
            if not isinstance(gate["metric"], str) or not METRIC.fullmatch(gate["metric"]):
                errors.append(label + ": invalid gate metric")
            elif gate["metric"] in seen_metrics:
                errors.append(f"duplicate gate metric: {label} and {seen_metrics[gate['metric']]}")
            else:
                seen_metrics[gate["metric"]] = label
            if gate["operator"] not in ("eq", "le", "ge"):
                errors.append(label + ": invalid gate operator")
            if not _finite_number(gate["threshold"]) or gate["threshold"] < 0:
                errors.append(label + ": invalid gate threshold")
            if not _text(gate["unit"]) or not _text(gate["scope"]):
                errors.append(label + ": gate needs unit and scope")
        ev = row["evidence_required"]
        if (not isinstance(ev, list) or len(ev) < 2 or any(not _text(x) for x in ev)
                or len({normalized(x) for x in ev if _text(x)}) != len(ev)):
            errors.append(label + ": at least two distinct evidence artifacts required")
        if row["status"] not in ("planned", "partial", "blocked"):
            errors.append(label + ": unsupported status; this registry does not certify passes")
        refs = row["implementation_refs"]
        if (not isinstance(refs, list) or any(not _text(x) for x in refs)
                or (row["status"] == "partial" and not refs)):
            errors.append(label + ": invalid implementation references")
    for domain in sorted(REQUIRED_DOMAINS - set(coverage)):
        errors.append("uncovered domain: " + domain)
    return errors


def similar_titles(rows, minimum=0.65):
    """Review aid only: lexical similarity cannot establish semantic equivalence."""
    stop = {"a", "an", "the", "of", "and", "to", "for", "under", "across"}
    tokens = [set(normalized(r["challenge"]).split()) - stop for r in rows]
    pairs = []
    for i, a in enumerate(tokens):
        for j in range(i):
            b = tokens[j]
            score = len(a & b) / len(a | b) if a | b else 0
            if score >= minimum:
                pairs.append((rows[j]["id"], rows[i]["id"], round(score, 3)))
    return sorted(pairs, key=lambda x: (-x[2], x[0], x[1]))


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("path", nargs="?", type=Path, default=DEFAULT)
    p.add_argument("--review-similarity", action="store_true",
                   help="list lexically similar titles for human review")
    args = p.parse_args(argv)
    try:
        registry = load_registry(args.path)
        errors = validate_registry(registry)
    except (ValueError, OSError, TypeError) as exc:
        errors = [str(exc)]
    if errors:
        print(json.dumps({"valid": False, "errors": errors}, indent=2), file=sys.stderr)
        return 1
    rows = registry["challenges"]
    report = {"valid": True, "count": len(rows),
              "domains": dict(sorted(Counter(r["domain"] for r in rows).items())),
              "statuses": dict(sorted(Counter(r["status"] for r in rows).items())),
              "proof_state": registry["proof_state"],
              "note": "Schema validation only; no challenge gate was executed."}
    if args.review_similarity:
        report["similar_title_candidates"] = similar_titles(rows)
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
