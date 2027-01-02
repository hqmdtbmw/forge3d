"""Measure saved inferred-body/garment intersections, without claiming identity."""
import argparse,hashlib,json,sys
from pathlib import Path
import bpy
from mathutils.bvhtree import BVHTree
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))

def sha(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for b in iter(lambda:f.read(1<<20),b""):h.update(b)
    return h.hexdigest()

def surface(ob,dg):
    ev=ob.evaluated_get(dg);mesh=ev.to_mesh()
    vertices=[ev.matrix_world@v.co for v in mesh.vertices]
    faces=[tuple(p.vertices) for p in mesh.polygons]
    ev.to_mesh_clear()
    return vertices,faces

def main():
    p=argparse.ArgumentParser();p.add_argument("--scene",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--require-no-intersections",action="store_true")
    a=p.parse_args(sys.argv[sys.argv.index("--")+1:])
    if a.out.exists():raise ValueError("fresh output required")
    bpy.ops.wm.open_mainfile(filepath=str(a.scene.resolve()))
    scene=bpy.context.scene;body=bpy.data.objects["Human_inferred_body"]
    if not any(m.type=="MASK" for m in body.modifiers) or not any(m.type=="ARMATURE" for m in body.modifiers):
        raise ValueError("editable body rig and visibility mask required")
    rows=[]
    for frame in sorted({scene.frame_start,10,19,28,scene.frame_end}):
        if frame>scene.frame_end:continue
        scene.frame_set(frame);dg=bpy.context.evaluated_depsgraph_get()
        bv,bf=surface(body,dg)
        if not bv or not bf:raise ValueError("empty visible body")
        tree=BVHTree.FromPolygons(bv,bf)
        counts={}
        for part in ("jacket","trousers","shoes","headwear"):
            v,f=surface(bpy.data.objects["Human_"+part],dg)
            counts[part]=len(tree.overlap(BVHTree.FromPolygons(v,f)))
        rows.append({"frame":frame,"visible_body_vertices":len(bv),"intersection_pairs":counts})
    out={"protocol":"forge.inferred-body-audit/1","scene_sha256":sha(a.scene),
         "frames":rows,"sampled_no_intersections":all(not any(r["intersection_pairs"].values()) for r in rows),
         "continuous_collision":"FAIL_NOT_TESTED","identity":"HIDDEN_SHAPE_INFERRED",
         "physical":"FAIL_NOT_CAPTURED"}
    a.out.write_text(json.dumps(out,indent=2)+"\n");print("BODY_AUDIT",json.dumps(out))
    if a.require_no_intersections and not out["sampled_no_intersections"]:
        raise SystemExit(2)

if __name__=="__main__":main()
