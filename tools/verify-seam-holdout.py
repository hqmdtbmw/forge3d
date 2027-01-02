#!/usr/bin/env python3
"""Cross-check seam partition counts against separately extracted shared edges."""
import argparse
import hashlib
import json
from pathlib import Path


def verify(scan,holdout):
    if (scan.get("protocol") not in ("forge.seam-partition-scan/1","forge.seam-partition-summary/1") or
        holdout.get("protocol")!="forge.shared-seam-certificate-audit/1" or
        scan["input_sha256"]["scene"]!=holdout["scene_sha256"] or
        scan["epsilon_m"]!=holdout["epsilon_m"] or
        scan["maximum_seam_width_m"]!=holdout["maximum_seam_width_m"] or
        scan["suppressed_contacts"]!=0 or holdout["suppressed_contacts"]!=0):
        raise ValueError("incompatible evidence")
    if not scan["rows"] or not holdout["rows"]:
        raise ValueError("empty evidence cannot establish a match")
    by_frame={round(r["start_frame"],8):r for r in scan["rows"]};rows=[]
    if len(by_frame)!=len(scan["rows"]):raise ValueError("duplicate scan intervals")
    seen=set()
    for h in holdout["rows"]:
        key=(round(h["start_frame"],8),h["part"])
        if key in seen:raise ValueError("duplicate holdout row")
        seen.add(key)
        r=by_frame.get(key[0])
        if r is None or abs(r["end_frame"]-h["end_frame"])>1e-8:
            raise ValueError("holdout is not on the scan grid")
        observed=r["parts"][h["part"]]["observed"]["counts"]
        expected=h["reasons"].get("shared_edge_non_coplanar_interval",0)
        actual=sum(v["localized"] for v in observed.values())
        rows.append({"start_frame":h["start_frame"],"part":h["part"],
                     "independent_extraction":expected,"partition":actual,
                     "match":expected==actual})
    return {"rows":rows,"matched":all(r["match"] for r in rows),
            "scope":"Independent extraction/count check, not independent proof of the certificate mathematics."}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("scan","holdout","out"):p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args()
    if a.out.exists() or a.out.is_symlink():p.error("fresh output required")
    result=verify(json.loads(a.scan.read_text()),json.loads(a.holdout.read_text()))
    result["input_sha256"]={n:hashlib.sha256(getattr(a,n).read_bytes()).hexdigest()
                             for n in ("scan","holdout")}
    a.out.write_text(json.dumps(result,indent=2)+"\n")
    return 0 if result["matched"] else 2


if __name__=="__main__":raise SystemExit(main())
