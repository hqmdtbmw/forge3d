"""Fail-closed world proof envelope verifier.

Release authorization additionally requires the independently pinned #21
collector signature. This module never signs its own evidence.
"""
from __future__ import annotations
import argparse
import json
import math
from pathlib import Path, PurePosixPath
from PIL import Image
from .world_assets import file_hash
from .world_bench import stats

GATES=("source_correctness","realism_materials","realism_lighting","realism_atmosphere",
       "realism_density","realism_scale","realism_composition","no_toy_read",
       "full_resolution","part_separability","roundtrip","no_quality_regression",
       "contextual_enhancement","smallest_model_cost","paired_frontier",
       "physical_fps","export_quality_time","visible_clock_log","no_replay_or_hidden_cache")
COHORTS=("cold_build","warm_build","cold_edit","warm_edit")

def safe_file(root,name):
    p=PurePosixPath(name)
    if p.is_absolute() or ".." in p.parts or "\\" in name:raise ValueError("unsafe evidence path")
    full=(root/str(p)).resolve(strict=True)
    if not full.is_relative_to(root.resolve()) or not full.is_file():
        raise ValueError("evidence outside bundle")
    return full

def check_bundle(bundle,root,policy):
    root=Path(root)
    if bundle.get("protocol")!="forge.world-proof/1":raise ValueError("unknown proof")
    if (policy.get("profile_kind")!="physical" or bundle.get("device_kind")!="physical"
            or bundle.get("backend_kind")!="native_forge"):
        raise ValueError("physical collector profile required")
    if (bundle.get("input_sha256")!=policy.get("input_sha256")
            or bundle.get("profile_sha256")!=policy.get("profile_sha256")):
        raise ValueError("input/profile not pinned by policy")
    size=bundle["resolution"]
    if len(size)!=2 or any(type(n) is not int for n in size) or size[0]<1920 or size[1]<1080:
        raise ValueError("full-resolution proof required")
    files=bundle["files"]
    if not isinstance(files,dict) or not files:raise ValueError("evidence files required")
    for name,spec in files.items():
        if file_hash(safe_file(root,name))!=(spec["sha256"],spec["bytes"]):
            raise ValueError("evidence integrity: "+name)
    runtime=bundle.get("runtime_files")
    if (not isinstance(runtime,list) or not runtime or len(set(runtime))!=len(runtime)
            or any(n not in files for n in runtime)):
        raise ValueError("complete cold runtime closure required")
    if set(bundle["gates"])!=set(GATES):raise ValueError("incomplete gate inventory")
    for k,g in bundle["gates"].items():
        if g.get("passed") is not True or not g.get("evidence") or any(n not in files for n in g["evidence"]):
            raise ValueError("gate failed or evidence missing: "+k)
    if set(bundle["cohorts"])!=set(COHORTS):raise ValueError("incomplete timing cohorts")
    seen=set();evidence_paths=set();capture_hashes=set();summary={}
    for cohort in COHORTS:
        runs=bundle["cohorts"][cohort]
        if len(runs)<20:raise ValueError("at least 20 runs required: "+cohort)
        first=[];settled=[]
        for r in runs:
            if r["run_id"] in seen:raise ValueError("duplicate run")
            seen.add(r["run_id"])
            if r["input_sha256"]!=bundle["input_sha256"] or r["profile_sha256"]!=bundle["profile_sha256"]:
                raise ValueError("run input/profile mismatch")
            for k in ("output","capture","log"):
                if r[k] not in files:raise ValueError("missing run evidence: "+k)
                if r[k] in evidence_paths:raise ValueError("reused run evidence: "+r[k])
                evidence_paths.add(r[k])
            capture_hash=files[r["capture"]]["sha256"]
            if capture_hash in capture_hashes:raise ValueError("replayed capture bytes")
            capture_hashes.add(capture_hash)
            with Image.open(safe_file(root,r["output"])) as im:
                if list(im.size)!=size:raise ValueError("output resolution mismatch")
                im.verify()
            with Image.open(safe_file(root,r["capture"])) as im:
                if im.width<size[0] or im.height<size[1]:raise ValueError("cropped capture")
                im.verify()
            t0,t1,t2=(r[k] for k in ("trigger_ns","first_ns","settled_ns"))
            if any(type(t) is not int for t in (t0,t1,t2)) or not 0<t0<=t1<=t2:
                raise ValueError("invalid monotonic timestamps")
            log=json.loads(safe_file(root,r["log"]).read_text())
            if (any(log.get(k)!=r[k] for k in ("run_id","trigger_ns","first_ns","settled_ns","input_sha256"))
                    or log.get("output_sha256")!=files[r["output"]]["sha256"]
                    or log.get("cache_mode")!=cohort.split("_")[0]):
                raise ValueError("run log does not bind the output and timings")
            first.append((t1-t0)/1e6);settled.append((t2-t0)/1e6)
        summary[cohort]={"first":stats(first),"settled":stats(settled)}
        for v in summary[cohort].values():
            if v["p95_ms"]>1000 or v["p99_ms"]>1000:
                raise ValueError("timing gate failed: "+cohort)
    trace_name=bundle["frame_trace"]
    if trace_name not in files:raise ValueError("frame trace missing")
    trace=json.loads(safe_file(root,trace_name).read_text())
    ts=trace["monotonic_ns"]
    if trace.get("profile_sha256")!=bundle["profile_sha256"] or len(ts)<121:
        raise ValueError("physical frame trace missing")
    if any(type(t) is not int for t in ts) or any(b<=a for a,b in zip(ts,ts[1:])):
        raise ValueError("invalid frame timestamps")
    intervals=[(b-a)/1e6 for a,b in zip(ts,ts[1:])]
    frame_stats=stats(intervals)
    if (frame_stats["p95_ms"]>policy["limits"]["frame_p95_ms"]
            or frame_stats["p99_ms"]>policy["limits"]["frame_p99_ms"]
            or sum(intervals)/1000<policy["limits"]["frame_window_s"]):
        raise ValueError("sustained physical frame pacing gate failed")
    summary["frame_intervals"]=frame_stats
    return summary

