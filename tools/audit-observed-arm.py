#!/usr/bin/env python3
"""Check the saved phone-arm candidate against the same pose with lift muted."""
import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from forge.human_scan import read_obj
from forge.observed_arm import raised_forearm_seeds,geodesic_weights


def sha(p):
    h=hashlib.sha256()
    with Path(p).open("rb") as f:
        for b in iter(lambda:f.read(1<<20),b""):h.update(b)
    return h.hexdigest()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("scene","scan-obj","out"):p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args(sys.argv[sys.argv.index("--")+1:])
    if a.out.exists() or a.out.is_symlink():raise ValueError("fresh output required")
    pins=json.loads((ROOT/"assets/observed-station-pins.json").read_text())
    if sha(a.scan_obj)!=pins["scan"]["files"]["HSR0015-Body-009_LOD1.obj"]:
        raise ValueError("source hash mismatch")
    start=time.perf_counter();scene_hash=sha(a.scene)
    with a.scan_obj.open() as f:src=read_obj(f)
    edges=list({tuple(sorted((f[i][0],f[(i+1)%len(f)][0])))
                for f in src.faces for i in range(len(f))})
    seeds=raised_forearm_seeds(src.vertices,edges)
    w=np.asarray(geodesic_weights(src.vertices,edges,seeds,.075))
    triangles=np.asarray([(f[0][0],f[i][0],f[i+1][0])
                          for f in src.faces for i in range(1,len(f)-1)],int)
    moving=np.flatnonzero(np.all(w[triangles]>1-1e-9,axis=1))
    fixed=np.flatnonzero(np.all(w[triangles]<1e-9,axis=1))
    if not len(moving) or not len(fixed):raise ValueError("empty collision cohorts")
    bpy.ops.wm.open_mainfile(filepath=str(a.scene.resolve()))
    scene=bpy.context.scene
    parts=[o for o in scene.objects if o.type=="MESH" and o.name.startswith("Visit | ")]
    if len(parts)!=8:raise ValueError("missing source parts")
    keys=[]
    mapping=[]
    for ob in parts:
        attr=ob.data.attributes.get("source_vertex_id")
        key=ob.data.shape_keys.key_blocks.get("Phone arm lift | 6 degrees") if ob.data.shape_keys else None
        if not attr or not key:raise ValueError("missing source IDs or arm key")
        keys.append(key);mapping.append((ob,np.asarray([x.value for x in attr.data],int)))

    def positions(frame,muted):
        scene.frame_set(frame)
        for k in keys:k.mute=muted
        bpy.context.view_layer.update()
        dg=bpy.context.evaluated_depsgraph_get()
        out=np.zeros((len(src.vertices),3));seen=np.zeros(len(src.vertices),bool);seam=0.
        for ob,ids in mapping:
            ev=ob.evaluated_get(dg);mesh=ev.to_mesh()
            xyz=np.empty(len(mesh.vertices)*3,dtype=np.float32)
            mesh.vertices.foreach_get("co",xyz);ev.to_mesh_clear()
            xyz=xyz.reshape(-1,3).astype(float)
            if len(xyz)!=len(ids):raise ValueError("topology changed")
            if np.any(seen[ids]):
                old=seen[ids];seam=max(seam,float(np.linalg.norm(out[ids[old]]-xyz[old],axis=1).max()))
            out[ids]=xyz;seen[ids]=True
        if not seen.all():raise ValueError("source vertex coverage incomplete")
        return out,seam

    def pairs(x):
        m=BVHTree.FromPolygons(x.tolist(),triangles[moving].tolist(),all_triangles=True)
        s=BVHTree.FromPolygons(x.tolist(),triangles[fixed].tolist(),all_triangles=True)
        return {(int(moving[i]),int(fixed[j])) for i,j in m.overlap(s)}

    rows=[]
    for frame in (1,20,38,58,76):
        base,bs=positions(frame,True);candidate,cs=positions(frame,False)
        old,new=pairs(base),pairs(candidate);added=sorted(new-old)
        rows.append({"frame":frame,"baseline_pairs":len(old),"candidate_pairs":len(new),
          "new_pairs":len(added),"removed_pairs":len(old-new),"new_pair_witnesses":added[:16],
          "seam_max_m":max(bs,cs),
          "max_lift_displacement_m":float(np.linalg.norm(candidate-base,axis=1).max()),
          "max_fixed_vertex_displacement_m":float(np.linalg.norm((candidate-base)[w==0],axis=1).max())})
    if sha(a.scene)!=scene_hash:raise ValueError("scene changed")
    report={"protocol":"forge.observed-arm-audit/1","scene_sha256":scene_hash,
      "scan_sha256":sha(a.scan_obj),"audit_sha256":sha(Path(__file__)),
      "moving_triangles":len(moving),"fixed_triangles":len(fixed),
      "excluded_transition_triangles":len(triangles)-len(moving)-len(fixed),
      "rows":rows,"sampled_core_contact_gate":"PASS" if all(r["new_pairs"]==0 for r in rows) else "FAIL",
      "seam_gate":"PASS" if all(r["seam_max_m"]<=1e-6 for r in rows) else "FAIL",
      "motion_realism":"FAIL_UNVALIDATED","physical_timed_visible":"FAIL_NOT_CAPTURED",
      "scope":"Static triangle overlap at sampled frames, core vs fixed only; transitions and continuous contacts unverified.",
      "wall_ms":(time.perf_counter()-start)*1000}
    a.out.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print("ARM_AUDIT",report["sampled_core_contact_gate"],report["seam_gate"],flush=True)


if __name__=="__main__":main()
