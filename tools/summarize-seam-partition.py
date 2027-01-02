#!/usr/bin/env python3
"""Verify partition accounting and compact a full seam scan report."""
import argparse
import hashlib
import json
from pathlib import Path

PARTS=("jacket","trousers","shoes")
KINDS=("CONTACT_WITHIN_EPSILON","UNRESOLVED")


def summarize(raw):
    if raw.get("protocol")!="forge.seam-partition-scan/1" or len(raw["rows"])!=raw["intervals"]:
        raise ValueError("invalid scan")
    totals={p:{"raw_inferred":dict.fromkeys(("contacts","uncertain","candidates"),0),
               "owned_inferred":dict.fromkeys(("contacts","uncertain","candidates"),0),
               "observed":dict.fromkeys(("raw_contacts","raw_uncertain","candidates",
                  "localized_contacts","unclassified_contacts","localized_uncertain","unclassified_uncertain"),0)}
            for p in PARTS}
    rows=[]
    for row in raw["rows"]:
        out={"start_frame":row["start_frame"],"end_frame":row["end_frame"],"parts":{}}
        if out["end_frame"]<=out["start_frame"]:raise ValueError("invalid interval")
        for p in PARTS:
            out["parts"][p]={}
            for surf,fields in totals[p].items():
                q=row["parts"][p][surf]
                if surf=="observed":
                    c=q["counts"][KINDS[0]];u=q["counts"][KINDS[1]]
                    if (c["localized"]+c["unclassified"]!=q["raw_contacts"] or
                        u["localized"]+u["unclassified"]!=q["raw_uncertain"] or
                        q["suppressed_contacts"]!=0):raise ValueError("invalid partition")
                if surf=="observed":
                    counts={"raw_contacts":q["raw_contacts"],"raw_uncertain":q["raw_uncertain"],
                        "candidates":q["candidates"],"localized_contacts":c["localized"],
                        "unclassified_contacts":c["unclassified"],"localized_uncertain":u["localized"],
                        "unclassified_uncertain":u["unclassified"]}
                else:
                    counts={k:q[k] for k in fields}
                if any(type(v) is not int or v<0 for v in counts.values()):raise ValueError("invalid count")
                for k,v in counts.items():fields[k]+=v
                out["parts"][p][surf]=counts
                if surf=="observed":
                    out["parts"][p][surf]["counts"]=q["counts"]
                    out["parts"][p][surf]["max_localized_width_m"]=q["max_localized_width_m"]
                    out["parts"][p][surf]["witnesses"]={k:v[:1] for k,v in q["witnesses"].items()}
        rows.append(out)
    if totals!=raw["totals"] or raw["suppressed_contacts"]!=0:raise ValueError("totals mismatch")
    return {**{k:v for k,v in raw.items() if k!="rows"},"rows":rows,
            "protocol":"forge.seam-partition-summary/1",
            "scope":"All raw counts retained; localized contacts remain in raw counts. No physical pass."}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--raw",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    if a.out.exists() or a.out.is_symlink():p.error("fresh output required")
    out=summarize(json.loads(a.raw.read_text()))
    out["raw_report_sha256"]=hashlib.sha256(a.raw.read_bytes()).hexdigest()
    a.out.write_text(json.dumps(out,indent=2,allow_nan=False)+"\n")


if __name__=="__main__":main()