def verify_signed(bundle_path,policy_path,record_path,attestation_path,public_key_path,
                  captures_dir,policy_pin,key_pin,challenge):
    # #21 is an explicit dependency; missing verification code is a hard failure.
    from .release_gate import verify, parse
    bp=Path(bundle_path).resolve()
    pb=Path(policy_path).read_bytes();rb=Path(record_path).read_bytes()
    result=verify(pb,rb,parse(Path(attestation_path).read_bytes()),Path(public_key_path).read_bytes(),
                  captures_dir,bp,policy_pin=policy_pin,key_pin=key_pin,challenge=challenge)
    if not result.get("attested_gate_pass") or not result.get("artifact_verified"):
        raise ValueError("signed benchmark policy failed")
    bundle=parse(bp.read_bytes())
    summary=check_bundle(bundle,bp.parent,parse(pb))
    record=parse(rb)
    selected=[r for r in record["candidates"] if r["model"]["id"]==record["selected"]]
    if len(selected)!=1 or selected[0]["size"]["dependency_bytes"]!=sum(
            bundle["files"][n]["bytes"] for n in bundle["runtime_files"]):
        raise ValueError("signed cold dependency size does not match runtime closure")
    return {"passed":True,"timing":summary,"attestation":result["attestation"]}

def main():
    p=argparse.ArgumentParser()
    for k in ("bundle","policy","record","attestation","public-key","captures-dir",
              "policy-pin","key-pin","challenge"):
        p.add_argument("--"+k,required=True)
    a=p.parse_args()
    try:
        r=verify_signed(a.bundle,a.policy,a.record,a.attestation,a.public_key,a.captures_dir,
                        a.policy_pin,a.key_pin,a.challenge)
        print(json.dumps(r,indent=2));return 0
    except (ValueError,OSError,KeyError,ImportError) as e:
        print(json.dumps({"passed":False,"error":str(e)}));return 1
if __name__=="__main__":raise SystemExit(main())
