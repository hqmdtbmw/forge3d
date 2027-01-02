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
    # Evaluate a separate unmasked copy so visual occlusion cannot hide physical
    # body/garment collisions from the audit. The source scene is never saved.
    audit=body.copy();audit.animation_data_clear();audit.name="__FORGE_unmasked_body_audit"
    scene.collection.objects.link(audit)
    for m in list(audit.modifiers):
        if m.name.startswith("Wardrobe occlusion "):audit.modifiers.remove(m)
    audit.hide_render=True
    rows=[]
    for frame in sorted({scene.frame_start,10,19,28,scene.frame_end}):
        if frame>scene.frame_end:continue
        scene.frame_set(frame);bpy.context.view_layer.update()
        dg=bpy.context.evaluated_depsgraph_get()
        body_trees={}
        for label,ob in (("dressed",body),("unmasked",audit)):
            bv,bf=surface(ob,dg)
            if not bv or not bf:raise ValueError("empty "+label+" body")
            body_trees[label]=(BVHTree.FromPolygons(bv,bf),len(bv))
        counts={k:{} for k in body_trees}
        for part in ("jacket","trousers","shoes","headwear"):
            v,f=surface(bpy.data.objects["Human_"+part],dg)
            garment=BVHTree.FromPolygons(v,f)
            for label,(tree,_) in body_trees.items():
                counts[label][part]=len(tree.overlap(garment))
        rows.append({"frame":frame,"dressed_body_vertices":body_trees["dressed"][1],
          "unmasked_body_vertices":body_trees["unmasked"][1],"intersection_pairs":counts})
    out={"protocol":"forge.inferred-body-audit/2","scene_sha256":sha(a.scene),
         "wardrobe_policy":body.get("wardrobe_policy"),"frames":rows,
         "sampled_no_intersections":all(not any(r["intersection_pairs"]["unmasked"].values()) for r in rows),
         "continuous_collision":"FAIL_NOT_TESTED","unmasked_for_collision":True,"identity":"HIDDEN_SHAPE_INFERRED",
         "physical":"FAIL_NOT_CAPTURED",
         "note":"Physical intersections are measured with wardrobe visibility masks disabled."}
    a.out.write_text(json.dumps(out,indent=2)+"\n");print("BODY_AUDIT",json.dumps(out))
    if a.require_no_intersections and not out["sampled_no_intersections"]:
        raise SystemExit(2)

if __name__=="__main__":main()
