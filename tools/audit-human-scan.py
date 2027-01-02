"""Independent Blender scene audit of source partition, skinning and collisions.

Measures a local pose probe, NOT a walk, optical capture or realism pass.
The audit opens the saved scene rather than trusting its build report.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys

import bpy
from mathutils import Quaternion, Vector
from mathutils.bvhtree import BVHTree

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from forge.human_scan import PARTS, read_obj


def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
    return h.hexdigest()


def snapshot(objects):
    dg = bpy.context.evaluated_depsgraph_get()
    result = {}
    for name, obj in objects.items():
        ev = obj.evaluated_get(dg)
        data = ev.to_mesh()
        verts = [ev.matrix_world @ v.co for v in data.vertices]
        faces = [tuple(p.vertices) for p in data.polygons]
        ids = [x.value for x in data.attributes["source_vertex_id"].data]
        fids = [x.value for x in data.attributes["source_face_id"].data]
        result[name] = (verts, faces, ids, fids)
        ev.to_mesh_clear()
    return result


def crossings(snap):
    """Cross-part triangle intersections, excluding shared source vertices."""
    trees = {}
    for key, (verts, faces, ids, fids) in snap.items():
        if any(len(f) != 3 for f in faces): raise ValueError("triangle source required")
        trees[key] = BVHTree.FromPolygons(verts, faces, all_triangles=True)
    found = set()
    visible=[p for p in PARTS if p!="scan_artifact"]
    for i, a in enumerate(visible):
        for b in visible[i+1:]:
            av, af, ai, ax = snap[a]; bv, bf, bi, bx = snap[b]
            for u, v in trees[a].overlap(trees[b]):
                if set(ai[k] for k in af[u]) & set(bi[k] for k in bf[v]): continue
                found.add((a, ax[u], b, bx[v]))
    return found


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--scene",type=Path,required=True)
    p.add_argument("--assets",type=Path,required=True)
    p.add_argument("--pins",type=Path,required=True)
    p.add_argument("--report",type=Path,required=True)
    a=p.parse_args(sys.argv[sys.argv.index("--")+1:])
    pins=json.loads(a.pins.read_text())
    obj=a.assets/"HSR0042-Body-011_LOD1.obj"
    if sha(obj)!=pins["files"][obj.name]: raise ValueError("source digest")
    with obj.open() as f: source=read_obj(f)
    bpy.ops.wm.open_mainfile(filepath=str(a.scene.resolve()))
    objects={name:bpy.data.objects["Human_"+name] for name in PARTS}
    rig=bpy.data.objects["HumanRig"];rig.data.pose_position="REST"
    bpy.context.view_layer.update()
    seen=[];max_pos=0.;max_uv=0.;max_weight=0.;invalid=[]
    for name,o in objects.items():
        mesh=o.data
        vi=[x.value for x in mesh.attributes["source_vertex_id"].data]
        fi=[x.value for x in mesh.attributes["source_face_id"].data]
        seen.extend(fi)
        for v,idx in zip(mesh.vertices,vi):
            max_pos=max(max_pos,(o.matrix_world@v.co-Vector(source.vertices[idx])).length)
            max_weight=max(max_weight,abs(sum(g.weight for g in v.groups)-1.))
        uv=mesh.uv_layers["ScanUV"].data
        for poly,face_id in zip(mesh.polygons,fi):
            ref=source.faces[face_id]
            if tuple(vi[i] for i in poly.vertices)!=tuple(v for v,t in ref):
                invalid.append(face_id);continue
            for li,(_,t) in zip(poly.loop_indices,ref):
                max_uv=max(max_uv,math.dist(uv[li].uv,source.uvs[t]))
        mods=[m for m in o.modifiers if m.type=="ARMATURE"]
        if len(mods)!=1 or mods[0].object!=rig: raise ValueError("wrong shared rig "+name)
    rest=snapshot(objects);before=crossings(rest)
    rig.data.pose_position="POSE"
    pb=rig.pose.bones["forearm.L"];pb.rotation_mode="QUATERNION"
    pb.rotation_quaternion=Quaternion((1,0,0),math.radians(8))
    bpy.context.view_layer.update()
    posed=snapshot(objects);after=crossings(posed)
    displacement={}
    for name in PARTS:
        v0,_,ids,_=rest[name];v1=posed[name][0]
        displacement[name]=max((b-a).length for a,b in zip(v0,v1))
    # The same source vertex on split boundaries must deform identically.
    merged={};seam_error=0.
    for name,(vs,fs,ids,fsid) in posed.items():
        if name=="scan_artifact":continue  # reversible hidden floor mask, not a seam
        for v,idx in zip(vs,ids):
            if idx in merged: seam_error=max(seam_error,(v-merged[idx]).length)
            else:merged[idx]=v
    gates={
      "face_bijection":sorted(seen)==list(range(len(source.faces))) and not invalid,
      "source_position":max_pos<=2e-6,"source_uv":max_uv<=2e-6,
      "normalized_weights":max_weight<=2e-5,"split_seams":seam_error<=2e-5,
      "probe_moves_forearm":displacement["jacket"]>1e-4,
      "no_new_cross_part_intersections":not (after-before),
      "continuous_motion":"FAIL_NOT_TESTED","physical_timing":"FAIL_NOT_CAPTURED",
      "independent_realism":"FAIL_NOT_REVIEWED","hidden_body":"FAIL_NOT_RECONSTRUCTED"}
    report={"protocol":"forge.human-scan-audit/1","scene_sha256":sha(a.scene),
      "source_sha256":sha(obj),"source_vertices":len(source.vertices),"source_faces":len(source.faces),
      "max_position_error_m":max_pos,"max_uv_error":max_uv,"max_weight_error":max_weight,
      "pose_probe_degrees":8,"max_displacement_m":displacement,"max_split_seam_error_m":seam_error,
      "rest_cross_part_intersections":len(before),"posed_cross_part_intersections":len(after),
      "new_cross_part_intersections":len(after-before),"gates":gates,"passed":False,
      "note":"This audits observed surface and one heuristic rig probe, not motion, hidden anatomy or physical proof."}
    a.report.write_text(json.dumps(report,indent=2)+"\n")
    print("AUDIT",json.dumps(report))


if __name__=="__main__":main()
