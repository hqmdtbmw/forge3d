#!/usr/bin/env python3
"""Independently compare a Blender morph candidate to its unmodified DQ source."""
import argparse,hashlib,json,math,sys
from pathlib import Path
import bpy,numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from forge.pose_parity import distances,passes

def sha(path):
    h=hashlib.sha256()
    with Path(path).open("rb") as f:
        for b in iter(lambda:f.read(1<<20),b""):h.update(b)
    return h.hexdigest()

def collect(path,name,frames):
    bpy.ops.wm.open_mainfile(filepath=str(path.resolve()))
    s=bpy.context.scene;ob=bpy.data.objects[name]
    if ob.type!="MESH" or "source_vertex_id" not in ob.data.attributes:raise ValueError("source IDs required")
    ids=np.asarray([v.value for v in ob.data.attributes["source_vertex_id"].data],int)
    if len(set(map(int,ids)))!=len(ids):raise ValueError("duplicate source IDs")
    order=np.argsort(ids);ids=ids[order]
    rest=np.asarray([list(ob.matrix_world@v.co) for v in ob.data.vertices])[order]
    out=[]
    for f in frames:
        n=math.floor(f);s.frame_set(n,subframe=f-n);bpy.context.view_layer.update()
        ev=ob.evaluated_get(bpy.context.evaluated_depsgraph_get());m=ev.to_mesh()
        x=np.asarray([list(ev.matrix_world@v.co) for v in m.vertices]);ev.to_mesh_clear()
        if len(x)!=len(ids):raise ValueError("evaluated topology changed")
        out.append(x[order])
    return ids,rest,out,(s.frame_start,s.frame_end,s.render.fps,s.render.fps_base)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("source","candidate","out"):p.add_argument("--"+n,type=Path,required=True)
    p.add_argument("--mesh",required=True);p.add_argument("--sample-step",type=float,default=.25)
    p.add_argument("--train-step",type=float,default=1.);p.add_argument("--tolerance-mm",type=float,default=1.)
    a=p.parse_args(sys.argv[sys.argv.index("--")+1:])
    if a.out.exists() or a.out.is_symlink() or not 0<a.sample_step<=a.train_step<=4 or not 0<a.tolerance_mm<=100:
        raise ValueError("invalid audit arguments")
    hashes={n:sha(getattr(a,n)) for n in ("source","candidate")}
    bpy.ops.wm.open_mainfile(filepath=str(a.source.resolve()));s=bpy.context.scene
    count=(s.frame_end-s.frame_start)/a.sample_step
    if not 1<=round(count)<=1000 or abs(count-round(count))>1e-8:raise ValueError("invalid sample grid")
    frames=[s.frame_start+i*a.sample_step for i in range(round(count)+1)]
    if len(bpy.data.objects[a.mesh].data.vertices)*len(frames)>8_000_000:raise ValueError("audit budget exceeded")
    ids,rest,src,grid=collect(a.source,a.mesh,frames)
    ids2,rest2,cand,grid2=collect(a.candidate,a.mesh,frames)
    if grid!=grid2 or not np.array_equal(ids,ids2) or np.max(np.abs(rest-rest2))>1e-6:
        raise ValueError("source identity, rest geometry or time grid changed")
    rows=[]
    for f,x,y in zip(frames,src,cand):
        train=abs((f-frames[0])/a.train_step-round((f-frames[0])/a.train_step))<1e-8
        rows.append({"frame":f,"cohort":"train" if train else "holdout",**distances(x,y)})
    train=[r for r in rows if r["cohort"]=="train"];hold=[r for r in rows if r["cohort"]=="holdout"]
    if not train or not hold:raise ValueError("both training and independent holdout samples required")
    tol=a.tolerance_mm/1000.;tp=passes(train,tol,0);hp=passes(hold,tol,0)
    if hashes!={n:sha(getattr(a,n)) for n in hashes}:raise ValueError("input changed")
    report={"protocol":"forge.morph-sample-audit/1","input_sha256":hashes,"mesh":a.mesh,
      "vertices":len(ids),"sample_step":a.sample_step,"train_step":a.train_step,"tolerance_m":tol,
      "train_gate":"PASS" if tp else "FAIL","holdout_gate":"PASS" if hp else "FAIL",
      "rows":rows,"physical":"FAIL_NOT_CAPTURED","realism":"FAIL_UNVERIFIED",
      "scope":"Sampled Blender scene parity only, not exported GLB or continuous-time proof."}
    a.out.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print("MORPH_SAMPLE_AUDIT",report["train_gate"],report["holdout_gate"],flush=True)
    return 0 if tp and hp else 2

if __name__=="__main__":sys.exit(main())
