"""Check reversible wardrobe visibility in a saved Blender scene; no render claim."""
import argparse,hashlib,json,sys
from pathlib import Path
import bpy
p=argparse.ArgumentParser()
p.add_argument("--scene",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
a=p.parse_args(sys.argv[sys.argv.index("--")+1:])
if a.out.exists():raise ValueError("fresh output required")
bpy.ops.wm.open_mainfile(filepath=str(a.scene.resolve()))
scene=bpy.context.scene;body=bpy.data.objects["Human_inferred_body"]
if body.get("wardrobe_policy")!="forge.wardrobe-visibility/1":raise ValueError("missing wardrobe policy")
def count():
    bpy.context.view_layer.update()
    ob=body.evaluated_get(bpy.context.evaluated_depsgraph_get());m=ob.to_mesh()
    n=len(m.vertices);ob.to_mesh_clear();return n
def source_hash():
    h=hashlib.sha256()
    for v in body.data.vertices:
        h.update(("%0.9f,%0.9f,%0.9f;"%tuple(v.co)).encode())
    return h.hexdigest()
original=source_hash();scene.frame_set(1);dressed=count();rows={}
for part in ("jacket","trousers","shoes"):
    ob=bpy.data.objects["Human_"+part];old=(ob.hide_viewport,ob.hide_render)
    try:
        ob.hide_viewport=True;ob.hide_render=True
        scene.frame_set(2);revealed=count()
        rows[part]={"dressed_vertices":dressed,"revealed_vertices":revealed,
                    "reveals_body":revealed>dressed}
    finally:
        ob.hide_viewport,ob.hide_render=old;scene.frame_set(1);count()
if original!=source_hash():raise ValueError("source body mutated")
result={"protocol":"forge.wardrobe-binding-audit/1","body_geometry_unchanged":True,
        "scene_sha256":hashlib.sha256(a.scene.read_bytes()).hexdigest(),"parts":rows,
        "passed":all(r["reveals_body"] for r in rows.values()),"physical_verified":False}
a.out.write_text(json.dumps(result,indent=2)+"\n");print("WARDROBE_BINDINGS",json.dumps(result))
if not result["passed"]:raise SystemExit(2)
