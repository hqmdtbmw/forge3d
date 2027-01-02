#!/usr/bin/env python3
"""Fit a new editable scene's garment weights to sampled poses and body contacts.

Run inside Blender with --disable-autoexec. The source scene is never saved
over. This generates a candidate, not a physical or realism pass.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import numpy as np
import bpy
from mathutils.bvhtree import BVHTree

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from forge.pose_skin_fit import dual_quaternion_skin,fit


def sha(path):
    h=hashlib.sha256()
    with Path(path).open("rb") as f:
        for block in iter(lambda:f.read(1<<20),b""):h.update(block)
    return h.hexdigest()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("scene","out","report"):parser.add_argument("--"+name,type=Path,required=True)
    parser.add_argument("--frames",default="1,10,19,28,37")
    parser.add_argument("--steps",type=int,default=32)
    parser.add_argument("--max-pose-delta-mm",type=float,default=8.)
    args=parser.parse_args(sys.argv[sys.argv.index("--")+1:])
    if (args.out.exists() or args.report.exists() or args.out.is_symlink() or args.report.is_symlink() or
        args.out.resolve()==args.report.resolve() or args.out.suffix.lower()!=".blend" or
        args.report.suffix.lower()!=".json"):
        raise ValueError("distinct fresh .blend and .json outputs required")
    frames=[int(x) for x in args.frames.split(",")]
    if len(set(frames))!=len(frames) or not 2<=len(frames)<=16 or not 1<=args.steps<=64:
        raise ValueError("2–16 distinct poses and 1–64 steps required")
    implementation=(Path(__file__).resolve(),ROOT/"forge/pose_skin_fit.py")
    implementation_hashes={str(p.relative_to(ROOT)):sha(p) for p in implementation}
    source_hash=sha(args.scene)
    bpy.ops.wm.open_mainfile(filepath=str(args.scene.resolve()))
    scene=bpy.context.scene;rig=bpy.data.objects["HumanRig"]
    if any(f<scene.frame_start or f>scene.frame_end for f in frames):
        raise ValueError("pose outside scene range")
    names=[b.name for b in rig.data.bones];index={n:i for i,n in enumerate(names)}
    objects={p:bpy.data.objects["Human_"+p] for p in ("jacket","trousers")}
    scene.frame_set(frames[0]);bpy.context.view_layer.update()
    if not np.allclose(np.asarray(rig.matrix_world),np.eye(4),atol=1e-6):
        raise ValueError("identity rig transform required")
    shared={}
    for ob in scene.objects:
        if ob.type!="MESH" or "source_vertex_id" not in ob.data.attributes:continue
        for item in ob.data.attributes["source_vertex_id"].data:
            shared[item.value]=shared.get(item.value,0)+1
    inputs={}
    for part,ob in objects.items():
        if not np.allclose(np.asarray(ob.matrix_world),np.eye(4),atol=1e-6):
            raise ValueError("identity garment transform required")
        if (len(ob.modifiers)!=1 or ob.modifiers[0].type!="ARMATURE" or
            ob.modifiers[0].object!=rig or not ob.modifiers[0].use_deform_preserve_volume):
            raise ValueError("single preserve-volume rig modifier required")
        mesh=ob.data;p=np.asarray([list(v.co) for v in mesh.vertices])
        edges=np.asarray([list(e.vertices) for e in mesh.edges],int)
        src=np.asarray([v.value for v in mesh.attributes["source_vertex_id"].data])
        dense=np.zeros((len(p),len(names)))
        for v in mesh.vertices:
            for g in v.groups:
                name=ob.vertex_groups[g.group].name
                if name in index:dense[v.index,index[name]]+=g.weight
        if np.any(dense.sum(axis=1)<1e-6):raise ValueError("unweighted vertex")
        ids=np.argsort(-dense,axis=1,kind="stable")[:,:4]
        w=np.take_along_axis(dense,ids,axis=1)
        if np.max(dense.sum(axis=1)-w.sum(axis=1))>1e-5:
            raise ValueError("more than four bone influences")
        w/=w.sum(axis=1,keepdims=True)
        inputs[part]=(p,edges,ids,w,np.array([shared[int(i)]>1 for i in src]))
    body=bpy.data.objects["Human_inferred_body"];probe=body.copy()
    probe.animation_data_clear();scene.collection.objects.link(probe)
    for mod in list(probe.modifiers):
        if mod.type=="MASK":probe.modifiers.remove(mod)
    probe.hide_render=True
    rotations=[];translations=[];actual={p:[] for p in objects}
    normals={p:[] for p in objects};signed={p:[] for p in objects}
    for f in frames:
        scene.frame_set(f);bpy.context.view_layer.update()
        mats=[rig.pose.bones[n].matrix@rig.data.bones[n].matrix_local.inverted() for n in names]
        rotations.append([list(m.to_quaternion()) for m in mats])
        translations.append([list(m.translation) for m in mats])
        dg=bpy.context.evaluated_depsgraph_get();ev=probe.evaluated_get(dg);mesh=ev.to_mesh()
        mesh.calc_loop_triangles()
        tree=BVHTree.FromPolygons([list(ev.matrix_world@v.co) for v in mesh.vertices],
                                 [list(t.vertices) for t in mesh.loop_triangles],all_triangles=True)
        ev.to_mesh_clear()
        for part,ob in objects.items():
            ev=ob.evaluated_get(dg);mesh=ev.to_mesh()
            if len(mesh.vertices)!=len(inputs[part][0]):raise ValueError("topology changed")
            xyz=[];normal=[];distance=[]
            for v in mesh.vertices:
                p=ev.matrix_world@v.co;xyz.append(list(p))
                hit,n,_,dist=tree.find_nearest(p,.04)
                normal.append(list(n) if hit is not None else [0.,0.,0.])
                distance.append((p-hit).dot(n) if hit is not None else float("inf"))
            ev.to_mesh_clear()
            actual[part].append(xyz);normals[part].append(normal);signed[part].append(distance)
    bpy.data.objects.remove(probe,do_unlink=True)
    rotations=np.asarray(rotations);translations=np.asarray(translations)
    results={};reports={}
    for part,(p,e,ids,w,pinned) in inputs.items():
        pred,_=dual_quaternion_skin(p,ids,w,rotations,translations)
        parity=float(np.linalg.norm(pred-np.asarray(actual[part]),axis=-1).max())
        if parity>1e-4:raise ValueError("Blender DQ parity failed: "+part+" "+str(parity))
        fitted,stats=fit(p,e,ids,w,rotations,translations,normals[part],signed[part],pinned,
                         steps=args.steps,max_pose_delta_m=args.max_pose_delta_mm/1000.)
        reports[part]={"blender_parity_max_m":parity,"pinned_vertices":int(pinned.sum()),**stats}
        results[part]=fitted
    for part,ob in objects.items():
        _,_,ids,_,_=inputs[part];w=results[part]
        # Keep unrelated vertex groups. Replace only the rig's influences.
        for group in ob.vertex_groups:
            if group.name in index:group.remove(list(range(len(w))))
        groups=[ob.vertex_groups.get(n) or ob.vertex_groups.new(name=n) for n in names]
        for i,(bones,weights) in enumerate(zip(ids,w)):
            for bone,weight in zip(bones,weights):
                if weight>1e-7:groups[int(bone)].add([i],float(weight),"REPLACE")
        ob["pose_skin_fit"]="candidate; independent collision and holdout audit required"
    scene.frame_set(frames[0])
    if sha(args.scene)!=source_hash:raise ValueError("source changed during fit")
    if any(sha(p)!=implementation_hashes[str(p.relative_to(ROOT))] for p in implementation):
        raise ValueError("implementation changed during fit")
    bpy.ops.wm.save_as_mainfile(filepath=str(args.out.resolve()),compress=True)
    report={"protocol":"forge.pose-skin-fit/1","source_sha256":source_hash,
            "output_sha256":sha(args.out),"frames":frames,"parts":reports,
            "implementation_sha256":implementation_hashes,
            "physical":"FAIL_NOT_CAPTURED","realism":"FAIL_UNVERIFIED",
            "continuous_collision":"FAIL_NOT_TESTED","status":"CANDIDATE_NOT_CERTIFIED"}
    args.report.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print("POSE_SKIN_FIT",json.dumps(report),flush=True)


if __name__=="__main__":main()
