#!/usr/bin/env python3
"""Roll back new sampled body intersections in a fitted garment candidate."""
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
from forge.skin_contact_guard import positions,guard

PARTS=("jacket","trousers")


def sha(p):
    h=hashlib.sha256()
    with Path(p).open("rb") as f:
        for b in iter(lambda:f.read(1<<20),b""):h.update(b)
    return h.hexdigest()


def dense(ob,names):
    index={n:i for i,n in enumerate(names)}
    w=np.zeros((len(ob.data.vertices),len(names)))
    for v in ob.data.vertices:
        for g in v.groups:
            name=ob.vertex_groups[g.group].name
            if name in index:w[v.index,index[name]]+=g.weight
    return w


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("baseline","candidate","fit-report","out","report"):p.add_argument("--"+n,type=Path,required=True)
    p.add_argument("--frames",default="1,2,5,8,10,11,14,17,19,20,23,26,28,29,32,35,37")
    a=p.parse_args(sys.argv[sys.argv.index("--")+1:])
    if (a.out.exists() or a.report.exists() or a.out.is_symlink() or a.report.is_symlink() or
        a.out.resolve()==a.report.resolve() or a.out.suffix.lower()!=".blend" or
        a.report.suffix.lower()!=".json"):raise ValueError("distinct fresh outputs required")
    fit_report=json.loads(a.fit_report.read_text())
    if (fit_report.get("protocol")!="forge.pose-skin-fit/1" or
        fit_report["source_sha256"]!=sha(a.baseline) or fit_report["output_sha256"]!=sha(a.candidate)):
        raise ValueError("fit report does not bind the two scenes")
    frames=[int(x) for x in a.frames.split(",")]
    if not frames or len(frames)!=len(set(frames)) or not set(fit_report["frames"]).issubset(frames):
        raise ValueError("distinct guard frames must include all fit frames")
    bpy.ops.wm.open_mainfile(filepath=str(a.candidate.resolve()))
    rig=bpy.data.objects["HumanRig"];names=[b.name for b in rig.data.bones]
    candidate={part:dense(bpy.data.objects["Human_"+part],names) for part in PARTS}
    bpy.ops.wm.open_mainfile(filepath=str(a.baseline.resolve()))
    scene=bpy.context.scene;rig=bpy.data.objects["HumanRig"]
    if names!=[b.name for b in rig.data.bones] or any(f<scene.frame_start or f>scene.frame_end for f in frames):
        raise ValueError("rig or frame mismatch")
    inputs={}
    for part in PARTS:
        ob=bpy.data.objects["Human_"+part];m=ob.data
        points=np.asarray([list(v.co) for v in m.vertices])
        faces=[tuple(p.vertices) for p in m.polygons]
        edges=np.asarray([tuple(e.vertices) for e in m.edges],int)
        w=dense(ob,names);ids=np.argsort(-w,axis=1,kind="stable")[:,:4]
        w0=np.take_along_axis(w,ids,axis=1);w0/=w0.sum(axis=1,keepdims=True)
        cw=np.take_along_axis(candidate[part],ids,axis=1)
        if cw.shape!=w0.shape or not np.allclose(cw.sum(axis=1),1.,atol=1e-5):
            raise ValueError("candidate changed bone support")
        cw/=cw.sum(axis=1,keepdims=True)
        inputs[part]=(points,faces,edges,ids,w0,cw)
    body=bpy.data.objects["Human_inferred_body"];probe=body.copy();probe.animation_data_clear()
    scene.collection.objects.link(probe)
    for mod in list(probe.modifiers):
        if mod.type=="MASK":probe.modifiers.remove(mod)
    probe.hide_render=True
    rotations=[];translations=[];trees=[];actual={p:[] for p in PARTS}
    for f in frames:
        scene.frame_set(f);bpy.context.view_layer.update()
        mats=[rig.pose.bones[n].matrix@rig.data.bones[n].matrix_local.inverted() for n in names]
        rotations.append([list(m.to_quaternion()) for m in mats]);translations.append([list(m.translation) for m in mats])
        dg=bpy.context.evaluated_depsgraph_get();ev=probe.evaluated_get(dg);m=ev.to_mesh()
        m.calc_loop_triangles()
        trees.append(BVHTree.FromPolygons([list(ev.matrix_world@v.co) for v in m.vertices],
                     [tuple(t.vertices) for t in m.loop_triangles],all_triangles=True));ev.to_mesh_clear()
        for part in PARTS:
            ev=bpy.data.objects["Human_"+part].evaluated_get(dg);m=ev.to_mesh()
            actual[part].append(np.asarray([list(ev.matrix_world@v.co) for v in m.vertices]))
            ev.to_mesh_clear()
    bpy.data.objects.remove(probe,do_unlink=True)
    rot=np.asarray(rotations);tr=np.asarray(translations);reports={};outputs={}
    for part,(p,faces,edges,ids,w0,cw) in inputs.items():
        baseline=positions(p,ids,w0,rot,tr)
        parity=float(np.linalg.norm(baseline-np.asarray(actual[part]),axis=-1).max())
        if parity>1e-4:raise ValueError("Blender parity failed: "+part)
        original_pairs=[set(BVHTree.FromPolygons(x.tolist(),faces).overlap(tree))
                        for x,tree in zip(baseline,trees)]
        cap=float(fit_report["parts"][part]["max_pose_delta_budget_m"])
        rest=np.linalg.norm(p[edges[:,0]]-p[edges[:,1]],axis=1);valid=rest>.0003
        measured_edges=edges[valid];rest=rest[valid]
        ea,eb=measured_edges.T
        baseline_ratio=np.linalg.norm(baseline[:,ea]-baseline[:,eb],axis=-1)/rest[None,:]
        baseline_p99=np.quantile(baseline_ratio,.99,axis=1)
        face_array=np.asarray(faces,int) if len({len(f) for f in faces})==1 else None
        def bad_faces(w):
            posed=positions(p,ids,w,rot,tr);bad=set()
            for x,old,tree in zip(posed,original_pairs,trees):
                pairs=BVHTree.FromPolygons(x.tolist(),faces).overlap(tree)
                bad.update(i for i,j in pairs if (i,j) not in old)
            # Also reject a vertex whose displacement exceeds the fit budget
            # on a guard pose, not just the training poses.
            moved=np.linalg.norm(posed-baseline,axis=-1).max(axis=0)>cap+1e-8
            # Localise a p99 strain regression to the edges that newly exceed
            # the original tail threshold. Recheck after restoring neighbours.
            ratio=np.linalg.norm(posed[:,ea]-posed[:,eb],axis=-1)/rest[None,:]
            strain_bad=np.quantile(ratio,.99,axis=1)>baseline_p99+1e-6
            if np.any(strain_bad):
                offending=(ratio>baseline_ratio+1e-6)&(ratio>baseline_p99[:,None])
                offending &= strain_bad[:,None]
                moved[measured_edges[np.any(offending,axis=0)].ravel()]=True
            if np.any(moved):
                if face_array is not None:
                    bad.update(np.flatnonzero(np.any(moved[face_array],axis=1)).tolist())
                else:
                    bad.update(i for i,face in enumerate(faces) if np.any(moved[list(face)]))
            return bad
        fitted,stats=guard(cw,w0,faces,bad_faces)
        def p99(x):return np.quantile(np.linalg.norm(x[:,ea]-x[:,eb],axis=-1)/rest[None,:],.99,axis=1)
        after=positions(p,ids,fitted,rot,tr);before99=p99(baseline);after99=p99(after)
        strain_rollback=bool(np.any(after99>before99+1e-6))
        if strain_rollback:fitted=w0.copy();after=baseline;after99=before99.copy()
        reports[part]={**stats,"blender_parity_max_m":parity,"strain_rollback":strain_rollback,
          "p99_before_by_frame":before99.tolist(),"p99_after_by_frame":after99.tolist(),
          "max_position_delta_m":float(np.linalg.norm(after-baseline,axis=-1).max())}
        outputs[part]=fitted
    for part,w in outputs.items():
        ob=bpy.data.objects["Human_"+part];ids=inputs[part][3]
        for group in ob.vertex_groups:
            if group.name in names:group.remove(list(range(len(w))))
        groups=[ob.vertex_groups.get(n) or ob.vertex_groups.new(name=n) for n in names]
        for i,(bones,weights) in enumerate(zip(ids,w)):
            for bone,weight in zip(bones,weights):
                if weight>1e-7:groups[int(bone)].add([i],float(weight),"REPLACE")
    bpy.ops.wm.save_as_mainfile(filepath=str(a.out.resolve()),compress=True)
    report={"protocol":"forge.skin-contact-guard/1","baseline_sha256":sha(a.baseline),
      "fit_sha256":sha(a.candidate),"fit_report_sha256":sha(a.fit_report),
      "output_sha256":sha(a.out),"frames":frames,"parts":reports,
      "implementation_sha256":{str(f.relative_to(ROOT)):sha(f) for f in
          (Path(__file__).resolve(),ROOT/"forge/skin_contact_guard.py",ROOT/"forge/pose_skin_fit.py")},
      "status":"CANDIDATE_REQUIRES_INDEPENDENT_AUDIT","physical":"FAIL_NOT_CAPTURED",
      "realism":"FAIL_UNVERIFIED","continuous_collision":"FAIL_NOT_TESTED"}
    a.report.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print("SKIN_CONTACT_GUARD",json.dumps(report),flush=True)


if __name__=="__main__":main()
