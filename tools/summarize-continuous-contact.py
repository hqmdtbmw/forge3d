#!/usr/bin/env python3
"""Compact a full native contact report without discarding interval counts."""
import argparse
import hashlib
import json
from pathlib import Path

PARTS=("jacket","trousers","shoes")


def summarize(raw,parity):
    if (raw.get("protocol")!="forge.linear-continuous-scan/1" or
        parity.get("protocol")!="forge.native-contact-parity/1" or
        raw["scene_sha256"]!=parity["scene_sha256"] or
        raw["native_library_sha256"]!=parity["library_sha256"] or
        len(raw["rows"])!=raw["intervals"]):
        raise ValueError("inconsistent contact reports")
    sums={p:{k:0 for k in ("candidates","contacts","uncertain")} for p in PARTS};rows=[]
    for row in raw["rows"]:
        compact={"start_frame":row["start_frame"],"end_frame":row["end_frame"],"parts":{}}
        for part in PARTS:
            q=row["parts"][part];counts={k:q[k] for k in sums[part]}
            if any(type(v) is not int or v<0 for v in counts.values()):raise ValueError("invalid count")
            for k,v in counts.items():sums[part][k]+=v
            compact["parts"][part]={**counts,"witnesses":q["events"][:2],
                                     "witness_list_truncated":counts["contacts"]+counts["uncertain"]>min(2,len(q["events"]))}
        rows.append(compact)
    if sums!=raw["totals"]:raise ValueError("totals do not match intervals")
    expected="PASS" if all(v["contacts"]==v["uncertain"]==0 for v in sums.values()) else "FAIL"
    if raw["linear_motion_gate"]!=expected or parity.get("static_parity") not in ("PASS","FAIL"):
        raise ValueError("inconsistent gate status")
    return {"protocol":"forge.continuous-contact-summary/1","scene_sha256":raw["scene_sha256"],
      "native_library_sha256":raw["native_library_sha256"],
      "implementation_sha256":raw["implementation_sha256"],"static_parity":parity,
      "sample_hz":raw["sample_hz"],"fps":raw["fps"],"epsilon_m":raw["epsilon_m"],
      "depth":raw["subdivision_depth"],"intervals":raw["intervals"],"totals":sums,"rows":rows,
      "wall_ms_host":raw["wall_ms"],"linear_motion_gate":raw["linear_motion_gate"],
      "combined_scoped_gate":"PASS" if expected=="PASS" and parity["static_parity"]=="PASS" else "FAIL",
      "physical":"FAIL_NOT_CAPTURED","nonlinear_motion":"UNVERIFIED","realism":"FAIL_UNVERIFIED",
      "scope":"Counts are triangle-pair × interval, not unique collisions; witnesses are truncated."}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("raw","parity","out"):p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args()
    if a.out.exists() or a.out.is_symlink():p.error("fresh output required")
    result=summarize(json.loads(a.raw.read_text()),json.loads(a.parity.read_text()))
    result["input_report_sha256"]={n:hashlib.sha256(getattr(a,n).read_bytes()).hexdigest()
                                    for n in ("raw","parity")}
    a.out.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")


if __name__=="__main__":main()
