"""Pool compatible Cycles-data studies while retaining each individual run."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import statistics

from .scenegraph import digest


def summarize(paths):
    if len(paths)<2:raise ValueError("at least two reports required")
    reports=[];inputs=[];seen=set()
    for path in map(Path,paths):
        raw=path.read_bytes();r=json.loads(raw);h=r.pop("evidence_hash")
        if h in seen:raise ValueError("duplicate study report")
        seen.add(h)
        if (r.get("protocol")!="forge.cycles-persistent-data-study/1" or digest(r)!=h or
            len(r["rows"])!=r["runs_per_cohort"] or not r["pixel_exact"] or
            any(not x["plan_equal"] or not x["source_equal"] or x["changed_pixels"] or
                x["plain_mode"] is not False or x["persistent_mode"] is not True for x in r["rows"])):
            raise ValueError("invalid study evidence")
        reports.append(r);inputs.append({"file":path.name,"sha256":hashlib.sha256(raw).hexdigest(),"evidence_hash":h})
    keys=("source_commit","source_sha256","server_sha256","worker_sha256","resolution","samples","blender","host_profile")
    if any(any(r[k]!=reports[0][k] for k in keys) for r in reports[1:]):
        raise ValueError("study configurations differ")
    def stats(a):
        a=sorted(a);q=lambda p:a[math.ceil(p*len(a))-1]
        return {"min_ms":a[0],"median_ms":statistics.median(a),"p95_ms":q(.95),
                "p99_ms":q(.99),"max_ms":a[-1]}
    plain=stats([x["plain_ms"] for r in reports for x in r["rows"]])
    persistent=stats([x["persistent_ms"] for r in reports for x in r["rows"]])
    def peak(key):
        vals=[x[key] for r in reports for x in r["rows"] if x[key] is not None]
        return max(vals) if vals else None
    body={"protocol":"forge.cycles-data-repeat-summary/1","inputs":inputs,
          "runs_per_cohort":sum(len(r["rows"]) for r in reports),"plain":plain,
          "persistent_data":persistent,"median_speedup":plain["median_ms"]/persistent["median_ms"],
          "peak_process_rss_bytes":{"plain":peak("plain_peak_rss_bytes"),
                                     "persistent":peak("persistent_peak_rss_bytes")},
          "prepared_host_1s_gate":persistent["p95_ms"]<=1000 and persistent["p99_ms"]<=1000,
          "physical_timed_instant":"FAIL","realism":"FAIL",
          "scope":"Pooled descriptive host statistics. Individual study reports remain authoritative."}
    return dict(body,evidence_hash=digest(body))


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("reports",type=Path,nargs="+")
    p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    r=summarize(a.reports)
    with a.out.open("x") as f:json.dump(r,f,indent=2,sort_keys=True,allow_nan=False);f.write("\n")


if __name__=="__main__":main()
