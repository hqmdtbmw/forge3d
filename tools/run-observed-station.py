#!/usr/bin/env python3
"""Run a fresh shot and, for full output, separately denoise its linear passes."""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import time
from datetime import datetime,timezone
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


def sha(path):
    h=hashlib.sha256()
    with Path(path).open("rb") as f:
        for b in iter(lambda:f.read(1<<20),b""):h.update(b)
    return h.hexdigest()


def utc():return datetime.now(timezone.utc).isoformat()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("blender","assets","out"):p.add_argument("--"+n,type=Path,required=True)
    p.add_argument("--threads",type=int,default=8)
    p.add_argument("--preview",action="store_true",help="internal diagnostic only")
    p.add_argument("--resume-raw",action="store_true",
                   help="resume a verified full raw render after a failed finishing stage")
    a=p.parse_args()
    if (a.out.is_symlink() or not 1<=a.threads<=32 or (a.resume_raw and a.preview) or
        (a.out.exists() != a.resume_raw)):
        raise ValueError("fresh output or explicit raw-resume and valid thread count required")
    out=a.out.resolve();blender=a.blender.resolve(strict=True)
    base=[str(blender),"-b","-t",str(a.threads),"--disable-autoexec","--python-exit-code","1","--python"]
    commands=[base+[str(ROOT/"tools/render-observed-station.py"),"--","--assets",
                     str(a.assets.resolve(strict=True)),"--out",str(out)]+(["--preview"] if a.preview else [])]
    if not a.preview:commands.append(base+[str(ROOT/"tools/finish-observed-station.py"),"--","--dir",str(out)])
    started=utc();t0=time.perf_counter();rows=[];prior_failure=None
    load=list(os.getloadavg()) if hasattr(os,"getloadavg") else None
    indexed=list(enumerate(commands))
    if a.resume_raw:
        partial=json.loads((out/"receipt.json").read_text())
        failed=json.loads((out/"failure.json").read_text())
        if (partial.get("stage")!="RAW_FULL_REQUIRES_OFFLINE_DENOISE" or
            sha(out/"raw.exr")!=partial["raw_sha256"] or
            sha(out/"scene.blend")!=partial["scene_sha256"] or len(failed)!=2 or
            failed[0]["exit_code"]!=0 or failed[1]["exit_code"]==0 or
            sha(out/"stage-0.log")!=failed[0]["log_sha256"] or
            (out/"render.png").exists()):
            raise ValueError("not a verified failed-finish checkpoint")
        recovery=out/"recovery-before-resume";recovery.mkdir(exist_ok=False)
        for name in ("failure.json","stage-1.log","denoised.exr"):
            if (out/name).exists():shutil.move(str(out/name),str(recovery/name))
        rows=[failed[0]];prior_failure=failed[1];started=failed[0]["started_utc"]
        indexed=[(1,commands[1])]
    with tempfile.TemporaryDirectory() as tmp:
        for i,cmd in indexed:
            log=Path(tmp)/("stage-%d.log"%i);t=time.perf_counter();s=utc()
            with log.open("wb") as f:
                result=subprocess.run(cmd,stdout=f,stderr=subprocess.STDOUT,check=False)
            row={"stage":"render" if i==0 else "offline-denoise","started_utc":s,
                 "ended_utc":utc(),"host_ms":(time.perf_counter()-t)*1000,
                 "exit_code":result.returncode,"log_sha256":sha(log)}
            rows.append(row)
            if out.exists():shutil.copyfile(log,out/log.name)
            if result.returncode:
                if out.exists():(out/"failure.json").write_text(json.dumps(rows,indent=2)+"\n")
                raise RuntimeError(row["stage"]+" failed; inspect stage log")
    receipt=json.loads((out/"receipt.json").read_text())
    if a.preview:
        if not receipt["preview"] or sha(out/"render.png")!=receipt["render_sha256"]:
            raise ValueError("preview receipt mismatch")
    else:
        if (receipt["preview"] or receipt["stage"]!="RAW_FULL_REQUIRES_OFFLINE_DENOISE" or
            sha(out/"raw.exr")!=receipt["raw_sha256"] or not (out/"denoised.exr").is_file()):
            raise ValueError("raw receipt mismatch")
        receipt.update(stage="FULL_OFFLINE_DENOISE",render_sha256=sha(out/"render.png"),
                       denoised_sha256=sha(out/"denoised.exr"),denoised=True,
                       denoise_method="Blender Cycles OpenImageDenoise on linear beauty/albedo/normal passes")
    if sha(out/"scene.blend")!=receipt["scene_sha256"]:raise ValueError("scene hash mismatch")
    ended=utc()
    wall=(datetime.fromisoformat(ended)-datetime.fromisoformat(started)).total_seconds()*1000
    receipt.update(process_started_utc=started,process_ended_utc=ended,
      process_host_ms=wall,active_stage_ms=sum(r["host_ms"] for r in rows),
      process_stages=rows,resumed=bool(a.resume_raw),prior_failed_finish=prior_failure,
      thread_limit=a.threads,host_load_start=load,physical_visible_frame="FAIL_NOT_CAPTURED",
      runner_sha256=sha(Path(__file__)),finisher_sha256=sha(ROOT/"tools/finish-observed-station.py"))
    (out/"receipt.json").write_text(json.dumps(receipt,indent=2,allow_nan=False)+"\n")
    print(json.dumps({"stage":receipt["stage"],"render_sha256":receipt["render_sha256"],
                      "process_host_ms":receipt["process_host_ms"],"physical":"FAIL_NOT_CAPTURED"}))


if __name__=="__main__":main()
