"""Blender-only worker for typed static PBR plans. No source code execution."""
import hashlib
import json
import math
from pathlib import Path
import sys
import numpy as np
import bpy
from mathutils import Vector,Matrix
from bpy_extras.object_utils import world_to_camera_view


def sha(raw):return hashlib.sha256(raw).hexdigest()
def canonical(x):return json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode()
def xyz(v):return (float(v[0]),-float(v[2]),float(v[1]))
def asset(root,name,expected):
    if not isinstance(name,str) or Path(name).name!=name:raise ValueError("invalid asset name")
    p=root/"assets"/name
    if p.is_symlink() or sha(p.read_bytes())!=expected:raise ValueError("asset hash mismatch")
    return p


def make_material(root,name,p,vertex_color=False):
    m=bpy.data.materials.new(name);m.use_nodes=True;m.use_backface_culling=not p["double_sided"]
    tree=m.node_tree;tree.nodes.clear()
    bs=tree.nodes.new("ShaderNodeBsdfPrincipled");out=tree.nodes.new("ShaderNodeOutputMaterial")
    tree.links.new(bs.outputs["BSDF"],out.inputs["Surface"])
    def val(socket,value):socket.default_value=value
    def multiply(socket,factor):
        if factor==1:return socket
        n=tree.nodes.new("ShaderNodeMath");n.operation="MULTIPLY"
        tree.links.new(socket,n.inputs[0]);n.inputs[1].default_value=factor
        return n.outputs[0]
    def color_mul(socket,factor):
        if all(x==1 for x in factor):return socket
        n=tree.nodes.new("ShaderNodeMixRGB");n.blend_type="MULTIPLY";n.inputs[0].default_value=1
        tree.links.new(socket,n.inputs[1]);n.inputs[2].default_value=(*factor,1)
        return n.outputs[0]
    tex={}
    for slot in p["slots"]:
        role=slot["role"];filename=slot["image"]
        path=root/"assets"/filename
        im=bpy.data.images.load(str(path),check_existing=False)
        im.colorspace_settings.name="sRGB" if role in ("base_color","emissive") else "Non-Color"
        node=tree.nodes.new("ShaderNodeTexImage");node.image=im;node.interpolation="Linear"
        node.extension={10497:"REPEAT",33071:"EXTEND",33648:"MIRROR"}[slot["sampler"]["wrap_s"]]
        uv=tree.nodes.new("ShaderNodeUVMap");uv.uv_map="UVMap"+("_"+str(slot["texcoord"]) if slot["texcoord"] else "")
        tree.links.new(uv.outputs["UV"],node.inputs["Vector"]);tex[role]=node
    val(bs.inputs["Base Color"],p["base_color"])
    val(bs.inputs["Metallic"],p["metallic"]);val(bs.inputs["Roughness"],p["roughness"])
    base=color_mul(tex["base_color"].outputs["Color"],p["base_color"][:3]) if "base_color" in tex else None
    vc=None
    if vertex_color:
        vc=tree.nodes.new("ShaderNodeVertexColor");vc.layer_name="ForgeColor"
        if base is None:
            base=color_mul(vc.outputs["Color"],p["base_color"][:3])
        else:
            mix=tree.nodes.new("ShaderNodeMixRGB");mix.blend_type="MULTIPLY";mix.inputs[0].default_value=1
            tree.links.new(base,mix.inputs[1]);tree.links.new(vc.outputs["Color"],mix.inputs[2]);base=mix.outputs[0]
    if base is not None:tree.links.new(base,bs.inputs["Base Color"])
    if p["alpha_mode"]!="OPAQUE":
        alpha=tex["base_color"].outputs["Alpha"] if "base_color" in tex else None
        if vc is not None:
            if alpha is None:alpha=vc.outputs["Alpha"]
            else:
                mix=tree.nodes.new("ShaderNodeMath");mix.operation="MULTIPLY"
                tree.links.new(alpha,mix.inputs[0]);tree.links.new(vc.outputs["Alpha"],mix.inputs[1]);alpha=mix.outputs[0]
        if alpha is not None:alpha=multiply(alpha,p["base_color"][3])
        if p["alpha_mode"]=="MASK":
            n=tree.nodes.new("ShaderNodeMath");n.operation="LESS_THAN"
            if alpha is None:n.inputs[0].default_value=p["base_color"][3]
            else:tree.links.new(alpha,n.inputs[0])
            n.inputs[1].default_value=p["alpha_cutoff"]
            inv=tree.nodes.new("ShaderNodeMath");inv.operation="SUBTRACT"
            inv.inputs[0].default_value=1;tree.links.new(n.outputs[0],inv.inputs[1]);alpha=inv.outputs[0]
        if alpha is None:val(bs.inputs["Alpha"],p["base_color"][3])
        else:tree.links.new(alpha,bs.inputs["Alpha"])
    if "metal_rough" in tex:
        sep=tree.nodes.new("ShaderNodeSeparateColor");tree.links.new(tex["metal_rough"].outputs["Color"],sep.inputs["Color"])
        tree.links.new(multiply(sep.outputs["Blue"],p["metallic"]),bs.inputs["Metallic"])
        tree.links.new(multiply(sep.outputs["Green"],p["roughness"]),bs.inputs["Roughness"])
    if "normal" in tex:
        normal=tree.nodes.new("ShaderNodeNormalMap");normal.inputs["Strength"].default_value=p["normal_scale"]
        normal.uv_map="UVMap"+("_"+str(next(s["texcoord"] for s in p["slots"] if s["role"]=="normal"))
                              if next(s["texcoord"] for s in p["slots"] if s["role"]=="normal") else "")
        tree.links.new(tex["normal"].outputs["Color"],normal.inputs["Color"])
        tree.links.new(normal.outputs["Normal"],bs.inputs["Normal"])
    val(bs.inputs["Emission Color"],(*p["emissive"],1));val(bs.inputs["Emission Strength"],1.)
    if "emissive" in tex:
        tree.links.new(color_mul(tex["emissive"].outputs["Color"],p["emissive"]),bs.inputs["Emission Color"])
    # glTF AO is an auxiliary material output; it is not multiplied into
    # direct lighting. Preserve it as a named node group, as glTF import does.
    if "occlusion" in tex:
        sep=tree.nodes.new("ShaderNodeSeparateColor");tree.links.new(tex["occlusion"].outputs["Color"],sep.inputs["Color"])
        group=bpy.data.node_groups.new("glTF Occlusion","ShaderNodeTree")
        group.interface.new_socket(name="Occlusion",in_out="INPUT",socket_type="NodeSocketFloat")
        node=tree.nodes.new("ShaderNodeGroup");node.node_tree=group
        occ=sep.outputs["Red"]
        if p["occlusion_strength"]!=1:
            mix=tree.nodes.new("ShaderNodeMath");mix.operation="MULTIPLY_ADD"
            tree.links.new(occ,mix.inputs[0]);mix.inputs[1].default_value=p["occlusion_strength"]
            mix.inputs[2].default_value=1-p["occlusion_strength"];occ=mix.outputs[0]
        tree.links.new(occ,node.inputs["Occlusion"])
        node["forge:strength"]=p["occlusion_strength"]
    return m


