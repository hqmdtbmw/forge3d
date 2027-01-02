#!/usr/bin/env python3
"""Sequential host-only 20-run studies on one captured scan/walk scene.

Warm edits/camera cuts render fresh full-quality frames in one process.
Cold runs start the entire scan-to-walk pipeline in a new process. OS caches
are uncontrolled; neither cohort measures physical presentation.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import shutil
import subprocess
import tempfile
import time

ROOT=Path(__file__).resolve().parents[1]

def sha(p):
    h=hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda:f.read(1<<20),b""):h.update(b)
    return h.hexdigest()

def now():return datetime.now(timezone.utc)
def load():
    return {"utc":now().isoformat(),"loadavg":list(os.getloadavg()) if hasattr(os,"getloadavg") else None}
def stats(values):
    if not values:return None
    s=sorted(values);n=len(s)
    return {"min":s[0],"median":s[n//2] if n%2 else (s[n//2-1]+s[n//2])/2,
            "p95":s[math.ceil(.95*n)-1],"p99":s[math.ceil(.99*n)-1],"max":s[-1]}
def write(p,x):
    tmp=p.with_suffix(".partial");tmp.write_text(json.dumps(x,indent=2)+"\n");tmp.replace(p)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("capture","assets","motion","blender","out"):p.add_argument("--"+n,type=Path,required=True)
    p.add_argument("--deadline-utc",required=True);p.add_argument("--runs",type=int,default=20)
    p.add_argument("--threads",type=int,default=8);a=p.parse_args()
    deadline=datetime.fromisoformat(a.deadline_utc)
    if deadline.tzinfo is None or not 2<=a.runs<=100 or not 1<=a.threads<=32 or a.out.exists():p.error("invalid deadline/runs/output")
    capture=a.capture.resolve(strict=True);scene=capture/"scene.blend"
    manifest=json.loads((capture/"capture.json").read_text())
    if sha(scene)!=manifest["files"]["scene.blend"]:raise ValueError("scene digest mismatch")
    frozen=capture/"_work/source"
    processes=json.loads((capture/"processes.json").read_text())
    for name,h in processes["source_files"].items():
        if sha(frozen/name)!=h:raise ValueError("frozen source mismatch: "+name)
    out=a.out.resolve();out.mkdir(parents=True);tools=out/"tools";tools.mkdir()
    for n in ("blender-beauty-session.py","measure-human-session.py"):
        shutil.copyfile(ROOT/"tools"/n,tools/n)
    # The frozen session runner imports its admission lock from the snapshot.
    runtime=out/"forge";runtime.mkdir()
    for n in ("__init__.py","render_admission.py"):
        shutil.copyfile(ROOT/"forge"/n,runtime/n)
    report={"protocol":"forge.scan-host-benchmarks/1","started":now().isoformat(),
       "platform":platform.platform(),"cpu_count":os.cpu_count(),"blender_threads":a.threads,
       "scene_sha256":sha(scene),"capture_sha256":sha(capture/"capture.json"),
       "scripts":{n:sha(tools/n) for n in ("blender-beauty-session.py","measure-human-session.py")},
       "runtime_files":{n:sha(runtime/n) for n in ("__init__.py","render_admission.py")},
       "requested_runs_per_cohort":a.runs,"deadline_utc":deadline.isoformat(),
       "cache":"fresh output; OS and host cache uncontrolled","physical_timing":"FAIL_NOT_CAPTURED",
       "cold":[],"warm":{},"load_start":load()}
    def save():
        report["cold_host_first_full_ms"]=stats([r["first_full_host_ms"] for r in report["cold"] if r["exit_code"]==0])
        report["cold_failures"]=sum(r["exit_code"]!=0 for r in report["cold"])
        report["updated"]=now().isoformat();write(out/"benchmark.json",report)
    save()
    env=dict(os.environ,OPENBLAS_NUM_THREADS="1",OMP_NUM_THREADS=str(a.threads))
    env["FORGE_BENCH_DEADLINE_UTC"]=deadline.isoformat()
    def warm_run(cohort):
        if now()>=deadline:return
        cmd=["python",str(tools/"measure-human-session.py"),"--blender",str(a.blender.resolve()),
             "--scene",str(scene),"--out",str(out/cohort),"--cohort",cohort,
             "--runs",str(a.runs),"--threads",str(a.threads)]
        before=load()
        with (out/(cohort+".log")).open("w") as log:
            try:
                run=subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,env=env,
                                   timeout=max(1,(deadline-now()).total_seconds()+120))
                code=run.returncode
            except subprocess.TimeoutExpired:code=124
        warm=out/cohort/"session.json"
        report["warm"][cohort]={"exit_code":code,"before":before,"after":load(),
           "session_sha256":sha(warm) if warm.exists() else None,
           "stats":json.loads(warm.read_text()).get("host_complete_ms") if warm.exists() else None,
           "complete":json.loads(warm.read_text()).get("complete",False) if warm.exists() else False}
        save()
    warm_run("warm_edit")
    for i in range(a.runs):
        if now()>=deadline:break
        before=load()
        with tempfile.TemporaryDirectory(prefix="forge-scan-cold-") as td:
            trial=Path(td)/"capture"
            cmd=["python",str(frozen/"tools/scan-walk-capture.py"),"--assets",str(a.assets.resolve()),
                 "--motion",str(a.motion.resolve()),"--blender",str(a.blender.resolve()),
                 "--out",str(trial),"--frames","1","--threads",str(a.threads)]
            logfile=out/f"cold-{i+1:03d}.log"
            with logfile.open("w") as log:
                try:
                    r=subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,env=env,
                        timeout=max(1,min(600,(deadline-now()).total_seconds())))
                    code=r.returncode
                except subprocess.TimeoutExpired:code=124
            events=[]
            for line in logfile.read_text(errors="replace").splitlines():
                try:events.append(json.loads(line))
                except json.JSONDecodeError:pass
            first=next((x for x in events if x.get("event")=="first_full_render_host"),{})
            outer_ms=(datetime.fromisoformat(first["utc"])-datetime.fromisoformat(before["utc"])).total_seconds()*1000 if first else None
            row={"run":i+1,"exit_code":code,"first_full_host_ms":outer_ms,
                 "inner_trigger_to_full_ms":first.get("elapsed_ms"),
                 "timing_boundary":"parent pre-launch UTC to child full-frame event UTC; same host clock, not optical",
                 "before":before,"after":load(),"log_sha256":sha(logfile),"scene_retained":False}
            if code==0 and first and (trial/"capture.json").exists():
                row["capture_sha256"]=sha(trial/"capture.json")
                row["render_sha256"]=sha(trial/"render.png")
                shutil.copyfile(trial/"render.png",out/f"cold-{i+1:03d}.png")
                shutil.copyfile(trial/"capture.json",out/f"cold-{i+1:03d}.json")
                row["scene_sha256"]=sha(trial/"scene.blend")
            else:
                row["exit_code"]=code or 2;row["first_full_host_ms"]=None
            report["cold"].append(row);save()
            print("COLD",json.dumps(row),flush=True)
    warm_run("warm_camera")
    report["finished"]=now().isoformat();report["load_end"]=load()
    report["complete"]=(len(report["cold"])==a.runs and report["cold_failures"]==0 and
       all(report["warm"].get(c,{}).get("exit_code")==0 and report["warm"][c]["complete"]
           for c in ("warm_edit","warm_camera")));save()

if __name__=="__main__":main()
