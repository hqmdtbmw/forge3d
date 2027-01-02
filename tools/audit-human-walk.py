"""Measure a saved retargeted scene's feet and cross-part intersections.

Runs in Blender. Samples at 60 Hz by default; it is not continuous collision
certification or a physical-camera review. All positions are world-space.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from forge.human_scan import PARTS


def sha(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for b in iter(lambda:f.read(1<<20),b""):h.update(b)
    return h.hexdigest()


def quantile(values,p):
    return sorted(values)[max(0,math.ceil(len(values)*p)-1)] if values else None


def cross_part(scene):
    """Triangle intersections between distinct parts, ignoring shared source edges."""
    snapshots={};trees={}
    dg=bpy.context.evaluated_depsgraph_get()
    for part in PARTS:
        o=bpy.data.objects["Human_"+part].evaluated_get(dg);m=o.to_mesh()
        verts=[o.matrix_world@v.co for v in m.vertices]
        faces=[tuple(p.vertices) for p in m.polygons]
        vi=[x.value for x in m.attributes["source_vertex_id"].data]
        fi=[x.value for x in m.attributes["source_face_id"].data]
        if any(len(f)!=3 for f in faces):raise ValueError("triangles required")
        snapshots[part]=(faces,vi,fi)
        trees[part]=BVHTree.FromPolygons(verts,faces,all_triangles=True)
        o.to_mesh_clear()
    hits=set()
    visible=[p for p in PARTS if p!="scan_artifact"]
    for i,pa in enumerate(visible):
        for pb in visible[i+1:]:
            fa,va,ia=snapshots[pa];fb,vb,ib=snapshots[pb]
            for u,v in trees[pa].overlap(trees[pb]):
                if set(va[x] for x in fa[u]) & set(vb[x] for x in fb[v]):continue
                hits.add((pa,ia[u],pb,ib[v]))
    return hits


def main():
    p=argparse.ArgumentParser()
    for n in ("scene","motion-report","out"):p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args(sys.argv[sys.argv.index("--")+1:])
    if a.out.exists():raise ValueError("fresh report required")
    motion=json.loads(a.motion_report.read_text())
    scene_hash=sha(a.scene)
    if motion["output_sha256"]!=scene_hash:raise ValueError("motion report scene mismatch")
    bpy.ops.wm.open_mainfile(filepath=str(a.scene.resolve()))
    scene=bpy.context.scene
    if scene.render.fps!=30 or scene.frame_end-scene.frame_start<30:raise ValueError("short motion")
    shoe=bpy.data.objects["Human_shoes"]
    # Fixed source IDs, selected from the rest-space sole; do not switch
    # samples to hide sliding. Source floor artefacts can contaminate this
    # proxy and must be checked visually.
    source_ids=[x.value for x in shoe.data.attributes["source_vertex_id"].data]
    groups={"L":[],"R":[]}
    for v,sid in zip(shoe.data.vertices,source_ids):
        q=shoe.matrix_world@v.co
        groups["L" if q.x<.06 else "R"].append((q.z,v.index,sid))
    sole={}
    for side,items in groups.items():
        zmin=min(z for z,_,_ in items)
        candidates=sorted((z,i,sid) for z,i,sid in items if z<=zmin+.018)
        if len(candidates)<3:raise ValueError("missing sole "+side)
        # Spread samples deterministically across the bottom surface.
        indices=sorted(set(round(i*(len(candidates)-1)/31) for i in range(32)))
        sole[side]=[(candidates[i][1],candidates[i][2]) for i in indices]
    frames=[];max_pen=0.;slips=[];whole_slips=[];prior=None;dt=1/60
    scene.frame_set(scene.frame_start);rest_hits=cross_part(scene);collision_samples=[]
    for k in range((scene.frame_end-scene.frame_start)*2+1):
        frame=scene.frame_start+k/2
        scene.frame_set(int(frame),subframe=frame-int(frame))
        ev=shoe.evaluated_get(bpy.context.evaluated_depsgraph_get());data=ev.to_mesh()
        row={"time_s":k*dt}
        for side,indices in sole.items():
            points=[]
            for idx,sid in indices:
                q=ev.matrix_world@data.vertices[idx].co
                points.append({"id":sid,"p":[float(x) for x in q]})
                max_pen=max(max_pen,-q.z)
            zmin=min(s["p"][2] for s in points)
            row[side]={"stance":zmin<=.015,"sole":points}
        ev.to_mesh_clear()
        if prior:
            for side in ("L","R"):
                if row[side]["stance"] and prior[side]["stance"]:
                    old={s["id"]:s["p"] for s in prior[side]["sole"]}
                    for s in row[side]["sole"]:
                        p=s["p"];q=old[s["id"]]
                        speed=math.hypot(p[0]-q[0],p[1]-q[1])/dt
                        whole_slips.append(speed)
                        if p[2]<=.015 and q[2]<=.015:slips.append(speed)
        frames.append(row);prior=row
        if k%12==0 or k==(scene.frame_end-scene.frame_start)*2:
            hits=cross_part(scene)
            collision_samples.append({"time_s":k*dt,"cross_part_pairs":len(hits),
                "new_vs_first_frame":len(hits-rest_hits)})
    report={"protocol":"forge.human-contact-samples/1","scene_sha256":scene_hash,
      "motion_file":a.motion_report.name,"motion_sha256":sha(a.motion_report),
      "ground_z":0.,"frames":frames,
      "measurement":{"sample_hz":60,"max_penetration_m":max(0.,max_pen),
       "stance_slip_m_s":{"p95":quantile(slips,.95),"p99":quantile(slips,.99),
                         "max":max(slips) if slips else None,"active_contact_pairs":len(slips)},
       "whole_sole_motion_m_s":{"p95":quantile(whole_slips,.95),"p99":quantile(whole_slips,.99),
                               "max":max(whole_slips) if whole_slips else None},
       "stance_frames":{s:sum(f[s]["stance"] for f in frames) for s in ("L","R")},
       "contact_detection":"sole minimum z <= 0.015 m; proxy, not independent ground truth"},
      "cross_part_samples":collision_samples,"rest_cross_part_pairs":len(rest_hits),
      "physical_review":"FAIL_NOT_PERFORMED","continuous_collision":"FAIL_SAMPLED_ONLY"}
    a.out.write_text(json.dumps(report,indent=2)+"\n")
    print("WALK_AUDIT",json.dumps(report["measurement"]))

if __name__=="__main__":main()
