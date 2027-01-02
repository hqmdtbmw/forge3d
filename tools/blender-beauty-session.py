"""Real warm Cycles renders from an editable human scene, never a proof of photons."""
import argparse
import hashlib
import json
import math
import os
from datetime import datetime, timezone
from pathlib import Path
import sys
import time

import bpy
from mathutils import Vector


def sha(p):
    h=hashlib.sha256()
    with Path(p).open("rb") as f:
        for b in iter(lambda:f.read(1024*1024),b""):h.update(b)
    return h.hexdigest()


def stats(xs):
    a=sorted(xs);q=lambda p:a[math.ceil(p*len(a))-1];n=len(a)
    return {"min":a[0],"median":a[n//2] if n%2 else (a[n//2-1]+a[n//2])/2,
            "p95":q(.95),"p99":q(.99),"max":a[-1]}


def main():
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True)
    p.add_argument("--cohort",choices=("warm_edit","warm_camera","both"),required=True)
    p.add_argument("--runs",type=int,default=20);a=p.parse_args(sys.argv[sys.argv.index("--")+1:])
    if not 2<=a.runs<=100:raise ValueError("2–100 runs required")
    out=a.out.resolve()
    if not out.is_dir() or {p.name for p in out.iterdir()} - {"blender.log"}:raise ValueError("fresh output directory required")
    scene=bpy.context.scene
    if (scene.render.engine!="CYCLES" or scene.render.resolution_x!=1920 or scene.render.resolution_y!=1080
        or scene.render.resolution_percentage!=100 or scene.cycles.samples<32 or not scene.cycles.use_denoising):
        raise ValueError("full beauty profile required")
    scene.render.use_persistent_data=True
    camera=scene.camera
    original_cam=camera.matrix_world.copy()
    mats=list(bpy.data.objects["Human_jacket"].data.materials)
    if not mats:raise ValueError("jacket material missing")
    # Add one reversible parameter node per jacket material, keeping original
    # UV textures and all non-jacket materials intact.
    controls=[]
    for mat in mats:
        nt=mat.node_tree;bs=next(n for n in nt.nodes if n.type=="BSDF_PRINCIPLED")
        inp=bs.inputs["Base Color"];mix=nt.nodes.new("ShaderNodeMixRGB");mix.blend_type="MULTIPLY"
        mix.inputs[0].default_value=1
        if inp.is_linked:nt.links.new(inp.links[0].from_socket,mix.inputs[1])
        else:mix.inputs[1].default_value=inp.default_value
        nt.links.new(mix.outputs[0],inp);controls.append(mix)
    def set_state(i,cohort):
        tint=((1,1,1,1) if i%2==0 else (.35,.55,1,1))
        for n in controls:n.inputs[2].default_value=tint if cohort=="warm_edit" else (1,1,1,1)
        camera.matrix_world=original_cam.copy()
        if cohort=="warm_camera" and i%2:
            loc=camera.location.copy();loc.x=-loc.x;camera.location=loc
            camera.rotation_euler=(Vector((.06,0,.92))-loc).to_track_quat("-Z","Y").to_euler()
        bpy.context.view_layer.update()
    def render(name):
        scene.render.filepath=str(out/name)
        bpy.ops.render.render(write_still=True)
        return sha(out/name)
    def load():
        return {"loadavg":list(os.getloadavg()) if hasattr(os,"getloadavg") else None,
                "cpu_process_s":time.process_time(),"utc":datetime.now(timezone.utc).isoformat()}
    # Explicit full-quality warmup, not included in measured samples.
    set_state(0,"warm_edit");t=time.perf_counter()
    warm_hash=render("warmup.png");warm_ms=(time.perf_counter()-t)*1000
    rows=[]
    deadline=os.environ.get("FORGE_BENCH_DEADLINE_UTC")
    cutoff=datetime.fromisoformat(deadline).timestamp() if deadline else None
    cohorts=("warm_edit","warm_camera") if a.cohort=="both" else (a.cohort,)
    for i in range(a.runs):
        for cohort in cohorts:
            if cutoff is not None and time.time()>=cutoff:break
            before=load();t=time.perf_counter();set_state(i+1,cohort)
            name=f"{cohort}-{i:03d}.png";h=render(name);elapsed=(time.perf_counter()-t)*1000
            after=load()
            rows.append({"run":i+1,"cohort":cohort,"frame":name,"sha256":h,
                         "host_complete_ms":elapsed,"before":before,"after":after})
            print("FORGE_SESSION "+json.dumps({"run":i+1,"cohort":cohort,"host_ms":elapsed}),flush=True)
    report={"protocol":"forge.human-beauty-host-session/1","cohort":a.cohort,
      "engine":scene.render.engine,"resolution":[1920,1080],"samples":scene.cycles.samples,
      "denoise":scene.cycles.use_denoising,"persistent_data":True,"frame_cache":"none",
      "cpu_count":os.cpu_count(),"threads":scene.render.threads,
      "warmup_ms":warm_ms,"warmup_sha256":warm_hash,"runs":rows,
      "requested_runs":a.runs,"complete":len(rows)==a.runs*len(cohorts),
      "host_complete_ms":{c:stats([r["host_complete_ms"] for r in rows if r["cohort"]==c])
        for c in cohorts if any(r["cohort"]==c for r in rows)},
      "physical_first_visible":"UNMEASURED","physical_settled":"UNMEASURED","physical_timed_instant":"FAIL",
      "realism":"FAIL","note":"Host render completion is not optical presentation. Each PNG is freshly rendered. System load averages are not exclusive."}
    (out/"session.json").write_text(json.dumps(report,indent=2)+"\n")


if __name__=="__main__":main()
