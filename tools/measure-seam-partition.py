#!/usr/bin/env python3
"""Measure unfiltered proximity and separately classify observed shared seams."""
import argparse
import collections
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
from forge.seam_partition import partition

PARTS=("jacket","trousers","shoes")
SURFACES=("raw_inferred","owned_inferred","observed")


def sha(p):
    h=hashlib.sha256()
    with Path(p).open("rb") as f:
        for b in iter(lambda:f.read(1<<20),b""):h.update(b)
    return h.hexdigest()


def surface(ob,dg,source=False):
    ev=ob.evaluated_get(dg);m=ev.to_mesh()
    xyz=np.asarray([list(ev.matrix_world@v.co) for v in m.vertices])
    faces=np.asarray([(p.vertices[0],p.vertices[i],p.vertices[i+1])
       for p in m.polygons for i in range(1,len(p.vertices)-1)],int)
    ids=None
    if source:
        # A source-ID correspondence is only valid for topology-preserving
        # modifiers, with an independently verified vertex/polygon order.
        original=np.asarray([(p.vertices[0],p.vertices[i],p.vertices[i+1])
          for p in ob.data.polygons for i in range(1,len(p.vertices)-1)],int)
        if len(xyz)!=len(ob.data.vertices) or not np.array_equal(faces,original):
            raise ValueError("source topology changed: "+ob.name)
        ids=np.asarray([v.value for v in ob.data.attributes["source_vertex_id"].data],int)[faces]
    ev.to_mesh_clear()
    if not len(xyz) or not len(faces):raise ValueError("empty surface")
    return xyz,faces,ids


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("scene","library","out"):p.add_argument("--"+n,type=Path,required=True)
    p.add_argument("--start-frame",type=float,required=True);p.add_argument("--end-frame",type=float,required=True)
    p.add_argument("--hz",type=int,default=120);p.add_argument("--depth",type=int,default=8)
    p.add_argument("--epsilon-m",type=float,default=1e-5)
    p.add_argument("--seam-width-m",type=float,default=.002)
    a=p.parse_args(sys.argv[sys.argv.index("--")+1:])
    if a.out.exists() or a.out.is_symlink():raise ValueError("fresh output required")
    if not 1<=a.hz<=1000 or not 0<=a.depth<=16 or not 0<a.epsilon_m<a.seam_width_m:
        raise ValueError("invalid sampling or tolerance")
    begin=time.perf_counter();inputs={"scene":sha(a.scene),"library":sha(a.library)}
    native=ContinuousContact(a.library)
    bpy.ops.wm.open_mainfile(filepath=str(a.scene.resolve()))
    scene=bpy.context.scene;fps=scene.render.fps/scene.render.fps_base
    steps=(a.end_frame-a.start_frame)*a.hz/fps
    if (a.start_frame<scene.frame_start or a.end_frame>scene.frame_end or
        not 1<=round(steps)<=10000 or abs(steps-round(steps))>1e-6):
        raise ValueError("invalid or unaligned frame interval")
    steps=round(steps)
    body=bpy.data.objects["Human_inferred_body"]
    raw=body.copy();raw.animation_data_clear();scene.collection.objects.link(raw)
    owned=body.copy();owned.animation_data_clear();scene.collection.objects.link(owned)
    keep=[m for m in owned.modifiers if m.type=="MASK" and
          m.name=="Hide duplicate observed face and hands" and m.vertex_group=="Under-clothing visibility"]
    if len(keep)!=1:raise ValueError("missing observed-skin ownership mask")
    for m in list(raw.modifiers):
        if m.type=="MASK":raw.modifiers.remove(m)
    for m in list(owned.modifiers):
        if m.type=="MASK" and m!=keep[0]:owned.modifiers.remove(m)
    raw.hide_render=True;owned.hide_render=True
    objects={"raw_inferred":raw,"owned_inferred":owned,
             "observed":bpy.data.objects["Human_body"],
             **{p:bpy.data.objects["Human_"+p] for p in PARTS}}
    def sample(frame):
        n=math.floor(frame);scene.frame_set(n,subframe=frame-n)
        dg=bpy.context.evaluated_depsgraph_get()
        return {k:surface(ob,dg,k=="observed" or k in PARTS) for k,ob in objects.items()}
    prev=sample(a.start_frame);rows=[]
    totals={p:{"raw_inferred":{"contacts":0,"uncertain":0,"candidates":0},
               "owned_inferred":{"contacts":0,"uncertain":0,"candidates":0},
               "observed":{"raw_contacts":0,"raw_uncertain":0,"candidates":0,
                           "localized_contacts":0,"unclassified_contacts":0,
                           "localized_uncertain":0,"unclassified_uncertain":0}}
            for p in PARTS}
    try:
        for k in range(steps):
            lo=a.start_frame+k*fps/a.hz;hi=a.start_frame+(k+1)*fps/a.hz;cur=sample(hi)
            for name in objects:
                if not np.array_equal(prev[name][1],cur[name][1]):
                    raise ValueError("changing topology: "+name)
                if prev[name][2] is not None and not np.array_equal(prev[name][2],cur[name][2]):
                    raise ValueError("changing source IDs: "+name)
            row={"start_frame":lo,"end_frame":hi,"parts":{}}
            for part in PARTS:
                x,f,ids=prev[part];x1=cur[part][0];row["parts"][part]={}
                for surf in SURFACES:
                    b,g,bids=prev[surf];b1=cur[surf][0]
                    q=native.query(x[f],x1[f],b[g],b1[g],epsilon_m=a.epsilon_m,
                                   depth=a.depth,max_events=100000 if surf=="observed" else 0)
                    if surf=="observed":
                        result=partition(q,ids,bids,x[f],x1[f],b[g],b1[g],
                            epsilon_m=a.epsilon_m,max_width_m=a.seam_width_m)
                        c=result["counts"]["CONTACT_WITHIN_EPSILON"]
                        u=result["counts"]["UNRESOLVED"]
                        metrics={"raw_contacts":result["raw_contacts"],"raw_uncertain":result["raw_uncertain"],
                            "candidates":result["candidates"],"localized_contacts":c["localized"],
                            "unclassified_contacts":c["unclassified"],"localized_uncertain":u["localized"],
                            "unclassified_uncertain":u["unclassified"]}
                        result["witnesses"]= {k:v[:1] for k,v in result["witnesses"].items()}
                        row["parts"][part][surf]=result
                    else:
                        metrics={k:q[k] for k in ("contacts","uncertain","candidates")}
                        row["parts"][part][surf]=metrics
                    for key,value in metrics.items():totals[part][surf][key]+=value
            rows.append(row);prev=cur
            if (k+1)%36==0:print("SEAM_PROGRESS",k+1,"/",steps,flush=True)
    finally:
        bpy.data.objects.remove(raw,do_unlink=True);bpy.data.objects.remove(owned,do_unlink=True)
    if inputs!={"scene":sha(a.scene),"library":sha(a.library)}:raise ValueError("inputs changed")
    raw_fail=any(t[s]["contacts"] or t[s]["uncertain"] for t in totals.values()
                 for s in ("raw_inferred","owned_inferred")) or any(
                 t["observed"]["raw_contacts"] or t["observed"]["raw_uncertain"] for t in totals.values())
    residual=any(t["raw_inferred"]["contacts"] or t["raw_inferred"]["uncertain"] or
                 t["owned_inferred"]["contacts"] or t["owned_inferred"]["uncertain"] or
                 t["observed"]["unclassified_contacts"] or t["observed"]["raw_uncertain"]
                 for t in totals.values())
    report={"protocol":"forge.seam-partition-scan/1","input_sha256":inputs,
      "implementation_sha256":{str(f.relative_to(ROOT)):sha(f) for f in
       (Path(__file__).resolve(),ROOT/"forge/seam_partition.py",ROOT/"forge/seam_certificate.py",
        ROOT/"forge/continuous_collision.py",ROOT/"forge/native/continuous_contact.cpp")},
      "sample_hz":a.hz,"depth":a.depth,"epsilon_m":a.epsilon_m,"maximum_seam_width_m":a.seam_width_m,
      "intervals":steps,"totals":totals,"rows":rows,"suppressed_contacts":0,
      "raw_gate":"FAIL" if raw_fail else "PASS","residual_gate":"FAIL" if residual else "UNVERIFIED",
      "ownership_coverage":"UNVERIFIED","physical":"FAIL_NOT_CAPTURED","realism":"FAIL_UNVERIFIED",
      "nonlinear_motion":"UNVERIFIED","wall_ms":(time.perf_counter()-begin)*1000,
      "scope":"Shared-edge localization is not removal or clearance; all raw counts retained. Unresolved always fails."}
    a.out.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print("SEAM_PARTITION",json.dumps({k:v for k,v in report.items() if k!="rows"}),flush=True)
    return 2 if raw_fail or residual else 3 # ownership and nonlinear motion unverified


if __name__=="__main__":sys.exit(main())
