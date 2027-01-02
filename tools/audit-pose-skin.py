#!/usr/bin/env python3
"""Independently compare posed garment strain and unmasked body intersections."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

PARTS=("jacket","trousers")


def sha(path):
    h=hashlib.sha256()
    with Path(path).open("rb") as f:
        for block in iter(lambda:f.read(1<<20),b""):h.update(block)
    return h.hexdigest()


def surface(ob,dg):
    ev=ob.evaluated_get(dg);m=ev.to_mesh()
    p=np.asarray([list(ev.matrix_world@v.co) for v in m.vertices])
    faces=[tuple(f.vertices) for f in m.polygons]
    ev.to_mesh_clear()
    if not len(p) or not faces:raise ValueError("empty evaluated surface")
    return p,faces


def collect(path,frames):
    bpy.ops.wm.open_mainfile(filepath=str(path.resolve()))
    scene=bpy.context.scene
    if any(f<scene.frame_start or f>scene.frame_end for f in frames):raise ValueError("invalid frame")
    body=bpy.data.objects["Human_inferred_body"];probe=body.copy();probe.animation_data_clear()
    scene.collection.objects.link(probe)
    for m in list(probe.modifiers):
        if m.type=="MASK":probe.modifiers.remove(m)
    probe.hide_render=True
    rows={};topology={}
    for part in PARTS:
        ob=bpy.data.objects["Human_"+part];m=ob.data
        rest=np.asarray([list(v.co) for v in m.vertices])
        edges=np.asarray([list(e.vertices) for e in m.edges],int)
        source=np.asarray([v.value for v in m.attributes["source_vertex_id"].data],dtype="<i8")
        a,b=edges.T;length=np.linalg.norm(rest[a]-rest[b],axis=1);ok=length>.0003
        topology[part]=(a[ok],b[ok],length[ok],
            hashlib.sha256(source.tobytes()+edges.astype("<i8").tobytes()+rest.astype("<f8").tobytes()).hexdigest())
    for f in frames:
        scene.frame_set(f);bpy.context.view_layer.update();dg=bpy.context.evaluated_depsgraph_get()
        bp,bf=surface(probe,dg);tree=BVHTree.FromPolygons(bp.tolist(),bf)
        row={}
        for part in PARTS:
            p,faces=surface(bpy.data.objects["Human_"+part],dg)
            a,b,rest,_=topology[part]
            ratio=np.linalg.norm(p[a]-p[b],axis=1)/rest
            pairs=len(BVHTree.FromPolygons(p.tolist(),faces).overlap(tree))
            row[part]={"p99":float(np.quantile(ratio,.99)),"max":float(ratio.max()),
                       "unmasked_intersection_pairs":pairs,"points":p}
        rows[f]=row
    bpy.data.objects.remove(probe,do_unlink=True)
    return rows,{p:v[3] for p,v in topology.items()}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for n in ("baseline","candidate","out"):parser.add_argument("--"+n,type=Path,required=True)
    parser.add_argument("--frames",default="2,5,8,11,14,17,20,23,26,29,32,35")
    args=parser.parse_args(sys.argv[sys.argv.index("--")+1:])
    if args.out.exists():raise ValueError("fresh output required")
    frames=[int(x) for x in args.frames.split(",")]
    if len(set(frames))!=len(frames) or not frames:raise ValueError("distinct frames required")
    before,bt=collect(args.baseline,frames);after,at=collect(args.candidate,frames)
    if bt!=at:raise ValueError("source topology or rest positions changed")
    rows=[]
    for f in frames:
        row={"frame":f,"parts":{}}
        for part in PARTS:
            a=before[f][part];b=after[f][part]
            if a["points"].shape!=b["points"].shape:raise ValueError("posed topology changed")
            row["parts"][part]={
              "baseline":{k:v for k,v in a.items() if k!="points"},
              "candidate":{k:v for k,v in b.items() if k!="points"},
              "max_position_delta_m":float(np.linalg.norm(b["points"]-a["points"],axis=1).max())}
        rows.append(row)
    regressions=[{"frame":r["frame"],"part":p} for r in rows for p,x in r["parts"].items()
                 if x["candidate"]["unmasked_intersection_pairs"]>x["baseline"]["unmasked_intersection_pairs"]]
    strain_regressions=[{"frame":r["frame"],"part":p} for r in rows for p,x in r["parts"].items()
                        if x["candidate"]["p99"]>x["baseline"]["p99"]+1e-6]
    remaining=sum(x["candidate"]["unmasked_intersection_pairs"] for r in rows for x in r["parts"].values())
    report={"protocol":"forge.pose-skin-audit/1","baseline_sha256":sha(args.baseline),
            "candidate_sha256":sha(args.candidate),"implementation_sha256":sha(__file__),
            "frames":frames,"rows":rows,"intersection_regressions":regressions,
            "strain_regressions":strain_regressions,"remaining_intersection_pairs":remaining,
            "scope":"sampled triangle intersections and edge strain; not continuous collision",
            "physical":"FAIL_NOT_CAPTURED","realism":"FAIL_UNVERIFIED",
            "status":("FAIL_COLLISION_REGRESSION" if regressions else
                      "FAIL_STRAIN_REGRESSION" if strain_regressions else
                      "FAIL_UNMASKED_COLLISIONS" if remaining else "CANDIDATE_REQUIRES_REVIEW")}
    args.out.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print("POSE_SKIN_AUDIT",report["status"],"frames",len(frames),"regressions",len(regressions),flush=True)
    return 2 if regressions or strain_regressions or remaining else 0


if __name__=="__main__":sys.exit(main())