def canonical_scene(root,p):
    mats={};meshes={};colored=set()
    for key,desc in p["geometries"].items():
        path=asset(root,desc["file"],desc["sha256"])
        with np.load(path,allow_pickle=False) as a:
            positions=a["positions"];faces=a["triangles"]
            mesh=bpy.data.meshes.new(key)
            mesh.from_pydata([xyz(v) for v in positions],[],faces.tolist());mesh.update()
            for f in mesh.polygons:f.use_smooth=True
            if "NORMAL" in a:
                mesh.normals_split_custom_set_from_vertices([xyz(v) for v in a["NORMAL"]])
            if "TANGENT" in a:
                t=a["TANGENT"]
                attr=mesh.attributes.new("forge_tangent","FLOAT_VECTOR","POINT")
                attr.data.foreach_set("vector",np.asarray([xyz(v) for v in t],dtype=np.float32).reshape(-1))
                sign=mesh.attributes.new("forge_tangent_sign","FLOAT","POINT")
                sign.data.foreach_set("value",t[:,3].astype(np.float32))
            if "COLOR_0" in a:
                colors=a["COLOR_0"].astype(np.float32)
                if colors.shape[1]==3:colors=np.column_stack((colors,np.ones(len(colors),dtype=np.float32)))
                layer=mesh.color_attributes.new(name="ForgeColor",type="FLOAT_COLOR",domain="POINT")
                layer.data.foreach_set("color",colors.reshape(-1));colored.add(key)
            for k in a.files:
                if not k.startswith("TEXCOORD_"):continue
                index=int(k.split("_")[-1]);layer=mesh.uv_layers.new(name="UVMap"+("_"+str(index) if index else ""))
                uv=a[k];loops=np.asarray([l.vertex_index for l in mesh.loops],dtype=int)
                coords=uv[loops].copy();coords[:,1]=1-coords[:,1]
                layer.data.foreach_set("uv",coords.astype(np.float32).reshape(-1))
            meshes[key]=mesh
    for n in p["instances"]:
        # Separate object material slots allow shared geometry with different materials.
        obj=bpy.data.objects.new(n["id"],meshes[n["geometry"]])
        bpy.context.collection.objects.link(obj);obj.location=xyz(n["translation"])
        mk=(n["material"],n["geometry"] in colored)
        if mk not in mats:mats[mk]=make_material(root,n["material"],p["materials"][n["material"]],mk[1])
        if not obj.data.materials:obj.data.materials.append(mats[mk])
        obj.material_slots[0].link="OBJECT";obj.material_slots[0].material=mats[mk]


