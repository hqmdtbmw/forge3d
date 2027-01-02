#!/usr/bin/env python3
"""Compare raw inferred and provenance-aware collision surfaces without hiding failures."""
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


def surface(ob,dg):
    ev=ob.evaluated_get(dg);m=ev.to_mesh()
    xyz=np.asarray([list(ev.matrix_world@v.co) for v in m.vertices])
    # Deterministic fan of evaluated polygons. The retained mask has a fixed
    # vertex group, so topology is stable; verify that at every sample.
    faces=np.asarray([(p.vertices[0],p.vertices[i],p.vertices[i+1])
       for p in m.polygons for i in range(1,len(p.vertices)-1)],int)
    ev.to_mesh_clear()
    if not len(xyz) or not len(faces):raise ValueError("empty collision surface")
    return xyz,faces


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("scene","library","raw-summary","out"):p.add_argument("--"+n,type=Path,required=True)
    p.add_argument("--hz",type=int,default=120);p.add_argument("--depth",type=int,default=8)
    a=p.parse_args(sys.argv[sys.argv.index("--")+1:])
    if a.out.exists() or a.out.is_symlink():raise ValueError("fresh output required")
    start=time.perf_counter();hashes={n:sha(getattr(a,n.replace("-","_"))) for n in ("scene","library","raw-summary")}
    raw=json.loads(a.raw_summary.read_text())
    if (raw.get("protocol")!="forge.continuous-contact-summary/1" or
        raw["scene_sha256"]!=hashes["scene"] or raw["native_library_sha256"]!=hashes["library"] or
        raw["sample_hz"]!=a.hz or raw["depth"]!=a.depth):
        raise ValueError("raw summary does not bind the requested scene and settings")
    native=ContinuousContact(a.library)
    bpy.ops.wm.open_mainfile(filepath=str(a.scene.resolve()))
    scene=bpy.context.scene;fps=scene.render.fps/scene.render.fps_base
    body=bpy.data.objects["Human_inferred_body"]
    owned=body.copy();owned.animation_data_clear();scene.collection.objects.link(owned)
    # Retain ONLY the source-ownership mask that removes duplicate inferred
    # head/hands. Never apply garment occlusion masks to the collider.
    keep=[m for m in owned.modifiers if m.type=="MASK" and
          m.name=="Hide duplicate observed face and hands" and m.vertex_group=="Under-clothing visibility"]
    if len(keep)!=1:raise ValueError("expected explicit observed-skin ownership mask")
    for m in list(owned.modifiers):
        if m.type=="MASK" and m!=keep[0]:owned.modifiers.remove(m)
    owned.hide_render=True
    raw_body=body.copy();raw_body.animation_data_clear();scene.collection.objects.link(raw_body)
    for m in list(raw_body.modifiers):
        if m.type=="MASK":raw_body.modifiers.remove(m)
    raw_body.hide_render=True
    objs={"raw_inferred":raw_body,"owned_inferred":owned,
          "observed_scan_skin":bpy.data.objects["Human_body"],
          **{p:bpy.data.objects["Human_"+p] for p in ("jacket","trousers","shoes")}}
    intervals=raw["intervals"];first=raw["rows"][0]["start_frame"]
    last=raw["rows"][-1]["end_frame"]
    if intervals<1 or abs((last-first)*a.hz/fps-intervals)>1e-6:
        raise ValueError("raw interval range mismatch")
    def sample(frame):
        n=math.floor(frame);scene.frame_set(n,subframe=frame-n)
        dg=bpy.context.evaluated_depsgraph_get()
        return {k:surface(v,dg) for k,v in objs.items()}
    prev=sample(first);rows=[]
    totals={p:{s:{k:0 for k in ("candidates","contacts","uncertain")}
                for s in ("owned_inferred","observed_scan_skin")}
            for p in ("jacket","trousers","shoes")}
    for i in range(intervals):
        lo=first+i*fps/a.hz;hi=first+(i+1)*fps/a.hz;cur=sample(hi)
        for name in objs:
            if not np.array_equal(prev[name][1],cur[name][1]):
                raise ValueError("changing collision topology: "+name)
        row={"start_frame":lo,"end_frame":hi,"parts":{}}
        for part in totals:
            row["parts"][part]={}
            x,f=prev[part];x1,_=cur[part]
            for surface_name in totals[part]:
                b,g=prev[surface_name];b1,_=cur[surface_name]
                q=native.query(x[f],x1[f],b[g],b1[g],epsilon_m=raw["epsilon_m"],
                               depth=a.depth,max_events=1)
                counts={k:q[k] for k in ("candidates","contacts","uncertain")}
                row["parts"][part][surface_name]={**counts,"witnesses":q["events"],
                                                  "truncated":q["truncated"]}
                for k,v in counts.items():totals[part][surface_name][k]+=v
        rows.append(row);prev=cur
    bpy.data.objects.remove(owned,do_unlink=True);bpy.data.objects.remove(raw_body,do_unlink=True)
    if any(sha(getattr(a,n.replace("-","_")))!=h for n,h in hashes.items()):
        raise ValueError("inputs changed")
    clean=all(x["contacts"]==x["uncertain"]==0 for p in totals.values() for x in p.values())
    report={"protocol":"forge.semantic-contact/1","input_sha256":hashes,
      "implementation_sha256":{str(f.relative_to(ROOT)):sha(f) for f in
          (Path(__file__).resolve(),ROOT/"forge/continuous_collision.py",ROOT/"forge/native/continuous_contact.cpp")},
      "sample_hz":a.hz,"intervals":intervals,"epsilon_m":raw["epsilon_m"],"depth":a.depth,
      "totals":totals,"rows":rows,"raw_inferred_totals":raw["totals"],
      "semantic_linear_gate":"PASS" if clean else "FAIL","raw_linear_gate":raw["linear_motion_gate"],
      "ownership_coverage":"UNVERIFIED","physical":"FAIL_NOT_CAPTURED","realism":"FAIL_UNVERIFIED",
      "nonlinear_motion":"UNVERIFIED","wall_ms":(time.perf_counter()-start)*1000,
      "scope":"Both observed skin and inferred under-clothing are checked. Raw inferred collisions are retained separately. Ownership boundaries require independent review; no physical pass."}
    a.out.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print("SEMANTIC_CONTACT",json.dumps({k:v for k,v in report.items() if k!="rows"}),flush=True)
    return 2 if not clean or raw["linear_motion_gate"]!="PASS" else 3 # ownership unverified


if __name__=="__main__":sys.exit(main())
