#!/usr/bin/env python3
"""Measure actual saved-shot seams, motion and sampled floor contact.

A geometric diagnostic only. It cannot certify realism, physical display
latency, hidden anatomy or an independently approved performance.
"""
import argparse
import hashlib
import json
import math
import sys
import time
from pathlib import Path

import bpy
import numpy as np
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector


def sha(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda:f.read(1<<20),b""):h.update(block)
    return h.hexdigest()


def coords(mesh):
    a=np.empty(len(mesh.vertices)*3,dtype=np.float32)
    mesh.vertices.foreach_get("co",a)
    return a.reshape(-1,3).astype(float)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--scene",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--frames",default="1,12,24,38,48,60,76,90")
    a=p.parse_args(sys.argv[sys.argv.index("--")+1:])
    frames=[int(x) for x in a.frames.split(",")]
    if (a.out.exists() or a.out.is_symlink() or len(frames)<3 or
        frames!=sorted(set(frames))):raise ValueError("fresh output and ordered frames required")
    start=time.perf_counter();digest=sha(a.scene)
    bpy.ops.wm.open_mainfile(filepath=str(a.scene.resolve()))
    scene=bpy.context.scene
    if frames[0]<scene.frame_start or frames[-1]>scene.frame_end:raise ValueError("invalid frame range")
    obs=sorted([o for o in scene.objects if o.type=="MESH" and o.name.startswith("Visit | ")],key=lambda o:o.name)
    if len(obs)!=8 or not scene.camera:raise ValueError("missing shot parts or camera")
    data=[]
    all_faces=[]
    for ob in obs:
        mesh=ob.data
        if not all(x in mesh.attributes for x in ("source_vertex_id","source_face_id")):
            raise ValueError("missing source identity")
        ids=np.asarray([v.value for v in mesh.attributes["source_vertex_id"].data],int)
        faces=np.asarray([v.value for v in mesh.attributes["source_face_id"].data],int)
        if len(set(map(int,ids)))!=len(ids):raise ValueError("duplicate source vertex in part")
        all_faces.extend(map(int,faces))
        edges=np.asarray([list(e.vertices) for e in mesh.edges],int)
        rest=coords(mesh)
        lengths=np.linalg.norm(rest[edges[:,0]]-rest[edges[:,1]],axis=1)
        data.append((ob,ids,edges,lengths,rest))
    if sorted(all_faces)!=list(range(len(all_faces))):raise ValueError("source face closure failed")
    fps=scene.render.fps/scene.render.fps_base
    previous=None;previous_velocity=None;rows=[];first=None
    for f in frames:
        scene.frame_set(f);dg=bpy.context.evaluated_depsgraph_get()
        positions={};seam=0.;duplicates=0;ratios=[];cloud=[];boot=None
        for ob,ids,edges,lengths,rest in data:
            ev=ob.evaluated_get(dg);mesh=ev.to_mesh()
            x=coords(mesh);ev.to_mesh_clear()
            if len(x)!=len(ids):raise ValueError("topology changed")
            m=np.asarray(ev.matrix_world)
            world=x@m[:3,:3].T+m[:3,3]
            for i,v in zip(ids,world):
                i=int(i)
                if i in positions:
                    seam=max(seam,float(np.linalg.norm(positions[i]-v)));duplicates+=1
                else:positions[i]=v
            ok=lengths>.0003
            ratio=np.linalg.norm(x[edges[:,0]]-x[edges[:,1]],axis=1)[ok]/lengths[ok]
            ratios.extend(ratio.tolist())
            cloud.append(world)
            if ob.name=="Visit | boots":
                sole=rest[:,2]<.02
                boot=world[sole]
        ordered=np.asarray([positions[k] for k in sorted(positions)])
        if first is None:first=ordered.copy()
        if previous is not None:
            dt=(f-previous[0])/fps
            velocity=(ordered-previous[1])/dt
            speed=float(np.linalg.norm(velocity,axis=1).max())
            accel=(float(np.linalg.norm(velocity-previous_velocity,axis=1).max()/dt)
                   if previous_velocity is not None else None)
            previous_velocity=velocity
        else:speed=accel=None
        uv=[world_to_camera_view(scene,scene.camera,Vector(v)) for c in cloud for v in c]
        rows.append({"frame":f,"seam_max_m":seam,"duplicate_source_vertices":duplicates,
          "max_displacement_from_first_m":float(np.linalg.norm(ordered-first,axis=1).max()),
          "max_speed_m_s":speed,"max_acceleration_m_s2":accel,
          "edge_ratio_p99":float(np.quantile(ratios,.99)),
          "edge_ratio_max":float(max(ratios)),
          "camera_bounds":[min(v.x for v in uv),min(v.y for v in uv),
                           max(v.x for v in uv),max(v.y for v in uv)],
          "sole_samples":len(boot) if boot is not None else 0,
          "sole_min_world_z_m":float(boot[:,2].min()) if boot is not None and len(boot) else None})
        previous=(f,ordered)
    if sha(a.scene)!=digest:raise ValueError("scene changed")
    report={"protocol":"forge.observed-motion-audit/1","scene_sha256":digest,
      "audit_sha256":sha(Path(__file__)),"sample_frames":frames,"fps":fps,"rows":rows,
      "source_face_count":len(all_faces),"unique_source_vertices":len(first),
      "seam_gate":"PASS" if all(r["seam_max_m"]<=1e-6 for r in rows) else "FAIL",
      "framing_gate":"PASS" if all(r["camera_bounds"][0]>=0 and r["camera_bounds"][1]>=0 and
          r["camera_bounds"][2]<=1 and r["camera_bounds"][3]<=1 for r in rows) else "FAIL",
      "motion_realism":"FAIL_UNVALIDATED","physical_timed_visible":"FAIL_NOT_CAPTURED",
      "floor_contact":"UNVERIFIED_NO_CONTINUOUS_CONTACT_AUDIT",
      "wall_ms":(time.perf_counter()-start)*1000,
      "scope":"Sampled geometry only; not a physical, visual, or continuous-time proof."}
    a.out.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print("OBSERVED_MOTION_AUDIT",report["seam_gate"],report["framing_gate"],flush=True)


if __name__=="__main__":main()
