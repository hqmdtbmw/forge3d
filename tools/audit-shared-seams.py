#!/usr/bin/env python3
"""Audit shared-source edges without removing any collision evidence."""
import argparse
import collections
import hashlib
import json
from pathlib import Path
import sys
import bpy
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from forge.seam_certificate import certify


def sha(p):
    h=hashlib.sha256()
    with Path(p).open("rb") as f:
        for b in iter(lambda:f.read(1<<20),b""):h.update(b)
    return h.hexdigest()


def mesh(name,frame):
    s=bpy.context.scene;s.frame_set(int(frame),subframe=frame-int(frame))
    bpy.context.view_layer.update();ob=bpy.data.objects[name]
    ob.data.calc_loop_triangles()
    faces=np.asarray([tuple(t.vertices) for t in ob.data.loop_triangles],int)
    source=np.asarray([v.value for v in ob.data.attributes["source_vertex_id"].data],int)
    ev=ob.evaluated_get(bpy.context.evaluated_depsgraph_get());m=ev.to_mesh()
    points=np.asarray([list(ev.matrix_world@v.co) for v in m.vertices])
    ev.to_mesh_clear()
    if len(points)!=len(source):raise ValueError("topology changed")
    return points,faces,source


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--scene",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    p.add_argument("--frames",default="1,9.75,19,28,36.75")
    a=p.parse_args(sys.argv[sys.argv.index("--")+1:])
    if a.out.exists() or a.out.is_symlink():raise ValueError("fresh output required")
    digest=sha(a.scene);bpy.ops.wm.open_mainfile(filepath=str(a.scene.resolve()))
    frames=[float(x) for x in a.frames.split(",")];rows=[]
    scene=bpy.context.scene
    if not frames or any(f<scene.frame_start or f+.25>scene.frame_end for f in frames):
        raise ValueError("invalid frame interval")
    for f in frames:
        b,bf,bi=mesh("Human_body",f);b1,bf1,bi1=mesh("Human_body",f+.25)
        if not np.array_equal(bf,bf1) or not np.array_equal(bi,bi1):raise ValueError("body topology")
        edge=collections.defaultdict(list)
        for j,face in enumerate(bf):
            ids=bi[face]
            for x,y in zip(ids,np.roll(ids,-1)):edge[tuple(sorted((int(x),int(y))))].append(j)
        for part in ("jacket","trousers","shoes"):
            x,xf,xi=mesh("Human_"+part,f);x1,xf1,xi1=mesh("Human_"+part,f+.25)
            if not np.array_equal(xf,xf1) or not np.array_equal(xi,xi1):raise ValueError("garment topology")
            pairs=set()
            for i,face in enumerate(xf):
                ids=xi[face]
                for u,v in zip(ids,np.roll(ids,-1)):
                    for j in edge.get(tuple(sorted((int(u),int(v)))),[]):pairs.add((i,j))
            reasons=collections.Counter()
            for i,j in pairs:
                q=certify(xi[xf[i]],bi[bf[j]],x[xf[i]],x1[xf[i]],b[bf[j]],b1[bf[j]])
                reasons[q["reason"]]+=1
            rows.append({"start_frame":f,"end_frame":f+.25,"part":part,
                         "shared_edge_pairs":len(pairs),"reasons":dict(reasons)})
    if sha(a.scene)!=digest:raise ValueError("scene changed")
    out={"protocol":"forge.shared-seam-certificate-audit/1","scene_sha256":digest,
         "implementation_sha256":{str(q.relative_to(ROOT)):sha(q) for q in
            (Path(__file__).resolve(),ROOT/"forge/seam_certificate.py")},
         "epsilon_m":1e-5,"maximum_seam_width_m":.002,"rows":rows,
         "suppressed_contacts":0,"physical":"FAIL_NOT_CAPTURED","realism":"FAIL_UNVERIFIED",
         "scope":"Only shared-edge intervals are classified; no contacts are removed. Other pairs remain unverified."}
    a.out.write_text(json.dumps(out,indent=2,allow_nan=False)+"\n")
    print("SEAM_AUDIT",json.dumps(out),flush=True)

if __name__=="__main__":main()
