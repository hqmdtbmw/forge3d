#!/usr/bin/env python3
"""Cross-check native static contacts against Blender BVH on a real scene."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from forge.continuous_collision import ContinuousContact


def sha(p):
    h=hashlib.sha256()
    with Path(p).open("rb") as f:
        for b in iter(lambda:f.read(1<<20),b""):h.update(b)
    return h.hexdigest()


def triangles(ob,dg):
    ob.data.calc_loop_triangles()
    faces=np.asarray([tuple(t.vertices) for t in ob.data.loop_triangles],int)
    ev=ob.evaluated_get(dg);m=ev.to_mesh()
    if len(m.vertices)!=len(ob.data.vertices):raise ValueError("topology changed")
    xyz=np.asarray([list(ev.matrix_world@v.co) for v in m.vertices])
    ev.to_mesh_clear()
    return xyz[faces]


def tree(x):
    vertices=x.reshape(-1,3).tolist()
    return BVHTree.FromPolygons(vertices,np.arange(len(vertices)).reshape(-1,3).tolist(),
                                all_triangles=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("scene","library","out"):p.add_argument("--"+n,type=Path,required=True)
    p.add_argument("--frame",type=int,required=True)
    a=p.parse_args(sys.argv[sys.argv.index("--")+1:])
    if a.out.exists() or a.out.is_symlink():raise ValueError("fresh output required")
    scene_hash,lib_hash=sha(a.scene),sha(a.library)
    native=ContinuousContact(a.library)
    bpy.ops.wm.open_mainfile(filepath=str(a.scene.resolve()))
    scene=bpy.context.scene
    if not scene.frame_start<=a.frame<=scene.frame_end:raise ValueError("frame outside scene")
    body=bpy.data.objects["Human_inferred_body"];probe=body.copy();probe.animation_data_clear()
    scene.collection.objects.link(probe)
    for mod in list(probe.modifiers):
        if mod.type=="MASK":probe.modifiers.remove(mod)
    probe.hide_render=True
    scene.frame_set(a.frame);bpy.context.view_layer.update()
    dg=bpy.context.evaluated_depsgraph_get();b=triangles(probe,dg);bt=tree(b)
    rows={}
    for part in ("jacket","trousers","shoes"):
        x=triangles(bpy.data.objects["Human_"+part],dg)
        reference=set(tree(x).overlap(bt))
        q=native.query(x,x,b,b,epsilon_m=1e-5,depth=0,max_events=100000)
        if q["truncated"]:raise ValueError("parity event list truncated")
        detected={(e["a"],e["b"]) for e in q["events"] if e["kind"]=="CONTACT_WITHIN_EPSILON"}
        rows[part]={"blender_pairs":len(reference),"native_within_epsilon":len(detected),
                    "missed_blender_pairs":len(reference-detected)}
    bpy.data.objects.remove(probe,do_unlink=True)
    if sha(a.scene)!=scene_hash or sha(a.library)!=lib_hash:raise ValueError("input changed")
    ok=all(r["missed_blender_pairs"]==0 for r in rows.values())
    result={"protocol":"forge.native-contact-parity/1","scene_sha256":scene_hash,
      "library_sha256":lib_hash,"implementation_sha256":sha(__file__),"frame":a.frame,
      "epsilon_m":1e-5,"parts":rows,"static_parity":"PASS" if ok else "FAIL",
      "scope":"Blender static overlap is a cross-check, not continuous or physical proof"}
    a.out.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    print("CONTACT_PARITY",json.dumps(result),flush=True)
    return 0 if ok else 2

if __name__=="__main__":sys.exit(main())
