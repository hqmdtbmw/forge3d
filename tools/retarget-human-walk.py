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
    a=p.parse_args(sys.argv[sys.argv.index("--")+1:])
    if a.out.exists() or a.report.exists():raise ValueError("fresh output paths required")
    pin=json.loads(a.pins.read_text())
    if sha(a.motion)!=pin["sha256"]:raise ValueError("motion digest mismatch")
    bpy.ops.wm.open_mainfile(filepath=str(a.scene.resolve()))
    scene=bpy.context.scene;rig=bpy.data.objects["HumanRig"]
    bpy.ops.import_anim.bvh(filepath=str(a.motion),global_scale=1.,frame_start=1,
                            use_fps_scale=False,update_scene_fps=False)
    source=bpy.context.object
    if source==rig or source.type!="ARMATURE":raise ValueError("BVH import failed")
    if any(n not in source.pose.bones for n in MAP.values()):raise ValueError("missing source joint")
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
                for n,s in MAP.items()}
    # 1.2 seconds at 30 fps, four 120-Hz source samples per output frame.
    nframes=37;step=4;span=(nframes-1)*step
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
    source_floor=min(min(p["foot."+side][0].z,p["foot."+side][1].z)
                     for p in poses for side in ("L","R"))
    poles={}
    def projected(v,axis):
        q=v-axis*v.dot(axis)
        if q.length<1e-7:raise ValueError("degenerate knee plane")
        return q.normalized()
    for side in ("L","R"):
        th,sh,ft=(k+"."+side for k in ("thigh","shin","foot"))
        src_axis=(align@(reference[ft][0]-reference[th][0])).normalized()
        src_pole=projected(align@(reference[sh][0]-reference[th][0]),src_axis)
        dst_axis=(rest[ft][0]-rest[th][0]).normalized()
        dst_pole=projected(rest[sh][0]-rest[th][0],dst_axis)
        swing=src_axis.rotation_difference(dst_axis)
        moved=projected(swing@src_pole,dst_axis)
        angle=math.atan2(dst_axis.dot(moved.cross(dst_pole)),moved.dot(dst_pole))
        poles[side]=Quaternion(dst_axis,angle)@swing
    def hip_position(root_delta,desired,side):
        phead=rest["pelvis"][0]+root_delta
        return phead+desired["pelvis"]@(rest_rot["pelvis"].inverted()@
                   (rest["thigh."+side][0]-rest["pelvis"][0]))
    # Retarget FK first. Estimate contact anchors jointly over each stance
    # interval, then solve a smooth root correction before the leg IK pass.
    initial=[];source_stance={s:[] for s in ("L","R")}
    for i,pose in enumerate(poses):
        desired={n:(align@pose[n][2]@reference[n][2].inverted()@align.inverted())@rest_rot[n]
                 for n in MAP}
        root_delta=(align@(pose["pelvis"][0]-reference["pelvis"][0]))*scale
        feet={}
        for side in ("L","R"):
            th,sh,ft=(k+"."+side for k in ("thigh","shin","foot"))
            hip=hip_position(root_delta,desired,side)
            knee=hip+desired[th]@(rest_rot[th].inverted()@(rest[sh][0]-rest[th][0]))
            ankle=knee+desired[sh]@(rest_rot[sh].inverted()@(rest[ft][0]-rest[sh][0]))
            delta=desired[ft]@rest_rot[ft].inverted()
            offsets=[delta@(v-rest[ft][0]) for v in sole[side]]
            elevation=max(0.,(min(pose[ft][0].z,pose[ft][1].z)-source_floor)*scale)
            endpoint=min((0,1),key=lambda j:pose[ft][j].z)
            neighbour=i-1 if i else 1
            speed=(pose[ft][endpoint]-poses[neighbour][ft][endpoint]).length*scale*30.
            source_stance[side].append(elevation<=.04 and speed<=.35)
            feet[side]=(ankle,offsets,elevation)
        initial.append((desired,root_delta,feet))
    segments=[]
    for side in ("L","R"):
        run=[]
        for i,yes in enumerate(source_stance[side]+[False]):
            if yes:run.append(i)
            elif run:
                if len(run)>=2:
                    mid=run[len(run)//2];ankle,offsets,_=initial[mid][2][side]
                    pivot=min(range(len(offsets)),key=lambda j:offsets[j].z)
                    segments.append((side,run,pivot))
                run=[]
    n=len(initial);eye=np.eye(n);d1=np.diff(eye,axis=0);d2=np.diff(eye,n=2,axis=0)
    base=eye+40.*(d1.T@d1)+180.*(d2.T@d2)
    xy=base.copy();z=base.copy();rhs=np.zeros((n,3));weight=100.
    for side,run,pivot in segments:
        m=len(run);center=np.eye(m)-np.ones((m,m))/m
        pts=np.asarray([list(initial[i][2][side][0]+initial[i][2][side][1][pivot]) for i in run])
        xy[np.ix_(run,run)]+=weight*center
        rhs[run,:2]-=weight*(center@pts[:,:2])
        for i,pt in zip(run,pts):
            z[i,i]+=weight;rhs[i,2]-=weight*pt[2]
    corrections=np.column_stack((np.linalg.solve(xy,rhs[:,:2]),np.linalg.solve(z,rhs[:,2])))
    anchors={}
    for side,run,pivot in segments:
        pts=[initial[i][2][side][0]+initial[i][2][side][1][pivot]+Vector(corrections[i]) for i in run]
        anchor=sum(pts,Vector())/len(pts);anchor.z=0.
        for i in run:anchors[(side,i)]=(pivot,anchor)
    states=[];reach_corrections=[]
    for i,(desired,root_delta,feet) in enumerate(initial):
        correction=Vector(corrections[i]);root_delta=root_delta+correction;ankles={}
        for side in ("L","R"):
            ankle,offsets,elevation=feet[side];ankle=ankle+correction
            if (side,i) in anchors:
                pivot,anchor=anchors[(side,i)];ankle=anchor-offsets[pivot]
            # Keep the lowest sampled sole point above the plane. A rotating
            # foot can switch contact points; this is still only a proxy.
            ankle.z=max(ankle.z,-min(v.z for v in offsets)+elevation)
            ankles[side]=ankle
        original_delta=root_delta.copy()
        for _ in range(8):
            adjust=[]
            for side in ("L","R"):
                th,sh,ft=(k+"."+side for k in ("thigh","shin","foot"))
                hip=hip_position(root_delta,desired,side);ankle=ankles[side]
                limit=(rest[sh][0]-rest[th][0]).length+(rest[ft][0]-rest[sh][0]).length-.001
                v=ankle-hip;distance=v.length
                if distance>limit:adjust.append(v*(1.-limit/distance))
            if not adjust:break
            root_delta+=sum(adjust,Vector())/len(adjust)
        reach_corrections.append((root_delta-original_delta).length)
        reach_errors=[]
        for side in ("L","R"):
            th,sh,ft=(k+"."+side for k in ("thigh","shin","foot"))
            hip=hip_position(root_delta,desired,side);ankle=ankles[side]
            l1=(rest[sh][0]-rest[th][0]).length;l2=(rest[ft][0]-rest[sh][0]).length
            direction=ankle-hip;raw=direction.length;direction.normalize()
            dist=max(abs(l1-l2)+1e-5,min(l1+l2-1e-5,raw))
            reach_errors.append(abs(raw-dist))
            pole=projected(poles[side]@(align@(poses[i][sh][0]-poses[i][th][0])),direction)
            along=(l1*l1+dist*dist-l2*l2)/(2*dist)
            knee=hip+direction*along+pole*math.sqrt(max(0.,l1*l1-along*along))
            solved=hip+direction*dist
            for bone,axis in ((th,knee-hip),(sh,solved-knee)):
                current=desired[bone]@(rest_rot[bone].inverted()@(rest[sh if bone==th else ft][0]-rest[bone][0]))
                desired[bone]=current.rotation_difference(axis)@desired[bone]
        states.append((desired,root_delta,ankles,max(reach_errors)))
    old={}
    for frame,(desired,root_delta,ankles,reach_error) in enumerate(states,1):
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
    scene.render.fps=30;scene.render.fps_base=1.;scene.frame_start=1;scene.frame_end=nframes
    scene.frame_set(1)
    scene["motion_source"]=pin["source"];scene["motion_source_sha256"]=pin["sha256"]
    scene["motion_credit"]=pin["credit"];scene["motion_status"]="FK candidate; contact and collisions unverified"
    # Track the camera with the subject in X/Y without changing its orientation.
    cam=scene.camera;camloc=cam.location.copy()
    for frame,pose in enumerate(poses,1):
        d=(align@(pose["pelvis"][0]-reference["pelvis"][0]))*scale
        cam.location=camloc+Vector((d.x,d.y,0))
        cam.keyframe_insert(data_path="location",frame=frame)
    for curve in cam.animation_data.action.fcurves:
        for key in curve.keyframe_points:key.interpolation="LINEAR"
    scene.frame_set(1)
    bpy.ops.wm.save_as_mainfile(filepath=str(a.out.resolve()),compress=True)
    report={"protocol":"forge.scan-motion-retarget/1","source_scene_sha256":sha(a.scene),
      "motion_sha256":pin["sha256"],"output_sha256":sha(a.out),"source_reference_frame":ref,
      "reference_direction_error":err,"source_to_metres":scale,"frames":nframes,"fps":30,
      "source_frame_step":step,"method":"source-relative rotations; smooth least-squares root; two-bone IK; candidate sole anchors",
      "max_pelvis_projection_m":max(reach_corrections),
      "max_root_smoothing_correction_m":float(np.linalg.norm(corrections,axis=1).max()),
      "candidate_contact_segments":len(segments),"max_ankle_reach_error_m":max(x[3] for x in states),
      "source_contact_threshold_m":.04,"source_contact_speed_m_s":.35,
      "physical":"FAIL_NOT_CAPTURED","motion_quality":"FAIL_UNVERIFIED",
      "credit":pin["credit"],"terms":pin["terms"]}
    a.report.write_text(json.dumps(report,indent=2)+"\n");print(json.dumps(report))

if __name__=="__main__":main()
