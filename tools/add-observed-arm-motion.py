#!/usr/bin/env python3
"""Add a source-bound, editable phone-arm lift to the observed visit shot."""
import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

import bpy
from mathutils import Vector
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from forge.human_scan import read_obj
from forge.observed_arm import geodesic_weights,raised_forearm_seeds,lift_delta


def sha(path):
    h=hashlib.sha256()
    with Path(path).open("rb") as f:
        for b in iter(lambda:f.read(1<<20),b""):h.update(b)
    return h.hexdigest()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("scene","scan-obj","out","report"):p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args(sys.argv[sys.argv.index("--")+1:])
    if (a.out.exists() or a.report.exists() or a.out.is_symlink() or a.report.is_symlink() or
        a.out.resolve()==a.report.resolve() or a.out.suffix!=".blend" or a.report.suffix!=".json"):
        raise ValueError("distinct fresh output paths required")
    pins=json.loads((ROOT/"assets/observed-station-pins.json").read_text())
    if sha(a.scan_obj)!=pins["scan"]["files"]["HSR0015-Body-009_LOD1.obj"]:
        raise ValueError("scan digest mismatch")
    started=time.perf_counter();scene_hash=sha(a.scene)
    with a.scan_obj.open() as f:source=read_obj(f)
    edges=list({tuple(sorted((face[i][0],face[(i+1)%len(face)][0])))
                for face in source.faces for i in range(len(face))})
    seeds=raised_forearm_seeds(source.vertices,edges)
    weights=geodesic_weights(source.vertices,edges,seeds,.075)
    bpy.ops.wm.open_mainfile(filepath=str(a.scene.resolve()))
    scene=bpy.context.scene
    parts=[o for o in scene.objects if o.type=="MESH" and o.name.startswith("Visit | ")]
    if len(parts)!=8:raise ValueError("unexpected observed parts")
    seen=set();counts={};max_delta=0.
    for ob in parts:
        mesh=ob.data
        if not mesh.shape_keys or "source_vertex_id" not in mesh.attributes:
            raise ValueError("source IDs and existing shape keys required")
        ids=[v.value for v in mesh.attributes["source_vertex_id"].data]
        if len(ids)!=len(mesh.vertices):raise ValueError("source ID count")
        key=ob.shape_key_add(name="Phone arm lift | 6 degrees")
        affected=0
        for vert,i in zip(key.data,ids):
            if not 0<=i<len(source.vertices):raise ValueError("source ID out of range")
            co=source.vertices[i]
            if (vert.co-Vector(co)).length>1e-6:raise ValueError("rest geometry mismatch")
            d=lift_delta(co,weights[i]);vert.co=Vector(co)+Vector(d)
            max_delta=max(max_delta,Vector(d).length)
            affected+=weights[i]>1e-6;seen.add(i)
        for f,value in ((1,0.),(20,.3),(38,1.),(58,.85),(76,0.),(90,0.)):
            key.value=value;key.keyframe_insert(data_path="value",frame=f)
        counts[ob.name]={"affected_vertices":affected,"vertices":len(ids)}
    if len(seen)!=len(source.vertices):raise ValueError("source vertex coverage incomplete")
    scene.frame_set(1)
    if sha(a.scene)!=scene_hash:raise ValueError("source scene changed")
    bpy.ops.wm.save_as_mainfile(filepath=str(a.out.resolve()),compress=True,relative_remap=True)
    report={"protocol":"forge.observed-arm-candidate/1","source_scene_sha256":scene_hash,
      "source_obj_sha256":sha(a.scan_obj),"output_scene_sha256":sha(a.out),
      "implementation_sha256":sha(Path(__file__)),
      "solver_sha256":sha(ROOT/"forge/observed_arm.py"),
      "seed_vertices":len(seeds),"blend_radius_m":.075,"angle_degrees":6.,
      "max_source_delta_m":max_delta,"parts":counts,
      "wall_ms":(time.perf_counter()-started)*1000,
      "motion_realism":"FAIL_UNVALIDATED","collision":"UNVERIFIED",
      "physical_timed_visible":"FAIL_NOT_CAPTURED",
      "scope":"Candidate phone-arm movement; no full anatomy or general motion claim."}
    a.report.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print("OBSERVED_ARM_CANDIDATE",json.dumps(report),flush=True)


if __name__=="__main__":main()
