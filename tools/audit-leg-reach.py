#!/usr/bin/env python3
"""Compare saved retargeted joint trajectories without claiming a physical pass."""
import argparse,hashlib,json,math,sys
from pathlib import Path
import bpy
import numpy as np

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from forge.gait_trajectory import angular_speed,knee_flex,summary
from forge.gait_anatomy import sample

NAMES=[n+"."+side for side in ("L","R") for n in ("thigh","shin","foot")]

def sha(path):
    h=hashlib.sha256()
    with Path(path).open("rb") as f:
        for b in iter(lambda:f.read(1<<20),b""):h.update(b)
    return h.hexdigest()

def collect(path,hz):
    bpy.ops.wm.open_mainfile(filepath=str(path.resolve()))
    s=bpy.context.scene;r=bpy.data.objects["HumanRig"];fps=s.render.fps/s.render.fps_base
    count=(s.frame_end-s.frame_start)*hz/fps
    if not 2<=round(count)<=2000 or abs(count-round(count))>1e-7:raise ValueError("invalid sample grid")
    heads={n:[] for n in NAMES};quats={n:[] for n in NAMES}
    for i in range(round(count)+1):
        frame=s.frame_start+i*fps/hz;n=math.floor(frame)
        s.frame_set(n,subframe=frame-n);bpy.context.view_layer.update()
        for name in NAMES:
            b=r.pose.bones[name];heads[name].append(list(r.matrix_world@b.head))
            quats[name].append(list(b.rotation_quaternion))
    return ({n:np.asarray(v) for n,v in heads.items()},{n:np.asarray(v) for n,v in quats.items()},
            (s.frame_start,s.frame_end,fps))

def describe(heads,quats,hz):
    limbs={};clear=[]
    for side in ("L","R"):
        h,k,a=(heads[n+"."+side] for n in ("thigh","shin","foot"))
        limbs[side]={"knee_flex_deg":summary(knee_flex(h,k,a))}
    for i in range(len(heads[NAMES[0]])):
        legs={side:[heads[n+"."+side][i] for n in ("thigh","shin","foot")]+
              [heads["foot."+side][i]+np.array([0.,.15,0.])] for side in ("L","R")}
        # Toe proxy is explicitly synthetic; only use thigh/shin clearance.
        q=sample(legs)
        clear.append(min(p["clearance_m"] for p in q["pairs"] if p["left"]<2 and p["right"]<2))
    return {"limbs":limbs,"local_joint_speed_deg_s":{n:summary(angular_speed(quats[n],hz)) for n in NAMES},
      "leg_capsule_proxy_clearance_m":summary(clear)}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("baseline","candidate","out"):p.add_argument("--"+n,type=Path,required=True)
    p.add_argument("--hz",type=int,default=120);a=p.parse_args(sys.argv[sys.argv.index("--")+1:])
    if a.out.exists() or not 30<=a.hz<=240:raise ValueError("fresh output and valid rate required")
    hashes={n:sha(getattr(a,n)) for n in ("baseline","candidate")}
    bh,bq,bgrid=collect(a.baseline,a.hz);ch,cq,cgrid=collect(a.candidate,a.hz)
    if bgrid!=cgrid or any(bh[n].shape!=ch[n].shape for n in NAMES):raise ValueError("grid mismatch")
    delta={n:summary(np.linalg.norm(ch[n]-bh[n],axis=1)) for n in NAMES}
    report={"protocol":"forge.leg-reach-audit/1","sha256":hashes,"sample_hz":a.hz,
      "implementation_sha256":{str(f.relative_to(ROOT)):sha(f) for f in
        (Path(__file__).resolve(),ROOT/"forge/gait_trajectory.py",ROOT/"forge/gait_anatomy.py")},
      "sample_count":len(bh[NAMES[0]]),"baseline":describe(bh,bq,a.hz),
      "candidate":describe(ch,cq,a.hz),"joint_position_delta_m":delta,
      "scope":"Joint and approximate capsule diagnostics; no mesh, cloth, optical or physical pass.",
      "physical":"FAIL_NOT_CAPTURED","realism":"FAIL_UNVERIFIED"}
    if hashes!={n:sha(getattr(a,n)) for n in hashes}:raise ValueError("input changed")
    a.out.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print("LEG_REACH_AUDIT",json.dumps({"samples":report["sample_count"],
      "baseline_min_clearance":report["baseline"]["leg_capsule_proxy_clearance_m"]["min"],
      "candidate_min_clearance":report["candidate"]["leg_capsule_proxy_clearance_m"]["min"]}),flush=True)

if __name__=="__main__":main()
