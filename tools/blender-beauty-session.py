"""Real warm Cycles renders from an editable human scene, never a proof of photons."""
import argparse
import hashlib
import json
import math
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
    p.add_argument("--cohort",choices=("warm_edit","warm_camera"),required=True)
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
    def set_state(i):
        tint=((1,1,1,1) if i%2==0 else (.35,.55,1,1))
        for n in controls:n.inputs[2].default_value=tint
        camera.matrix_world=original_cam.copy()
        if a.cohort=="warm_camera" and i%2:
            loc=camera.location.copy();loc.x=-loc.x;camera.location=loc
            camera.rotation_euler=(Vector((0,0,.86))-loc).to_track_quat("-Z","Y").to_euler()
        if a.cohort=="warm_camera":
            for n in controls:n.inputs[2].default_value=(1,1,1,1)
        bpy.context.view_layer.update()
    def render(name):
        scene.render.filepath=str(out/name)
        bpy.ops.render.render(write_still=True)
        return sha(out/name)
    # Explicit full-quality warmup, not included in measured samples.
    set_state(0);t=time.perf_counter();warm_hash=render("warmup.png");warm_ms=(time.perf_counter()-t)*1000
    rows=[]
    for i in range(a.runs):
        t=time.perf_counter();set_state(i+1)
        name=f"frame-{i:03d}.png";h=render(name);elapsed=(time.perf_counter()-t)*1000
        rows.append({"run":i+1,"frame":name,"sha256":h,"host_complete_ms":elapsed})
    report={"protocol":"forge.human-beauty-host-session/1","cohort":a.cohort,
      "engine":scene.render.engine,"resolution":[1920,1080],"samples":scene.cycles.samples,
      "denoise":scene.cycles.use_denoising,"persistent_data":True,"frame_cache":"none",
      "warmup_ms":warm_ms,"warmup_sha256":warm_hash,"runs":rows,
      "host_complete_ms":stats([r["host_complete_ms"] for r in rows]),
      "physical_first_visible":"UNMEASURED","physical_settled":"UNMEASURED","physical_timed_instant":"FAIL",
      "realism":"FAIL","note":"Host render completion is not optical presentation. Each PNG is freshly rendered."}
    (out/"session.json").write_text(json.dumps(report,indent=2)+"\n")


if __name__=="__main__":main()