def setup(p):
    scene=bpy.context.scene;c=p["camera"];cfg=p["config"]
    if c["mode"]=="perspective":
        cam=c["spec"];center=Vector(xyz(cam["look_at"]));eye=Vector(xyz(cam["position"]))
        scale=max((eye-center).length,1e-5)
        bpy.ops.object.camera_add(location=eye)
        camera=bpy.context.object
        z=(eye-center).normalized();x=Vector(xyz(cam["up"])).cross(z).normalized();y=z.cross(x).normalized()
        camera.rotation_euler=Matrix((x,y,z)).transposed().to_euler()
        camera.data.type="PERSP";camera.data.sensor_fit="VERTICAL"
        camera.data.lens=camera.data.sensor_height/(2*math.tan(math.radians(cam["fov_deg"])/2))
        camera.data.clip_start=c["clip"]["near_m"];camera.data.clip_end=c["clip"]["far_m"]
    elif c["mode"]=="fit-ortho":
        center=Vector(xyz(c["center"]));scale=c["scale"]
        view=Vector(xyz(c["view"])).normalized()
        bpy.ops.object.camera_add(location=center+view*(scale*3))
        camera=bpy.context.object;camera.rotation_euler=(center-camera.location).to_track_quat("-Z","Y").to_euler()
        camera.data.type="ORTHO";camera.data.ortho_scale=c["ortho"]
        camera.data.clip_start=max(1e-6,scale*1e-4);camera.data.clip_end=max(1e-4,scale*100)
    else:raise ValueError("unsupported camera mode")
    scene.camera=camera
    lighting=p["lighting"]
    if lighting["mode"]=="studio-preview":
        for offset,power,size in (((1,-2,3),2500,1.5),((-2,-1,1),1000,2),((1,2,2),1800,1.2)):
            bpy.ops.object.light_add(type="AREA",location=center+Vector(offset)*scale)
            light=bpy.context.object;light.rotation_euler=(center-light.location).to_track_quat("-Z","Y").to_euler()
            light.data.energy=power*scale*scale;light.data.shape="DISK";light.data.size=scale*size
        radiance=(.3,.3,.3);strength=.7
    elif lighting["mode"]=="uniform-radiance":
        radiance=lighting["radiance"];strength=1.
    else:raise ValueError("unsupported lighting mode")
    world=bpy.data.worlds.new("FORGE environment");world.use_nodes=True
    world.node_tree.nodes["Background"].inputs["Color"].default_value=(*radiance,1)
    world.node_tree.nodes["Background"].inputs["Strength"].default_value=strength;scene.world=world
    scene.render.engine="CYCLES";scene.cycles.device="CPU";scene.cycles.samples=cfg["samples"]
    scene.cycles.use_denoising=False;scene.cycles.use_adaptive_sampling=False;scene.cycles.seed=0
    scene.render.resolution_x=cfg["width"];scene.render.resolution_y=cfg["height"];scene.render.resolution_percentage=100
    scene.render.image_settings.file_format="PNG";scene.view_settings.view_transform="Standard"
    scene.render.film_transparent=False


def run_job(root,reference=None):
    root=Path(root)
    plan=json.loads((root/"plan.json").read_bytes());p=plan["payload"]
    if sha(canonical(p))!=plan["hash"] or p["protocol"]!="forge.blender-pbr-plan/2":
        raise ValueError("plan hash mismatch")
    if sha(Path(__file__).read_bytes())!=p["worker_sha256"]:
        raise ValueError("worker source hash mismatch")
    for filename,expected in p["textures"].items():asset(root,filename,expected)
    outputs={}
    def render(name):
        setup(p);bpy.context.scene.render.filepath=str(root/name)
        bpy.ops.render.render(write_still=True)
        outputs[name]=sha((root/name).read_bytes())
    if reference is not None:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.gltf(filepath=str(reference))
        for o in list(bpy.context.scene.objects):
            if o.type in ("CAMERA","LIGHT"):bpy.data.objects.remove(o,do_unlink=True)
        render("reference.png")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    canonical_scene(root,p);render("canonical.png")
    projected=None
    if p["camera"]["mode"]=="perspective":
        scene=bpy.context.scene
        projected=[]
        for point in p["camera"]["probe"]["points"]:
            v=world_to_camera_view(scene,scene.camera,Vector(xyz(point)))
            projected.append([v.x,1-v.y,v.z])
    (root/"worker.json").write_bytes(canonical({"plan_hash":plan["hash"],"images":outputs,
        "blender_version":bpy.app.version_string,"engine":"CYCLES_CPU","camera_projections":projected,
        "tangent_policy":"Blender derives shading tangents from UV; authored tangents retained as attributes",
        "sampler_policy":"linear sampling and renderer-managed LOD",
        "occlusion_policy":"glTF auxiliary occlusion output; not multiplied into direct light"}))

def main():
    args=sys.argv[sys.argv.index("--")+1:]
    run_job(Path(args[0]),Path(args[1]) if len(args)>1 else None)


if __name__=="__main__":main()
