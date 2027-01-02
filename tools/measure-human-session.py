#!/usr/bin/env python3
"""Run full-resolution fresh Blender renders in one warm scene process."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import time,sys

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from forge.render_admission import run_exclusive

def sha(p):
    h=hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda:f.read(1024*1024),b""):h.update(b)
    return h.hexdigest()

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--blender",type=Path,required=True);p.add_argument("--scene",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True);p.add_argument("--cohort",choices=("warm_edit","warm_camera","both"),required=True)
    p.add_argument("--runs",type=int,default=20);p.add_argument("--threads",type=int,default=8);a=p.parse_args()
    if not 2<=a.runs<=100 or not 1<=a.threads<=32 or a.out.exists():p.error("new output and 2–100 runs required")
    scene=a.scene.resolve(strict=True);out=a.out.resolve();out.mkdir(parents=True)
    script=Path(__file__).with_name("blender-beauty-session.py").resolve()
    cmd=[str(a.blender.resolve()),"-b",str(scene),"--disable-autoexec","-t",str(a.threads),"--python-exit-code","1",
         "--python",str(script),"--","--out",str(out),"--cohort",a.cohort,"--runs",str(a.runs)]
    t=time.perf_counter()
    with (out/"blender.log").open("wb") as log:
        result=subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,timeout=14400)
    receipt={"protocol":"forge.human-session-process/1","command":cmd,"exit_code":result.returncode,
             "wall_seconds":time.perf_counter()-t,"scene_sha256":sha(scene),"script_sha256":sha(script),
             "log_sha256":sha(out/"blender.log"),"physical_timed_instant":"FAIL"}
    if result.returncode==0 and (out/"session.json").is_file():receipt["session_sha256"]=sha(out/"session.json")
    (out/"process.json").write_text(json.dumps(receipt,indent=2)+"\n")
    print(json.dumps(receipt),flush=True)
    raise SystemExit(result.returncode)

if __name__=="__main__":run_exclusive("measure-human-session",main)
