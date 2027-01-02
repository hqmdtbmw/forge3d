"""Add a separate, editable, CC0-template body beneath a scanned outfit.

The inferred shape is not the scan subject's measured hidden anatomy. The
original scan remains intact. A reversible mask avoids duplicate visible face
and hands; an unconstrained fit is preserved as a shape key.
"""
import argparse,hashlib,json,sys
from pathlib import Path
import bpy,numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from forge.parametric_body import read_base,fit_body,constrain_nearest,TARGETS
from forge.blender_wardrobe import bind as bind_wardrobe

def sha(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for b in iter(lambda:f.read(1<<20),b""):h.update(b)
    return h.hexdigest()

def main():
    p=argparse.ArgumentParser()
    for n in ("scene","assets","pins","out","report"):p.add_argument("--"+n,type=Path,required=True)
    p.add_argument("--radial-scale",type=float,default=.92)
    p.add_argument("--margin",type=float,default=.012)
    a=p.parse_args(sys.argv[sys.argv.index("--")+1:])
    if a.out.exists() or a.report.exists():raise ValueError("fresh outputs required")
    pins=json.loads(a.pins.read_text())
    if pins["license"]!="CC0-1.0":raise ValueError("CC0 core only")
    for n,d in pins["files"].items():
        if sha(a.assets/n)!=d["sha256"]:raise ValueError("asset hash mismatch "+n)
    v,uv,faces=read_base(a.assets/"base.obj")
    data=fit_body(v,uv,faces,json.loads((a.assets/"default.mhskel").read_text()),
                  json.loads((a.assets/"default_weights.mhw").read_text()),radial_scale=a.radial_scale)
    original=data["vertices"].copy()
    bpy.ops.wm.open_mainfile(filepath=str(a.scene.resolve()))
    scene=bpy.context.scene;rig=bpy.data.objects["HumanRig"]
    if "Human_inferred_body" in bpy.data.objects:raise ValueError("body already exists")
    # The garment mesh's rest coordinates are in the scan's world frame.
    trees={}
    for region,names in (("torso",("jacket","trousers")),("legs",("trousers","shoes"))):
        points=[];polys=[]
        for n in names:
            ob=bpy.data.objects["Human_"+n];start=len(points)
            points.extend([ob.matrix_world@v.co for v in ob.data.vertices])
            polys.extend([tuple(start+i for i in p.vertices) for p in ob.data.polygons])
        trees[region]=BVHTree.FromPolygons(points,polys)
    def nearest(point,region,limit):
        hit,normal,_,_=trees[region].find_nearest(Vector(point),float(limit))
        return (hit,normal) if hit is not None else None
    data=constrain_nearest(data,nearest,margin=a.margin)
    mesh=bpy.data.meshes.new("CC0 inferred body surface")
    mesh.from_pydata(data["vertices"].tolist(),[],[[i for i,t in f] for f in data["faces"]]);mesh.update()
    uv_layer=mesh.uv_layers.new(name="MakeHumanUV")
    for poly,face in zip(mesh.polygons,data["faces"]):
        poly.use_smooth=True
        for li,(_,ti) in zip(poly.loop_indices,face):uv_layer.data[li].uv=data["uvs"][ti]
    ob=bpy.data.objects.new("Human_inferred_body",mesh);scene.collection.objects.link(ob);ob.parent=rig
    ob["semantic_id"]="human/inferred_body";ob["source_commit"]=pins["commit"]
    ob["provenance"]="CC0 MakeHuman template; hidden shape inferred, not observed identity"
    ob["visibility_policy"]="Mask observed head/hands and shod feet; disable the corresponding masks when removing scan surfaces or shoes."
    groups=[ob.vertex_groups.new(name=n) for n in TARGETS]
    for i,(ids,ws) in enumerate(zip(data["bone_indices"],data["bone_weights"])):
        for j,w in zip(ids,ws):
            if w>1e-6:groups[int(j)].add([i],float(w),"REPLACE")
    mask=ob.vertex_groups.new(name="Under-clothing visibility")
    mask.add(np.flatnonzero(data["visible_mask"]).tolist(),1,"REPLACE")
    ob.shape_key_add(name="Basis")
    key=ob.shape_key_add(name="Unconstrained fit")
    for v,co in zip(key.data,original):v.co=co
    m=ob.modifiers.new("Hide duplicate observed face and hands","MASK");m.vertex_group=mask.name
    # Feet remain in the source mesh but are occluded while the source shoes
    # are present. Disable this reversible modifier when removing the shoes.
    foot=np.zeros(len(data["vertices"]))
    for j,name in enumerate(TARGETS):
        if name.startswith("foot."):
            foot+=np.sum(np.where(data["bone_indices"]==j,data["bone_weights"],0.),axis=1)
    covered=(foot>.25)&(data["vertices"][:,2]<.24)
    feet=ob.vertex_groups.new(name="Visible without shod feet")
    feet.add(np.flatnonzero(~covered).tolist(),1,"REPLACE")
    m=ob.modifiers.new("Occluded feet while shoes are present","MASK");m.vertex_group=feet.name
    wardrobe=bind_wardrobe(ob,{n:bpy.data.objects["Human_"+n] for n in ("jacket","trousers","shoes")})
    m=ob.modifiers.new("Shared editable rig","ARMATURE");m.object=rig;m.use_deform_preserve_volume=True
    mat=bpy.data.materials.new("Inferred skin (not observed)");mat.use_nodes=True
    bs=mat.node_tree.nodes.get("Principled BSDF")
    bs.inputs["Base Color"].default_value=(.055,.032,.022,1)
    bs.inputs["Roughness"].default_value=.55
    bs.inputs["Subsurface Weight"].default_value=.08
    bs.inputs["Subsurface Scale"].default_value=.001
    mesh.materials.append(mat)
    vi=mesh.attributes.new("makehuman_vertex_id","INT","POINT")
    for x,i in zip(vi.data,data["source_vertex_ids"]):x.value=i
    fi=mesh.attributes.new("makehuman_body_face_id","INT","FACE")
    for x,i in zip(fi.data,range(len(mesh.polygons))):x.value=i
    bpy.ops.wm.save_as_mainfile(filepath=str(a.out.resolve()),compress=True)
    report={"protocol":"forge.inferred-body/1","source_scene_sha256":sha(a.scene),
      "output_sha256":sha(a.out),"source_commit":pins["commit"],
      "vertices":len(mesh.vertices),"faces":len(mesh.polygons),
      "visible_mask_vertices":int(data["visible_mask"].sum()),
      "radial_scale":data["radial_scale"],"projection":data["nearest_projection"],"wardrobe":wardrobe,
      "identity":"VISIBLE_SCAN_RETAINED_HIDDEN_BODY_INFERRED",
      "collision":"FAIL_NOT_CERTIFIED","physical":"FAIL_NOT_CAPTURED"}
    a.report.write_text(json.dumps(report,indent=2)+"\n")
    print("BODY",json.dumps(report))

if __name__=="__main__":main()
