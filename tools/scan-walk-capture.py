#!/usr/bin/env python3
"""Real scan -> editable rig -> retarget -> full frames -> lossless movie.

All times here are host times. They cannot certify a visible physical frame.
No prerecorded images are accepted as render output.
"""
import argparse
import hashlib
import json
import os
import platform
from pathlib import Path
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from forge.render_admission import run_exclusive

def sha(p):
    h=hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda:f.read(1<<20),b""):h.update(b)
    return h.hexdigest()

def utc():return datetime.now(timezone.utc).isoformat()

def main():
    start=time.perf_counter();started=utc()
    def host_load():
        return {"utc":utc(),"loadavg":list(os.getloadavg()) if hasattr(os,"getloadavg") else None,
                "cpu_count":os.cpu_count(),"platform":platform.platform()}
    load_start=host_load()
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("assets","motion","blender","out"):p.add_argument("--"+n,type=Path,required=True)
    p.add_argument("--frames",type=int,default=4)
    p.add_argument("--threads",type=int,default=8)
    p.add_argument("--body-assets",type=Path,help="optional pinned CC0 MakeHuman core directory")
    p.add_argument("--clearance-poles",action="store_true",help="opt in to temporal inter-leg capsule pole selection")
    p.add_argument("--binding-diffusion",type=int,default=0,help="opt-in weight smoothing iterations (0–300)")
    a=p.parse_args()
    if not 1<=a.frames<=37 or not 1<=a.threads<=32 or not 0<=a.binding_diffusion<=300 or a.out.exists():p.error("new output and 1–37 frames required")
    out=a.out.resolve();out.mkdir(parents=True);work=out/"_work";work.mkdir()
    base=work/"base";base.mkdir();frames=out/"frames";frames.mkdir()
    # Execute an immutable source snapshot. Copying scripts after a run can
    # falsely attribute later edits to an earlier render.
    snapshot=work/"source"
    source_files=("forge/__init__.py","forge/human_scan.py","forge/human_rig.py",
      "forge/scan_binding.py","forge/scan_segmentation.py",
      "forge/parametric_body.py","forge/gait_clearance.py","forge/wardrobe_coverage.py","forge/blender_wardrobe.py","forge/render_admission.py",
      "assets/makehuman-core-pins.json","tools/import-human-body.py",
      "assets/human-scan-pins.json","assets/cmu-walk-pins.json","tools/render-human-scan.py",
      "tools/retarget-human-walk.py","tools/render-human-frames.py","tools/scan-walk-capture.py",
      "src/proof-claim.js","tools/evaluate-proof-claim.js")
    for name in source_files:
        dest=snapshot/name;dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(ROOT/name,dest)
    source_hashes={name:sha(snapshot/name) for name in source_files}
    blender=str(a.blender.resolve(strict=True));assets=str(a.assets.resolve(strict=True))
    motion=str(a.motion.resolve(strict=True));steps=[]
    env=dict(os.environ,OPENBLAS_NUM_THREADS="1",OMP_NUM_THREADS=str(a.threads))
    def event(name,**fields):
        print(json.dumps({"event":name,"utc":utc(),"elapsed_ms":(time.perf_counter()-start)*1000,**fields}),flush=True)
    def run(name,cmd):
        t=time.perf_counter();s=utc();event("stage_start",stage=name,command=cmd)
        log=out/("stage-"+name+".log")
        with log.open("w",encoding="utf8") as f:
            child=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,
                                   errors="replace",env=env,bufsize=1)
            for line in child.stdout:
                f.write(line)
                if line.startswith("FORGE_EVENT "):
                    row=json.loads(line[len("FORGE_EVENT "):])
                    if row["event"]=="frame_complete" and row["frame"]==1:
                        shutil.copyfile(frames/row["file"],out/"render.png")
                        event("first_full_render_host",frame_sha256=row["sha256"],optical=False)
                    event("worker_event",stage=name,detail=row)
            code=child.wait()
        step={"stage":name,"command":cmd,"started":s,"ended":utc(),"exit_code":code,
              "wall_ms":(time.perf_counter()-t)*1000,"log":log.name,"log_sha256":sha(log)}
        steps.append(step);event("stage_end",**step)
        if code:raise RuntimeError(name+" failed: "+str(code))
    def blend(script,args,load=None):
        cmd=[blender,"-b","-t",str(a.threads),"--disable-autoexec","--python-exit-code","1"]
        if load:cmd.append(str(load))
        return cmd+["--python",str(snapshot/"tools"/script),"--",*map(str,args)]
    event("trigger",source_profile="real-scan",physical=False,frames=a.frames)
    try:
        run("compile",blend("render-human-scan.py",["--assets",assets,"--pins",snapshot/"assets/human-scan-pins.json",
                             "--out",base,"--prepare-only","--binding-diffusion",str(a.binding_diffusion)]))
        rigged=base/"scene.blend"
        if a.body_assets:
            rigged=work/"scene-core.blend"
            run("underbody",blend("import-human-body.py",["--scene",base/"scene.blend",
                "--assets",a.body_assets.resolve(strict=True),"--pins",snapshot/"assets/makehuman-core-pins.json",
                "--out",rigged,"--report",out/"body-core-report.json"]))
        run("retarget",blend("retarget-human-walk.py",["--scene",rigged,"--motion",motion,
              "--pins",snapshot/"assets/cmu-walk-pins.json","--out",out/"scene.blend","--report",out/"motion-report.json",
              *(["--clearance-poles"] if a.clearance_poles else [])]))
        run("render",blend("render-human-frames.py",["--out",frames,"--count",a.frames],load=out/"scene.blend"))
        encode=["ffmpeg","-y","-v","error","-framerate","30","-i",str(frames/"frame-%06d.png"),
                "-frames:v",str(a.frames),"-c:v","ffv1","-level","3","-pix_fmt","bgr0",
                "-threads","1",str(out/"movie.mkv")]
        run("encode",encode)
        # Decode every output frame and each source PNG to the same RGB layout.
        def decode(path):
            return subprocess.check_output(["ffmpeg","-v","error","-threads","1","-i",str(path),
              "-f","rawvideo","-pix_fmt","rgb24","-threads","1","-"])
        raw=decode(out/"movie.mkv");stride=1920*1080*3
        if len(raw)!=a.frames*stride:raise ValueError("decoded frame count mismatch")
        exact=[]
        for i in range(a.frames):
            original=decode(frames/f"frame-{i+1:06d}.png")
            if len(original)!=stride:raise ValueError("source dimensions mismatch")
            exact.append(raw[i*stride:(i+1)*stride]==original)
        if not all(exact):raise ValueError("lossless pixel verification failed")
        frame_info=json.loads((frames/"frame-times.json").read_text())
        render_seconds=next(s["wall_ms"] for s in steps if s["stage"]=="render")/1000
        encode_seconds=next(s["wall_ms"] for s in steps if s["stage"]=="encode")/1000
        movie={"protocol":"forge.human-movie-audit/1","frames":a.frames,"fps":30,
          "resolution":[1920,1080],"codec":"ffv1","pixel_exact":all(exact),
          "render_seconds":render_seconds,"encode_seconds":encode_seconds,
          "render_encode_realtime_factor":(a.frames/30)/(render_seconds+encode_seconds),
          "hour_export":"UNMEASURED","movie_sha256":sha(out/"movie.mkv")}
        (out/"movie-audit.json").write_text(json.dumps(movie,indent=2)+"\n")
        settings=json.loads((base/"render-settings.json").read_text())
        settings.update(action="walk",motion_validation="FAIL_UNVERIFIED",
                        hidden_body_reconstruction="INFERRED_NOT_VALIDATED" if a.body_assets else "MISSING")
        if a.body_assets:settings["body_core_report_sha256"]=sha(out/"body-core-report.json")
        (out/"render-settings.json").write_text(json.dumps(settings,indent=2)+"\n")
        shutil.copyfile(base/"ATTRIBUTION.txt",out/"ATTRIBUTION.txt")
        with (out/"ATTRIBUTION.txt").open("a") as f:
            f.write("\nMotion: "+json.loads((snapshot/"assets/cmu-walk-pins.json").read_text())["credit"]+
                    " BVH conversion by Bruce Hahne. Motion retargeted; raw data not redistributed.\n")
        (out/"processes.json").write_text(json.dumps({"protocol":"forge.scan-walk-processes/1",
            "source_files":source_hashes,"steps":steps,"host_load_start":load_start,"host_load_end":host_load()},indent=2)+"\n")
        for src,dst in [
          (snapshot/"tools/render-human-scan.py","render-human-scan.py"),
          (snapshot/"tools/retarget-human-walk.py","retarget-human-walk.py"),
          (snapshot/"tools/render-human-frames.py","render-human-frames.py"),
          (snapshot/"tools/scan-walk-capture.py","scan-walk-capture.py"),
          (snapshot/"forge/human_scan.py","human_scan.py"),(snapshot/"forge/human_rig.py","human_rig.py"),
          (snapshot/"assets/human-scan-pins.json","human-scan-pins.json"),
          (snapshot/"assets/cmu-walk-pins.json","cmu-walk-pins.json")]:
            shutil.copyfile(src,out/dst)
        # The first render is copied byte-for-byte, never painted or resized.
        if sha(out/"render.png")!=frame_info["frames"][0]["sha256"]:raise ValueError("first frame mismatch")
        names=["scene.blend","render.png","render-settings.json","render-human-scan.py","human_scan.py",
               "human_rig.py","human-scan-pins.json","ATTRIBUTION.txt","retarget-human-walk.py",
               "render-human-frames.py","scan-walk-capture.py","cmu-walk-pins.json","motion-report.json",
               "processes.json","movie.mkv","movie-audit.json","frames/frame-times.json"]
        if a.body_assets:names.extend(["body-core-report.json","_work/base/scene.blend","_work/scene-core.blend"])
        names.extend(s["log"] for s in steps)
        names.extend("frames/"+x["file"] for x in frame_info["frames"])
        (out/"render.log").write_text("\n".join((out/s["log"]).read_text(errors="replace") for s in steps))
        names.append("render.log")
        if any(sha(snapshot/n)!=h for n,h in source_hashes.items()):
            raise ValueError("source snapshot changed during capture")
        files={n:sha(out/n) for n in names};ended=utc();wall=(time.perf_counter()-start)*1000
        manifest={"protocol":"forge.beauty-capture/1","backend":"blender","tier":"final",
          "execution":"fresh-blender-pipeline","source_profile":"real-scan","action":"walk",
          "started":started,"ended":ended,"wall_ms":wall,"exit_code":0,
          "argv":sys.argv,"source_commit":settings["source_commit"],"files":files,
          "body_profile":"cc0-inferred" if a.body_assets else "scan-surface-only",
          "physical":"FAIL","realism":"FAIL","note":"Host timings only. No physical capture or independent review."}
        (out/"capture.json").write_text(json.dumps(manifest,indent=2)+"\n")
        result=subprocess.run(["node",str(snapshot/"tools/evaluate-proof-claim.js"),str(out)],
                              capture_output=True,text=True)
        (out/"claim.json").write_text(result.stdout)
        event("complete",wall_ms=wall,claim_exit=result.returncode,movie=movie,physical=False)
    except Exception as e:
        (out/"failure.json").write_text(json.dumps({"error":str(e),"steps":steps,"utc":utc()},indent=2))
        event("failed",error=str(e));raise

if __name__=="__main__":run_exclusive("scan-walk-capture",main)
