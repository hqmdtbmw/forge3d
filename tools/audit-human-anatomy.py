"""Sample actual rig poses for conservative gait proxies; not physical proof."""
import argparse,hashlib,json,math,sys
from pathlib import Path
import bpy,numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from forge.gait_anatomy import sample
p=argparse.ArgumentParser()
for n in ("scene","out"):p.add_argument("--"+n,type=Path,required=True)
a=p.parse_args(sys.argv[sys.argv.index("--")+1:])
if a.out.exists():raise ValueError("fresh output required")
bpy.ops.wm.open_mainfile(filepath=str(a.scene.resolve()))
s=bpy.context.scene;rig=bpy.data.objects["HumanRig"]
if s.render.fps!=30:raise ValueError("30 fps scene required")
rows=[];prev=None;max_speed=0.
for k in range((s.frame_end-s.frame_start)*4+1):
    f=s.frame_start+k/4;s.frame_set(int(f),subframe=f-int(f))
    mat=rig.matrix_world;legs={};rot={}
    for side in ("L","R"):
        bones=[rig.pose.bones[n+"."+side] for n in ("thigh","shin","foot")]
        legs[side]=np.asarray([list(mat@bones[0].head),list(mat@bones[1].head),
            list(mat@bones[2].head),list(mat@bones[2].tail)])
        for bone in bones:rot[bone.name]=(mat@bone.matrix).to_quaternion()
    result=sample(legs)
    if prev:
        angles=[prev[n].rotation_difference(q).angle for n,q in rot.items()]
        max_speed=max(max_speed,*(math.degrees(min(abs(x),2*math.pi-abs(x)))*120 for x in angles))
    prev=rot
    rows.append({"time_s":k/120,**result})
worst=min(rows,key=lambda r:r["minimum_capsule_clearance_m"])
overlap=max(0.,-worst["minimum_capsule_clearance_m"])
flex=max(v for r in rows for v in r["knee_flexion_deg"].values())
report={"protocol":"forge.gait-anatomy-proxy/1",
 "scene_sha256":hashlib.sha256(a.scene.read_bytes()).hexdigest(),
 "implementation_sha256":{"audit":hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
   "geometry":hashlib.sha256((ROOT/"forge/gait_anatomy.py").read_bytes()).hexdigest()},
 "sample_hz":120,"frames":len(rows),
 "max_capsule_overlap_m":overlap,"worst_time_s":worst["time_s"],
 "min_knee_lateral_m":min(r["knee_lateral_m"] for r in rows),
 "min_ankle_lateral_m":min(r["ankle_lateral_m"] for r in rows),
 "max_knee_flexion_deg":flex,"max_joint_speed_deg_s":max_speed,
 "proxy_limits":{"max_capsule_overlap_m":.005,"max_knee_flexion_deg":150},
 "proxy_pass":overlap<=.005 and flex<=150,"continuous_collision":"FAIL_SAMPLED_ONLY",
 "physical_verified":False,"scope":"rig capsules are approximate; not skin/cloth collision or perceptual review",
 "rows":rows}
a.out.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
print("GAIT_PROXY",json.dumps({k:v for k,v in report.items() if k!="rows"}))
