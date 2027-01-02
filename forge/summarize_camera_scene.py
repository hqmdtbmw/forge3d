"""Combine compatible camera-scene study reports without hiding individual runs."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import statistics

from .scenegraph import digest


def summarize(paths):
    if len(paths)<2:raise ValueError("at least two independent reports required")
    reports=[];inputs=[];seen=set()
    for path in map(Path,paths):
        raw=path.read_bytes();r=json.loads(raw);h=r.pop("evidence_hash")
        if h in seen:raise ValueError("duplicate study report")
        seen.add(h)
        if r.get("protocol")!="forge.camera-scene-study/1" or digest(r)!=h:
            raise ValueError("invalid study evidence hash")
        if len(r["rows"])!=r["runs_per_cohort"] or not r["pixel_exact"] or any(
            not x["plan_equal"] or not x["source_equal"] or x["changed_pixels"] for x in r["rows"]):
            raise ValueError("study parity failure")
        reports.append(r);inputs.append({"file":path.name,"sha256":hashlib.sha256(raw).hexdigest(),"evidence_hash":h})
    keys=("source_commit","source_sha256","server_sha256","worker_sha256","resolution","samples","blender","host_profile")
    if any(any(r[k]!=reports[0][k] for k in keys) for r in reports[1:]):
        raise ValueError("study configurations differ")
    def stats(a):
        a=sorted(a);q=lambda p:a[math.ceil(p*len(a))-1]
        return {"min_ms":a[0],"median_ms":statistics.median(a),"p95_ms":q(.95),
                "p99_ms":q(.99),"max_ms":a[-1]}
    plain=stats([x["rebuild_ms"] for r in reports for x in r["rows"]])
    fast=stats([x["scene_ms"] for r in reports for x in r["rows"]])
    body={"protocol":"forge.camera-scene-repeat-summary/1","inputs":inputs,
          "runs_per_cohort":sum(len(r["rows"]) for r in reports),"rebuild":plain,
          "in_memory_scene":fast,"median_speedup":plain["median_ms"]/fast["median_ms"],
          "prepared_host_1s_gate":fast["p95_ms"]<=1000 and fast["p99_ms"]<=1000,
          "physical_timed_instant":"FAIL","realism":"FAIL",
          "scope":"Pooled descriptive statistics across separate runs; individual reports remain authoritative."}
    return dict(body,evidence_hash=digest(body))


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("reports",type=Path,nargs="+")
    p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=summarize(a.reports)
    with a.out.open("x") as f:json.dump(r,f,indent=2,sort_keys=True,allow_nan=False);f.write("\n")


if __name__=="__main__":main()
