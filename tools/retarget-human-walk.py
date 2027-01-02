"""Retarget a pinned CMU walking reference to the scan-pose rig.

This is a first FK candidate, not a validated gait. Root and joint deltas are
transferred in world space relative to the best matching source frame. The
separate audit measures actual sole motion; it must not be assumed to pass.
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
from mathutils import Quaternion, Vector

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from forge.human_rig import BONES
from forge.human_scan import PARTS
from forge.leg_reach import maximum_reach,ramp_swing_lifts,support_weight

MAP={
 "pelvis":"Hips","spine":"Spine","chest":"Spine1","neck":"Neck1","head":"Head",
 "clavicle.L":"LeftShoulder","upper_arm.L":"LeftArm","forearm.L":"LeftForeArm","hand.L":"LeftHand",
 "clavicle.R":"RightShoulder","upper_arm.R":"RightArm","forearm.R":"RightForeArm","hand.R":"RightHand",
 "thigh.L":"LeftUpLeg","shin.L":"LeftLeg","foot.L":"LeftFoot",
 "thigh.R":"RightUpLeg","shin.R":"RightLeg","foot.R":"RightFoot",
}

def sha(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for b in iter(lambda:f.read(1<<20),b""):h.update(b)
    return h.hexdigest()

def main():
    p=argparse.ArgumentParser()
    for name in ("scene","motion","pins","out","report"):p.add_argument("--"+name,type=Path,required=True)
    p.add_argument("--clearance-poles",action="store_true",help="select temporally coherent knee poles using inter-leg capsule clearance")
    p.add_argument("--min-knee-flex-deg",type=float,default=0.,
        help="Minimum knee bend in the coupled reach solve; 0 preserves the legacy solve")
    p.add_argument("--swing-ramp-frames",type=int,default=0,
        help="Ease swing clearance from support over this many 120 Hz source samples")
    p.add_argument("--stride-scale",type=float,default=1.,
        help="Scale forward travel before solving foot anchors and root reach")
    p.add_argument("--knee-clearance-mm",type=float,default=2.,
        help="Target capsule margin for --clearance-poles; independently audit it")
    a=p.parse_args(sys.argv[sys.argv.index("--")+1:])
    if not 0<=a.knee_clearance_mm<=20 or (not a.clearance_poles and a.knee_clearance_mm!=2.):
        raise ValueError("invalid clearance margin or missing --clearance-poles")
    if not 0<=a.min_knee_flex_deg<=45 or not 0<=a.swing_ramp_frames<=32 or not .5<=a.stride_scale<=1.:
        raise ValueError("invalid knee flex, swing ramp or stride scale")
    if (a.out.exists() or a.report.exists() or a.out.is_symlink() or a.report.is_symlink() or
        a.out.resolve()==a.report.resolve() or a.out.suffix!=".blend" or a.report.suffix!=".json"):
        raise ValueError("distinct fresh output paths required")
    implementation={str(f.relative_to(ROOT)):sha(f) for f in
        (Path(__file__).resolve(),ROOT/"forge/leg_reach.py",ROOT/"forge/gait_clearance.py",
         ROOT/"forge/human_rig.py")}
    pin=json.loads(a.pins.read_text())
    if sha(a.motion)!=pin["sha256"]:raise ValueError("motion digest mismatch")
    bpy.ops.wm.open_mainfile(filepath=str(a.scene.resolve()))
    scene=bpy.context.scene;rig=bpy.data.objects["HumanRig"]
    bpy.ops.import_anim.bvh(filepath=str(a.motion),global_scale=1.,frame_start=1,
                            use_fps_scale=False,update_scene_fps=False)
    source=bpy.context.object
    if source==rig or source.type!="ARMATURE":raise ValueError("BVH import failed")
    if any(n not in source.pose.bones for n in [*MAP.values(),"LeftToeBase","RightToeBase"]):raise ValueError("missing source joint")
    src_action=source.animation_data.action
    first,last=map(int,src_action.frame_range)
    # CMU faces -Y after Blender import; the scan faces +Y.
    align=Quaternion((0,0,1),math.pi)
    rest={n:(Vector(h),Vector(t),parent) for n,parent,h,t,r in BONES}
    def source_pose(frame):
        scene.frame_set(frame)
        mat=source.matrix_world
        return {n:(mat@source.pose.bones[s].head,
                   mat@source.pose.bones[s].tail,
                   (mat@source.pose.bones[s].matrix).to_quaternion())
                for n,s in {**MAP,"toe.L":"LeftToeBase","toe.R":"RightToeBase"}.items()}
    # 1.2 seconds at 30 fps, four 120-Hz source samples per output frame.
    key_rate=120;output_fps=30;nframes=145;step=1;span=(nframes-1)*step
    frame_time=next((float(line.split(":",1)[1]) for line in a.motion.read_text().splitlines()
                     if line.strip().startswith("Frame Time:")),None)
    if frame_time is None or abs(frame_time-1/key_rate)>1e-5:
        raise ValueError("source frame rate does not match 120 Hz solver")
    if last-first<span:raise ValueError("motion clip too short")
    weighted=[n for n in MAP if n.startswith(("thigh","shin","foot","upper_arm","forearm","chest","head"))]
    best=None
    for f in range(first,last-span+1,2):
        pose=source_pose(f);err=0.
        for n in weighted:
            h,t,_=pose[n];direction=align@(t-h).normalized()
            desired=(rest[n][1]-rest[n][0]).normalized()
            weight=3. if n.startswith(("thigh","shin","foot")) else 1.
            err+=weight*(1.-max(-1.,min(1.,direction.dot(desired))))
        # Select a reference whose foot/pelvis arrangement also fits the
        # scanned pose, not merely the individual joint directions.
        src_leg=sum((pose[a][0]-pose[b][0]).length for a,b in
                    (("thigh.L","shin.L"),("shin.L","foot.L")))
        dst_leg=sum((rest[a][0]-rest[b][0]).length for a,b in
                    (("thigh.L","shin.L"),("shin.L","foot.L")))
        s0=dst_leg/src_leg
        for side in ("L","R"):
            ft="foot."+side
            actual=(align@(pose[ft][0]-pose["pelvis"][0]))*s0
            target=rest[ft][0]-rest["pelvis"][0]
            err+=.75*((actual-target).length/.08)**2
        if best is None or err<best[0]:best=(err,f)
    err,ref=best
    poses=[source_pose(ref+i*step) for i in range(nframes)]
    reference=poses[0]
    srcleg=sum((reference[a][0]-reference[b][0]).length for a,b in
               [("thigh.L","shin.L"),("shin.L","foot.L")])
    dstleg=sum((rest[a][0]-rest[b][0]).length for a,b in
               [("thigh.L","shin.L"),("shin.L","foot.L")])
    scale=dstleg/srcleg
    if not .02<scale<.2:raise ValueError("unexpected source units")
    # Remove the source armature/action before saving. Only the retargeted
    # character action is retained; original BVH data is not redistributed.
    bpy.data.objects.remove(source,do_unlink=True)
    if src_action.users==0:bpy.data.actions.remove(src_action)
    for pb in rig.pose.bones:
        pb.rotation_mode="QUATERNION";pb.rotation_quaternion=(1,0,0,0);pb.location=(0,0,0)
    # Solve ankle targets from the source trajectory, rather than assuming
    # equal limb proportions. A planted contact point is anchored in world
    # space; swing feet follow the captured trajectory. This is a candidate
    # contact solver, checked separately on evaluated mesh vertices.
    rest_rot={n:rig.data.bones[n].matrix_local.to_quaternion() for n in MAP}
    shoe=bpy.data.objects["Human_shoes"]
    sole={}
    for side,sgn in (("L",-1),("R",1)):
        verts=[shoe.matrix_world@v.co for v in shoe.data.vertices
               if ((v.co.x<.06) if sgn<0 else (v.co.x>=.06))]
        zmin=min(v.z for v in verts)
        sole[side]=[v.copy() for v in verts if v.z<=zmin+.012]
        if len(sole[side])<3:raise ValueError("missing sole")
    def projected(v,axis):
        q=v-axis*v.dot(axis)
        if q.length<1e-7:raise ValueError("degenerate knee plane")
        return q.normalized()
    # A fixed anatomical rest plane, rotated with the pelvis, avoids source
    # knee-plane flips as the reference leg approaches full extension.
    rest_poles={}
    for side in ("L","R"):
        th,sh,ft=(k+"."+side for k in ("thigh","shin","foot"))
        axis=(rest[ft][0]-rest[th][0]).normalized()
        rest_poles[side]=projected(rest[sh][0]-rest[th][0],axis)
    def orient_chain_bone(name,child,axis,normal,rest_normal):
        old=(rest[child][0]-rest[name][0]).normalized()
        new=axis.normalized()
        swing=old.rotation_difference(new)
        before=projected(swing@projected(rest_normal.cross(old),old),new)
        after=projected(normal.cross(new),new)
        twist=math.atan2(new.dot(before.cross(after)),before.dot(after))
        return Quaternion(new,twist)@swing@rest_rot[name]
    def hip_position(root_delta,desired,side):
        phead=rest["pelvis"][0]+root_delta
        return phead+desired["pelvis"]@(rest_rot["pelvis"].inverted()@
                   (rest["thigh."+side][0]-rest["pelvis"][0]))
    # Infer support intervals from source toe/heel points in world space.
    source_points={side:[[ *pose["foot."+side][:2],*pose["toe."+side][:2]]
                        for pose in poses] for side in ("L","R")}
    floor=min(p.z for side in ("L","R") for row in source_points[side] for p in row)
    stance={side:[] for side in ("L","R")};lifts={side:[] for side in ("L","R")}
    for side in ("L","R"):
        for i,src in enumerate(source_points[side]):
            prev=source_points[side][i-1 if i else 1];low=min(p.z for p in src)
            height=(low-floor)*scale
            candidates=[j for j,p in enumerate(src) if (p.z-low)*scale<=.035]
            speed=min(math.hypot(src[j].x-prev[j].x,src[j].y-prev[j].y)*scale*float(key_rate)
                      for j in candidates)
            yes=height<=.055 and speed<=.65
            stance[side].append(yes);lifts[side].append(0. if yes else max(0.,height-.045))
    for side in ("L","R"):
        flags=stance[side]
        for i in range(1,len(flags)-3):
            if flags[i-1] and not any(flags[i:i+3]) and flags[i+3]:
                flags[i:i+3]=[True]*3
        start=0
        while start<len(flags):
            if not flags[start]:start+=1;continue
            end=start
            while end<len(flags) and flags[end]:end+=1
            if end-start<6:flags[start:end]=[False]*(end-start)
            start=end
        for i,yes in enumerate(flags):
            if yes:lifts[side][i]=0.
    segments=[]
    for side in ("L","R"):
        run=[]
        for i,yes in enumerate(stance[side]+[False]):
            if yes:run.append(i)
            elif run:
                if len(run)>=2:segments.append((side,run))
                run=[]
    # Isolated detections are not support intervals. Keep a swinging
    # sole above the contact band until the anchored phase begins.
    covered={side:set() for side in ("L","R")}
    for side,run in segments:covered[side].update(run)
    for side in ("L","R"):
        for i in range(nframes):
            if i not in covered[side]:lifts[side][i]=max(.020,lifts[side][i])
        # Ease the swing floor from the actual support samples rather than
        # introducing a 20 mm jump at toe-off.
        lifts[side]=ramp_swing_lifts(lifts[side],
            [i in covered[side] for i in range(nframes)],a.swing_ramp_frames)
    # During a support interval, keep the sole orientation and yaw fixed.
    # Blend to and from the source orientation over four swing frames.
    # This deliberately trades heel roll for a measurable no-slip candidate;
    # it is not a claim of natural gait or a physical validation.
    rotations={side:[] for side in ("L","R")}
    desired_rows=[]
    for pose in poses:
        desired_rows.append({n:(align@pose[n][2]@reference[n][2].inverted()@align.inverted())@rest_rot[n]
                             for n in MAP})
    for side in ("L","R"):
        ft="foot."+side;forward=(rest[ft][1]-rest[ft][0]);forward.z=0.;forward.normalize()
        for desired in desired_rows:
            delta=desired[ft]@rest_rot[ft].inverted()
            moved=delta@forward;moved.z=0.
            yaw=math.atan2(forward.x*moved.y-forward.y*moved.x,forward.dot(moved))
            rotations[side].append((delta,yaw))
    locked={side:[None]*nframes for side in ("L","R")}
    transition_span=32 if a.swing_ramp_frames else 16
    for side,run in segments:
        yaw=math.atan2(sum(math.sin(rotations[side][i][1]) for i in run),
                       sum(math.cos(rotations[side][i][1]) for i in run))
        flat=Quaternion((0,0,1),yaw)
        for i in range(max(0,run[0]-transition_span),min(nframes,run[-1]+transition_span+1)):
            dist=max(run[0]-i,0,i-run[-1]);weight=support_weight(dist,a.swing_ramp_frames)
            if locked[side][i] is None or weight>locked[side][i][0]:
                locked[side][i]=(weight,flat)
    raw=[]
    for i,pose in enumerate(poses):
        desired=desired_rows[i]
        root_delta=(align@(pose["pelvis"][0]-reference["pelvis"][0]))*scale
        root_delta.y*=a.stride_scale
        feet={}
        for side in ("L","R"):
            ft="foot."+side;delta=rotations[side][i][0].copy()
            if locked[side][i]:
                weight,flat=locked[side][i];delta.make_compatible(flat)
                delta=delta.slerp(flat,weight)
                desired[ft]=delta@rest_rot[ft]
            ankle=rest[ft][0]+(align@(pose[ft][0]-reference[ft][0]))*scale
            ankle.y=rest[ft][0].y+(ankle.y-rest[ft][0].y)*a.stride_scale
            offsets=[delta@(v-rest[ft][0]) for v in sole[side]]
            feet[side]=(ankle,offsets)
        raw.append((desired,root_delta,feet))
    targets={side:[] for side in ("L","R")}
    for side in ("L","R"):
        for i,(_,_,feet) in enumerate(raw):
            ankle,offsets=feet[side];ankle=ankle.copy()
            ankle.z=-min(v.z for v in offsets)+lifts[side][i]
            targets[side].append(ankle)
    correction_weights={side:np.zeros(nframes) for side in ("L","R")}
    uncorrected={side:[v.copy() for v in targets[side]] for side in ("L","R")}
    for side,run in segments:
        mid=run[len(run)//2];offsets=raw[mid][2][side][1]
        pivot=min(range(len(offsets)),key=lambda j:offsets[j].z)
        pts=[uncorrected[side][i]+raw[i][2][side][1][pivot] for i in run]
        anchor=sum(pts,Vector())/len(pts)
        for i in range(max(0,run[0]-transition_span),min(nframes,run[-1]+transition_span+1)):
            dist=max(run[0]-i,0,i-run[-1]);weight=support_weight(dist,a.swing_ramp_frames)
            if weight<correction_weights[side][i]:continue
            off=raw[i][2][side][1][pivot];base=uncorrected[side][i]
            desired_xy=anchor-off
            targets[side][i].x=base.x*(1-weight)+desired_xy.x*weight
            targets[side][i].y=base.y*(1-weight)+desired_xy.y*weight
            correction_weights[side][i]=weight
            if i in run:
                targets[side][i].z=-min(v.z for v in raw[i][2][side][1])
    # Coupled, smooth root correction. Linearise the two leg reach
    # inequalities and solve all frames together; feet stay in world space.
    n=len(raw);eye=np.eye(n);d1=np.diff(eye,axis=0);d2=np.diff(eye,n=2,axis=0)
    smooth=eye+480.*(d1.T@d1)+30720.*(d2.T@d2)
    base=np.kron(smooth,np.eye(3));corrections=np.zeros((n,3));weight=5000.
    for iteration in range(30):
        A=base.copy();rhs=np.zeros((n,3))
        for i,(desired,root_delta,_) in enumerate(raw):
            for side in ("L","R"):
                th,sh,ft=(k+"."+side for k in ("thigh","shin","foot"))
                hip=hip_position(root_delta,desired,side)
                v=np.asarray(targets[side][i])-np.asarray(hip)-corrections[i]
                length=np.linalg.norm(v)
                limit=maximum_reach((rest[sh][0]-rest[th][0]).length,
                    (rest[ft][0]-rest[sh][0]).length,a.min_knee_flex_deg)-.001
                if length<=limit:continue
                u=v/length;sl=slice(3*i,3*i+3)
                A[sl,sl]+=weight*np.outer(u,u)
                rhs[i]+=weight*u*(length-limit+u@corrections[i])
        nxt=np.linalg.solve(A,rhs.reshape(-1)).reshape(n,3)
        if np.max(np.linalg.norm(nxt-corrections,axis=1))<1e-7:
            corrections=nxt;break
        corrections=nxt
    states=[];reach_corrections=list(np.linalg.norm(corrections,axis=1))
    leg_rows=[];state_parts=[]
    for i,(desired,root_delta,_) in enumerate(raw):
        root_delta=root_delta+Vector(corrections[i]);ankles={s:targets[s][i] for s in ("L","R")}
        reach_errors=[];legs={}
        for side in ("L","R"):
            th,sh,ft=(k+"."+side for k in ("thigh","shin","foot"))
            hip=hip_position(root_delta,desired,side);ankle=ankles[side]
            l1=(rest[sh][0]-rest[th][0]).length;l2=(rest[ft][0]-rest[sh][0]).length
            direction=ankle-hip;raw=direction.length;direction.normalize()
            dist=max(abs(l1-l2)+1e-5,min(maximum_reach(l1,l2,a.min_knee_flex_deg)-1e-5,raw))
            reach_errors.append(abs(raw-dist))
            pelvis_delta=desired["pelvis"]@rest_rot["pelvis"].inverted()
            pole=projected(pelvis_delta@rest_poles[side],direction)
            along=(l1*l1+dist*dist-l2*l2)/(2*dist)
            knee=hip+direction*along+pole*math.sqrt(max(0.,l1*l1-along*along))
            solved=hip+direction*dist
            foot_delta=desired[ft]@rest_rot[ft].inverted()
            toe=solved+foot_delta@(rest[ft][1]-rest[ft][0])
            legs[side]=(hip,knee,solved,toe)
        leg_rows.append([[list(v) for v in legs[side]] for side in ("L","R")])
        state_parts.append((desired,root_delta,ankles,max(reach_errors)))
    pole_report=None
    if a.clearance_poles:
        from forge.gait_clearance import solve
        solution=solve(np.asarray(leg_rows),margin_m=a.knee_clearance_mm/1000.)
        leg_rows=solution["poses"]
        pole_report={"states_per_frame":solution["states_per_frame"],
          "max_rotation_deg":float(np.rad2deg(np.abs(solution["angles_rad"])).max()),
          "smoothing_width":solution["smoothing_width"],
          "minimum_proxy_before_m":float(solution["clearance_before_m"].min()),
          "minimum_proxy_after_m":float(solution["clearance_after_m"].min()),
          "scope":"fixed endpoints, 120 Hz capsule proxy; not skin/cloth collision"}
    for i,(desired,root_delta,ankles,reach_error) in enumerate(state_parts):
        for si,side in enumerate(("L","R")):
            th,sh,ft=(k+"."+side for k in ("thigh","shin","foot"))
            hip,knee,solved,_=(Vector(v) for v in leg_rows[i][si])
            direction=(solved-hip).normalized()
            pole=projected(knee-hip,direction)
            normal=direction.cross(pole).normalized()
            old_axis=(rest[ft][0]-rest[th][0]).normalized()
            rest_normal=old_axis.cross(rest_poles[side]).normalized()
            desired[th]=orient_chain_bone(th,sh,knee-hip,normal,rest_normal)
            desired[sh]=orient_chain_bone(sh,ft,solved-knee,normal,rest_normal)
        states.append((desired,root_delta,ankles,reach_error))
    old={}
    for key_index,(desired,root_delta,ankles,reach_error) in enumerate(states):
        frame=1+key_index*output_fps/key_rate
        for name,parent,_,_,_ in BONES:
            pb=rig.pose.bones[name];qr=rest_rot[name]
            if parent:
                pr=rest_rot[parent]
                q=(pr.inverted()@qr).inverted()@desired[parent].inverted()@desired[name]
            else:
                q=qr.inverted()@desired[name]
                pb.location=qr.inverted()@root_delta
                pb.keyframe_insert(data_path="location",frame=frame,group=name)
            q.normalize()
            if name in old:q.make_compatible(old[name])
            old[name]=q.copy();pb.rotation_quaternion=q
            pb.keyframe_insert(data_path="rotation_quaternion",frame=frame,group=name)
    action=rig.animation_data.action;action.name="CMU 07_01 retarget candidate"
    for curve in action.fcurves:
        for key in curve.keyframe_points:key.interpolation="LINEAR"
    scene.render.fps=output_fps;scene.render.fps_base=1.;scene.frame_start=1;scene.frame_end=1+round((nframes-1)*output_fps/key_rate)
    scene.frame_set(1)
    scene["motion_source"]=pin["source"];scene["motion_source_sha256"]=pin["sha256"]
    scene["motion_credit"]=pin["credit"];scene["motion_status"]="FK candidate; contact and collisions unverified"
    # Track the camera with the subject in X/Y without changing its orientation.
    cam=scene.camera;camloc=cam.location.copy()
    for key_index,pose in enumerate(poses):
        frame=1+key_index*output_fps/key_rate
        d=(align@(pose["pelvis"][0]-reference["pelvis"][0]))*scale
        d.y*=a.stride_scale
        cam.location=camloc+Vector((d.x,d.y,0))
        cam.keyframe_insert(data_path="location",frame=frame)
    for curve in cam.animation_data.action.fcurves:
        for key in curve.keyframe_points:key.interpolation="LINEAR"
    scene.frame_set(1)
    bpy.ops.wm.save_as_mainfile(filepath=str(a.out.resolve()),compress=True)
    if any(sha(ROOT/n)!=v for n,v in implementation.items()):
        raise ValueError("implementation changed during retarget")
    report={"protocol":"forge.scan-motion-retarget/1","implementation_sha256":implementation,
      "source_scene_sha256":sha(a.scene),
      "motion_sha256":pin["sha256"],"output_sha256":sha(a.out),"source_reference_frame":ref,
      "reference_direction_error":err,"source_to_metres":scale,"frames":scene.frame_end,"fps":output_fps,"key_rate_hz":key_rate,"keyframes":nframes,
      "source_frame_step":step,"method":"source toe/heel contact; smoothly locked sole orientation and anchors; coupled root reach solve; stable two-bone IK",
      "max_pelvis_projection_m":max(reach_corrections),
      "max_root_smoothing_correction_m":float(np.linalg.norm(corrections,axis=1).max()),
      "candidate_contact_segments":len(segments),"max_ankle_reach_error_m":max(x[3] for x in states),
      "minimum_knee_flex_deg":a.min_knee_flex_deg,"swing_ramp_frames":a.swing_ramp_frames,"stride_scale":a.stride_scale,
      "knee_clearance_target_mm":a.knee_clearance_mm,
      "source_contact_threshold_m":.055,"source_contact_speed_m_s":.65,
      "stance_frames":{s:sum(stance[s]) for s in ("L","R")},
      "source_contact_floor":floor,"root_solver":"coupled screened least squares with reach constraints",
      "pole_clearance":pole_report,
      "physical":"FAIL_NOT_CAPTURED","motion_quality":"FAIL_UNVERIFIED",
      "credit":pin["credit"],"terms":pin["terms"]}
    a.report.write_text(json.dumps(report,indent=2)+"\n");print(json.dumps(report))

if __name__=="__main__":main()
