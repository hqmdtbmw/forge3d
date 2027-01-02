"""Validate the FORGE challenge registry.

    python -m forge.challenges [--dir challenges] [--min-eng 101]

Every file challenges/<PREFIX>.json holds one lane's challenges (ENG for the
engineering lane; other lanes add their own prefix, such as CMP). The validator
fails when:
- the ENG lane has 100 or fewer challenges (--min-eng sets the floor),
- any id repeats, across all files,
- an id doesn't match its file's prefix or the form PREFIX-NNN,
- two challenges in a file say the same thing (same text after normalising),
- a field is missing or empty, or a status isn't one the file defines,
- a challenge claims PROVEN: nothing counts as proven until it is scored
  against real captured evidence, and that needs an evidence_ref to a file
  in the repo that holds the scored report.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

FIELDS = ("id", "area", "challenge", "why_hard", "solution", "gate", "evidence", "status")
ROOT = Path(__file__).resolve().parent.parent


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def validate(directory: Path, min_eng: int = 101) -> tuple[list[str], dict]:
    errors: list[str] = []
    counts: dict[str, int] = {}
    seen_ids: dict[str, str] = {}
    files = sorted(directory.glob("*.json"))
    if not files:
        return [f"no registry files in {directory}"], counts
    for f in files:
        try:
            data = json.loads(f.read_text())
        except json.JSONDecodeError as e:
            errors.append(f"{f.name}: not valid JSON ({e})")
            continue
        prefix = data.get("prefix")
        if prefix != f.stem:
            errors.append(f"{f.name}: prefix {prefix!r} must match the file name {f.stem!r}")
        statuses = data.get("statuses") or {}
        if not statuses:
            errors.append(f"{f.name}: defines no statuses")
        items = data.get("challenges") or []
        counts[f.stem] = len(items)
        texts: dict[str, str] = {}
        for k, c in enumerate(items):
            where = f"{f.name}[{k}]"
            for field in FIELDS:
                v = c.get(field)
                if not isinstance(v, str) or not v.strip():
                    errors.append(f"{where}: field {field!r} is missing or empty")
            cid = c.get("id", "")
            where = f"{f.name} {cid or k}"
            if not re.fullmatch(rf"{re.escape(f.stem)}-\d{{3}}", str(cid)):
                errors.append(f"{where}: id must be {f.stem}-NNN")
            if cid in seen_ids:
                errors.append(f"{where}: duplicate id (also in {seen_ids[cid]})")
            seen_ids[cid] = f.name
            t = _norm(str(c.get("challenge", "")))
            if t and t in texts:
                errors.append(f"{where}: same challenge as {texts[t]}")
            texts[t] = cid
            st = c.get("status")
            if st == "PROVEN":
                ref = c.get("evidence_ref")
                if not ref or not (ROOT / ref).is_file():
                    errors.append(f"{where}: PROVEN needs evidence_ref to a scored capture report in the repo")
            elif st not in statuses:
                errors.append(f"{where}: status {st!r} is not one of {sorted(statuses)}")
    if counts.get("ENG", 0) < min_eng:
        errors.append(f"ENG has {counts.get('ENG', 0)} challenges; it needs at least {min_eng} (more than 100)")
    return errors, counts


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="forge.challenges", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dir", type=Path, default=ROOT / "challenges")
    ap.add_argument("--min-eng", type=int, default=101)
    a = ap.parse_args(argv)
    errors, counts = validate(a.dir, a.min_eng)
    for e in errors:
        print("FAIL", e)
    by_status: dict[str, int] = {}
    for f in sorted(a.dir.glob("*.json")):
        try:
            for c in json.loads(f.read_text()).get("challenges", []):
                by_status[c.get("status")] = by_status.get(c.get("status"), 0) + 1
        except json.JSONDecodeError:
            pass
    print(f"{sum(counts.values())} challenges: " + ", ".join(f"{k} {v}" for k, v in counts.items())
          + " | " + ", ".join(f"{k} {v}" for k, v in sorted(by_status.items(), key=lambda x: str(x[0]))))
    print("registry OK" if not errors else f"registry FAILED ({len(errors)} problems)")
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())
