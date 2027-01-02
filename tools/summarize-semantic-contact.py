#!/usr/bin/env python3
"""Validate and compact the semantic contact report, retaining interval counts."""
import argparse
import hashlib
import json
from pathlib import Path

PARTS=("jacket","trousers","shoes")
SURFACES=("owned_inferred","observed_scan_skin")
METRICS=("candidates","contacts","uncertain")


def summarize(raw):
    if raw.get("protocol")!="forge.semantic-contact/1" or len(raw["rows"])!=raw["intervals"]:
        raise ValueError("invalid semantic report")
    totals={p:{s:{k:0 for k in METRICS} for s in SURFACES} for p in PARTS}
    rows=[]
    for row in raw["rows"]:
        out={"start_frame":row["start_frame"],"end_frame":row["end_frame"],"parts":{}}
        if out["end_frame"]<=out["start_frame"]:raise ValueError("invalid interval")
        for p in PARTS:
            out["parts"][p]={}
            for s in SURFACES:
                q=row["parts"][p][s]
                if any(type(q[k]) is not int or q[k]<0 for k in METRICS):
                    raise ValueError("invalid count")
                out["parts"][p][s]={k:q[k] for k in METRICS}
                for k in METRICS:totals[p][s][k]+=q[k]
        rows.append(out)
    if totals!=raw["totals"]:raise ValueError("interval totals do not match")
    expected="PASS" if all(q["contacts"]==q["uncertain"]==0
        for p in totals.values() for q in p.values()) else "FAIL"
    if raw["semantic_linear_gate"]!=expected:raise ValueError("inconsistent gate")
    return {**{k:v for k,v in raw.items() if k!="rows"},"rows":rows,
            "protocol":"forge.semantic-contact-summary/1",
            "scope":"All interval counts retained; individual witnesses omitted. Ownership remains unverified."}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--raw",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    if a.out.exists() or a.out.is_symlink():p.error("fresh output required")
    result=summarize(json.loads(a.raw.read_text()))
    result["raw_report_sha256"]=hashlib.sha256(a.raw.read_bytes()).hexdigest()
    a.out.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")


if __name__=="__main__":main()
