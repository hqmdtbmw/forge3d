#!/usr/bin/env python3
"""Build an opt-in clip-specific pre-skin morph approximation for core glTF.

The original source mesh and scene are never overwritten. This does not
certify arbitrary poses, exported glTF, or physical/visual quality.
"""
import argparse,hashlib,json,math,sys,time
from pathlib import Path
import bpy
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from forge.portable_morph import fit,nonnegative_modes


def sha(path):
    h=hashlib.sha256()
    with Path(path).open("rb") as f:
        for b in iter(lambda:f.read(1<<20),b""):h.update(b)
    return h.hexdigest()


def points(ob):
    ev=ob.evaluated_get(bpy.context.evaluated_depsgraph_get());m=ev.to_mesh()
    p=np.asarray([list(v.co) for v in m.vertices]);ev.to_mesh_clear()
    if not len(p) or not np.isfinite(p).all():raise ValueError("invalid evaluated geometry")
    return p


def at(scene,frame):
    n=math.floor(frame);scene.frame_set(n,subframe=frame-n);bpy.context.view_layer.update()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("scene","out","report"):p.add_argument("--"+n,type=Path,required=True)
    p.add_argument("--mesh",required=True);p.add_argument("--rank",type=int,default=12)
    p.add_argument("--step",type=float,default=1.);p.add_argument("--tolerance-mm",type=float,default=1.)
    a=p.parse_args(sys.argv[sys.argv.index("--")+1:])
    if (any(x.exists() or x.is_symlink() for x in (a.out,a.report)) or
        a.out.resolve()==a.report.resolve() or a.out.suffix!=".blend" or a.report.suffix!=".json" or
        not 0<a.step<=4 or not 0<a.tolerance_mm<=100):raise ValueError("invalid arguments")
    started=time.perf_counter()
    hashes={"scene":sha(a.scene),"implementation":sha(__file__),
            "solver":sha(ROOT/"forge/portable_morph.py")}
    bpy.ops.wm.open_mainfile(filepath=str(a.scene.resolve()))
    s=bpy.context.scene;ob=bpy.data.objects[a.mesh]
    if (ob.type!="MESH" or ob.data.shape_keys or ob.data.users!=1 or len(ob.modifiers)!=1 or
        ob.modifiers[0].type!="ARMATURE"):raise ValueError("requires unmodified single-rig mesh")
    mod=ob.modifiers[0];rig=mod.object
    if (not rig or not mod.use_deform_preserve_volume or not mod.use_vertex_groups or
        mod.use_bone_envelopes or not np.allclose(np.asarray(ob.matrix_world),np.eye(4),atol=1e-6) or
        not np.allclose(np.asarray(rig.matrix_world),np.eye(4),atol=1e-6)):
        raise ValueError("requires identity-space DQ rig without envelopes")
    rest=np.asarray([list(v.co) for v in ob.data.vertices]);n=len(rest)
    names=[b.name for b in rig.data.bones if b.use_deform];index={n:i for i,n in enumerate(names)}
    w=np.zeros((n,len(names)))
    for v in ob.data.vertices:
        for g in v.groups:
            name=ob.vertex_groups[g.group].name
            if name in index:w[v.index,index[name]]+=g.weight
    if np.any(w.sum(axis=1)<1e-8):raise ValueError("unweighted vertex")
    w/=w.sum(axis=1,keepdims=True)
    count=(s.frame_end-s.frame_start)/a.step
    if not 1<=round(count)<=144 or abs(count-round(count))>1e-8:
        raise ValueError("invalid sample grid")
    frames=[s.frame_start+i*a.step for i in range(round(count)+1)]
    if not 1<=a.rank<=min(32,len(frames)) or n*len(frames)>2_000_000:
        raise ValueError("rank or sample budget exceeded")
    # Capture the source DQ target and actual Blender LBS baseline before edits.
    maps=[];source=[];linear=[];map_error=0.
    for f in frames:
        at(s,f);mod.use_deform_preserve_volume=True;bpy.context.view_layer.update()
        source.append(points(ob))
        mat=np.asarray([np.asarray(rig.pose.bones[name].matrix @
             rig.data.bones[name].matrix_local.inverted()) for name in names])
        transform=np.einsum("nj,jab->nab",w,mat)
        maps.append(transform[:,:3,:3].copy())
        predicted=np.einsum("nij,nj->ni",transform[:,:3,:3],rest)+transform[:,:3,3]
        mod.use_deform_preserve_volume=False;bpy.context.view_layer.update()
        actual=points(ob);linear.append(actual)
        map_error=max(map_error,float(np.linalg.norm(predicted-actual,axis=1).max()))
    if map_error>1e-4:raise ValueError("linear map does not match Blender: "+str(map_error))
    maps=np.asarray(maps);source=np.asarray(source);linear=np.asarray(linear)
    basis,weights,stats=fit(maps,source,linear,rank=a.rank)
    basis,weights,offset=nonnegative_modes(basis,weights)
    mod.use_deform_preserve_volume=False
    ob.shape_key_add(name="Basis")
    keys=[]
    for k in range(a.rank):
        key=ob.shape_key_add(name="FORGE portable residual %02d"%k)
        key.slider_min=0.;key.slider_max=1.
        for v,co,d in zip(key.data,rest,basis[k]):v.co=co+d
        keys.append(key)
    constant=ob.shape_key_add(name="FORGE portable constant")
    for v,co,d in zip(constant.data,rest,offset):v.co=co+d
    constant.value=1.
    constant.keyframe_insert(data_path="value",frame=frames[0])
    constant.keyframe_insert(data_path="value",frame=frames[-1])
    for k,key in enumerate(keys):
        for f,value in zip(frames,weights[:,k]):
            key.value=float(value);key.keyframe_insert(data_path="value",frame=f)
    for curve in ob.data.shape_keys.animation_data.action.fcurves:
        for point in curve.keyframe_points:point.interpolation="LINEAR"
    rows=[]
    for f,target in zip(frames,source):
        at(s,f);delta=np.linalg.norm(points(ob)-target,axis=1)
        rows.append({"frame":f,"p95_m":float(np.quantile(delta,.95)),"max_m":float(delta.max())})
    passed=all(r["max_m"]<=a.tolerance_mm/1000 for r in rows)
    ob["forge_portable_morph_status"]="sampled candidate; independent GLB and holdout required"
    at(s,frames[0])
    if hashes!={"scene":sha(a.scene),"implementation":sha(__file__),"solver":sha(ROOT/"forge/portable_morph.py")}:
        raise ValueError("source or implementation changed")
    bpy.ops.wm.save_as_mainfile(filepath=str(a.out.resolve()),compress=True)
    report={"protocol":"forge.portable-morph-candidate/1","input_sha256":hashes,"output_sha256":sha(a.out),
      "mesh":a.mesh,"vertices":n,"rank":a.rank,"morph_targets":a.rank+1,
      "weight_encoding":"nonnegative-affine-plus-constant","frames":frames,"map_parity_max_m":map_error,
      "fit":stats,"blender_sampled":rows,"sampled_gate":"PASS" if passed else "FAIL",
      "wall_ms":(time.perf_counter()-started)*1000,"model_calls":0,
      "export_parity":"UNVERIFIED","holdout":"UNVERIFIED","physical":"FAIL_NOT_CAPTURED",
      "realism":"FAIL_UNVERIFIED","scope":"Clip-specific morph residuals, not a general DQ implementation."}
    a.report.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print("PORTABLE_MORPH",report["sampled_gate"],json.dumps(stats),flush=True)
    return 0 if passed else 2

if __name__=="__main__":sys.exit(main())
