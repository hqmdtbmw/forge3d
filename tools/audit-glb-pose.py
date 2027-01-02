#!/usr/bin/env python3
"""Compare an imported GLB's actual poses with a source Blender mesh.

The standard linear-skinning result controls the exit code. A Blender-only
dual-quaternion diagnostic must never be mistaken for portable glTF parity.
"""
import argparse,hashlib,json,math,sys
from pathlib import Path
import bpy
import numpy as np
from mathutils.kdtree import KDTree
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from forge.pose_parity import distances,passes


def sha(path):
    h=hashlib.sha256()
    with Path(path).open("rb") as f:
        for b in iter(lambda:f.read(1<<20),b""):h.update(b)
    return h.hexdigest()


def points(ob):
    ev=ob.evaluated_get(bpy.context.evaluated_depsgraph_get());m=ev.to_mesh()
    p=np.asarray([list(ev.matrix_world@v.co) for v in m.vertices]);ev.to_mesh_clear()
    if not len(p) or not np.isfinite(p).all():raise ValueError("invalid evaluated mesh")
    return p


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("scene","glb","out"):p.add_argument("--"+n,type=Path,required=True)
    p.add_argument("--mesh",required=True);p.add_argument("--export-mesh",help="explicit imported mesh data/object name");
    p.add_argument("--require-source-ids",action="store_true",help="reject nearest-position fallback");p.add_argument("--frames",default="1,10,19,28,37")
    p.add_argument("--tolerance-mm",type=float,default=1.)
    a=p.parse_args(sys.argv[sys.argv.index("--")+1:]);frames=[float(f) for f in a.frames.split(",")]
    if (a.out.exists() or a.out.is_symlink() or not 2<=len(frames)<=512 or
        frames!=sorted(set(frames)) or not all(math.isfinite(f) for f in frames) or not 0<a.tolerance_mm<=100):raise ValueError("invalid arguments")
    hashes={n:sha(getattr(a,n)) for n in ("scene","glb")}
    impl={"tools/audit-glb-pose.py":sha(__file__),"forge/pose_parity.py":sha(ROOT/"forge/pose_parity.py")}
    bpy.ops.wm.open_mainfile(filepath=str(a.scene.resolve()))
    s=bpy.context.scene;ob=bpy.data.objects[a.mesh]
    if ob.type!="MESH" or frames[0]<s.frame_start or frames[-1]>s.frame_end:raise ValueError("invalid source")
    fps=s.render.fps;base=s.render.fps_base;start=s.frame_start;end=s.frame_end
    rest=np.asarray([list(ob.matrix_world@v.co) for v in ob.data.vertices]);source=[]
    source_ids=([v.value for v in ob.data.attributes["source_vertex_id"].data]
                if "source_vertex_id" in ob.data.attributes else None)
    def at(frame):
        n=math.floor(frame);s.frame_set(n,subframe=frame-n);bpy.context.view_layer.update()
    if len(rest)*len(frames)>8_000_000:raise ValueError("audit sample budget exceeded")
    for f in frames:at(f);source.append(points(ob))
    if any(x.shape!=rest.shape for x in source):raise ValueError("source topology changed")
    bpy.ops.wm.read_factory_settings(use_empty=True);s=bpy.context.scene
    s.render.fps=fps;s.render.fps_base=base;s.frame_start=start;s.frame_end=end
    bpy.ops.import_scene.gltf(filepath=str(a.glb.resolve()))
    exported=a.export_mesh or a.mesh
    if exported not in bpy.data.objects:raise ValueError("imported mesh name missing")
    ob=bpy.data.objects[exported];mods=[m for m in ob.modifiers if m.type=="ARMATURE"]
    if ob.type!="MESH" or len(mods)!=1:raise ValueError("one imported armature modifier required")
    q=np.asarray([list(ob.matrix_world@v.co) for v in ob.data.vertices])
    ambiguous=0
    if source_ids is not None and "_FORGE_SOURCE_ID" in ob.data.attributes:
        lookup={v:i for i,v in enumerate(source_ids)}
        if len(lookup)!=len(source_ids):raise ValueError("duplicate source IDs")
        values=[v.value for v in ob.data.attributes["_FORGE_SOURCE_ID"].data]
        if any(not math.isfinite(v) or v!=round(v) or round(v) not in lookup for v in values):
            raise ValueError("invalid exported source ID")
        idx=np.asarray([lookup[round(v)] for v in values],int)
        if set(map(int,idx))!=set(range(len(rest))):raise ValueError("export omitted source vertices")
        dist=np.linalg.norm(q-rest[idx],axis=1);mapping="source_vertex_id"
    else:
        if a.require_source_ids:raise ValueError("exported source IDs required")
        tree=KDTree(len(rest))
        for i,v in enumerate(rest):tree.insert(v,i)
        tree.balance()
        hits=[tree.find(v) for v in q];idx=np.asarray([h[1] for h in hits]);dist=np.asarray([h[2] for h in hits])
        mapping="nearest_rest"
        # Coincident source vertices must agree in all sampled poses.
        for i,v in enumerate(q):
            near=tree.find_range(v,float(dist[i])+1e-7)
            if len(near)>1:
                ii=[h[1] for h in near]
                if any(np.linalg.norm(x[ii]-x[ii[0]],axis=1).max()>1e-5 for x in source):ambiguous+=1
    if dist.max()>.0001:raise ValueError("rest mapping exceeds 0.1 mm")
    def evaluate(dq):
        mods[0].use_deform_preserve_volume=dq;rows=[]
        for f,x in zip(frames,source):
            at(f);y=points(ob)
            if len(y)!=len(idx):raise ValueError("imported topology changed")
            rows.append({"frame":f,**distances(x[idx],y)})
        return rows
    linear=evaluate(False);dq=evaluate(True);tol=a.tolerance_mm/1000.
    passed=passes(linear,tol,ambiguous)
    if hashes!={n:sha(getattr(a,n)) for n in hashes} or any(sha(ROOT/n)!=v for n,v in impl.items()):
        raise ValueError("input changed")
    report={"protocol":"forge.glb-pose-parity/1","input_sha256":hashes,"implementation_sha256":impl,
      "blender":bpy.app.version_string,"mesh":a.mesh,"export_mesh":exported,"vertices":len(q),"rest_max_m":float(dist.max()),
      "ambiguous_vertices":ambiguous,"correspondence":mapping,"tolerance_m":tol,"linear_gltf":linear,
      "blender_dq_diagnostic":dq,"portable_gate":"PASS" if passed else "FAIL",
      "scope":"Nearest-rest mapping and sampled reimport only; Blender DQ is not standard glTF skinning."}
    a.out.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print("GLB_POSE_AUDIT",report["portable_gate"],flush=True)
    return 0 if passed else 2

if __name__=="__main__":sys.exit(main())
