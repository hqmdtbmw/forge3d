#!/usr/bin/env python3
"""Measure piecewise-linear continuous proximity on a saved editable scan scene.

The native query is explicitly compiled separately. A positive or unresolved
contact fails the sampled linear-motion gate. This is not physical capture.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys
import time
import bpy
import numpy as np

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from forge.continuous_collision import ContinuousContact


def sha(p):
    h=hashlib.sha256()
    with Path(p).open("rb") as f:
        for b in iter(lambda:f.read(1<<20),b""):h.update(b)
    return h.hexdigest()


def triangles(ob,dg):
    # Fix the triangulation in rest space. Blender may choose a different
    # diagonal for a deformed quad at each pose, which is not stable topology.
    ob.data.calc_loop_triangles()
    faces=np.asarray([tuple(t.vertices) for t in ob.data.loop_triangles],dtype=int)
    ev=ob.evaluated_get(dg);m=ev.to_mesh()
    if len(m.vertices)!=len(ob.data.vertices):raise ValueError("topology-changing modifier")
    xyz=np.asarray([list(ev.matrix_world@v.co) for v in m.vertices])
    ev.to_mesh_clear()
    if not len(faces):raise ValueError("empty triangle surface")
    return xyz,faces


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("scene","library","out"):p.add_argument("--"+n,type=Path,required=True)
    p.add_argument("--start-frame",type=float,required=True)
    p.add_argument("--end-frame",type=float,required=True)
    p.add_argument("--hz",type=int,default=120)
    p.add_argument("--epsilon-m",type=float,default=1e-5)
    p.add_argument("--depth",type=int,default=8)
    a=p.parse_args(sys.argv[sys.argv.index("--")+1:])
    if a.out.exists() or a.out.is_symlink():raise ValueError("fresh output required")
    if not 1<=a.hz<=1000 or not a.start_frame<a.end_frame:raise ValueError("invalid time interval")
    begin=time.perf_counter();scene_hash=sha(a.scene);lib_hash=sha(a.library)
    native=ContinuousContact(a.library)
    bpy.ops.wm.open_mainfile(filepath=str(a.scene.resolve()))
    scene=bpy.context.scene;fps=scene.render.fps/scene.render.fps_base
    if a.start_frame<scene.frame_start or a.end_frame>scene.frame_end:raise ValueError("frame range")
    count=(a.end_frame-a.start_frame)*a.hz/fps
    steps=round(count)
    if not 1<=steps<=10000 or abs(count-steps)>1e-6:raise ValueError("unaligned sampling interval")
    body=bpy.data.objects["Human_inferred_body"];probe=body.copy();probe.animation_data_clear()
    scene.collection.objects.link(probe)
    for mod in list(probe.modifiers):
        if mod.type=="MASK":probe.modifiers.remove(mod)
    probe.hide_render=True
    objects={"body":probe,**{p:bpy.data.objects["Human_"+p] for p in ("jacket","trousers","shoes")}}
    def snapshot(frame):
        whole=math.floor(frame);scene.frame_set(whole,subframe=frame-whole)
        dg=bpy.context.evaluated_depsgraph_get()
        return {name:triangles(ob,dg) for name,ob in objects.items()}
    prev=snapshot(a.start_frame);rows=[];totals={p:{"contacts":0,"uncertain":0,"candidates":0} for p in objects if p!="body"}
    for step in range(steps):
        frame=a.start_frame+(step+1)*fps/a.hz
        cur=snapshot(frame);row={"start_frame":a.start_frame+step*fps/a.hz,"end_frame":frame,"parts":{}}
        for part in totals:
            for name in (part,"body"):
                if not np.array_equal(prev[name][1],cur[name][1]):
                    raise ValueError("topology changed during motion")
            av,af=prev[part];av1,_=cur[part];bv,bf=prev["body"];bv1,_=cur["body"]
            q=native.query(av[af],av1[af],bv[bf],bv1[bf],epsilon_m=a.epsilon_m,
                           depth=a.depth,max_events=16)
            row["parts"][part]=q
            for key in totals[part]:totals[part][key]+=q[key]
        rows.append(row);prev=cur
    bpy.data.objects.remove(probe,do_unlink=True)
    if sha(a.scene)!=scene_hash or sha(a.library)!=lib_hash:raise ValueError("inputs changed")
    clean=all(v["contacts"]==v["uncertain"]==0 for v in totals.values())
    result={"protocol":"forge.linear-continuous-scan/1","scene_sha256":scene_hash,
       "native_library_sha256":lib_hash,"implementation_sha256":{
          str(f.relative_to(ROOT)):sha(f) for f in (Path(__file__).resolve(),
             ROOT/"forge/continuous_collision.py",ROOT/"forge/native/continuous_contact.cpp")},
       "sample_hz":a.hz,"fps":fps,"epsilon_m":a.epsilon_m,"subdivision_depth":a.depth,
       "intervals":steps,"totals":totals,"rows":rows,
       "linear_motion_gate":"PASS" if clean else "FAIL",
       "physical":"FAIL_NOT_CAPTURED","nonlinear_motion":"UNVERIFIED",
       "realism":"FAIL_UNVERIFIED","wall_ms":(time.perf_counter()-begin)*1000,
       "scope":"Unmasked body vs separate garments; piecewise-linear vertices, not physical capture."}
    a.out.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    print("CONTINUOUS_SCAN",json.dumps({k:v for k,v in result.items() if k!="rows"}),flush=True)
    return 0 if clean else 2

if __name__=="__main__":sys.exit(main())
