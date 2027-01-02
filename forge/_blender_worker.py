"""Fixed Blender-side worker. Invoked only by forge.blender_adapter.

No caller-supplied Python is executed. Coordinates from legacy FORGE scenes
are Y-up; Blender is Z-up. Hidden construction operands remain in the .blend.
"""
import hashlib
import json
import math
from pathlib import Path
import sys

import bpy
from mathutils import Matrix, Vector


def canon(x):
    return json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode()


def xyz(v):
    return (v[0],-v[2],v[1])


def mesh_for(n):
    p,kind=n["params"],n["kind"]
    vertices=[];faces=[];smooth=False
    if kind in ("mesh","surface"):
        vertices=p["vertices"];faces=p["triangles"]
    elif kind=="box":
        c=p["center"];h=[v/2 for v in p["size"]]
        signs=[(-1,-1,-1),(1,-1,-1),(1,1,-1),(-1,1,-1),
               (-1,-1,1),(1,-1,1),(1,1,1),(-1,1,1)]
        vertices=[[c[i]+s[i]*h[i] for i in range(3)] for s in signs]
        faces=[(0,3,2,1),(4,5,6,7),(0,1,5,4),(3,7,6,2),(0,4,7,3),(1,2,6,5)]
    elif kind=="sphere":
        c=p["center"];r=p["radius"];lon=64;lat=32;smooth=True
        vertices=[[c[0],c[1]+r,c[2]]]
        for j in range(1,lat):
            th=math.pi*j/lat
            for i in range(lon):
                ph=math.tau*i/lon
                vertices.append([c[0]+r*math.sin(th)*math.cos(ph),
                                 c[1]+r*math.cos(th),c[2]+r*math.sin(th)*math.sin(ph)])
        bottom=len(vertices);vertices.append([c[0],c[1]-r,c[2]])
        for i in range(lon):
            k=(i+1)%lon
            faces.append((0,1+k,1+i))
            for j in range(lat-2):
                a=1+j*lon+i;b=1+j*lon+k
                faces.append((a,b,b+lon,a+lon))
            a=1+(lat-2)*lon+i;b=1+(lat-2)*lon+k
            faces.append((a,b,bottom))
    elif kind=="cylinder":
        c=p["center"];r=p["radius"];half=p["height"]/2;nside=64
        for y in (-half,half):
            for i in range(nside):
                ph=math.tau*i/nside
                vertices.append([c[0]+r*math.cos(ph),c[1]+y,c[2]+r*math.sin(ph)])
        for i in range(nside):
            k=(i+1)%nside
            faces.append((i,nside+i,nside+k,k))
        faces.append(tuple(range(nside)))
        faces.append(tuple(range(2*nside-1,nside-1,-1)))
    else:
        raise ValueError("unsupported primitive")
    mesh=bpy.data.meshes.new("FORGE mesh "+n["id"])
    mesh.from_pydata([xyz(v) for v in vertices],[],faces)
    if mesh.validate(verbose=False,clean_customdata=False):
        raise ValueError("Blender corrected invalid primitive "+n["id"])
    mesh.update()
    mesh.materials.append(bpy.data.materials.new("FORGE unassigned"))
    if smooth:
        for p in mesh.polygons:p.use_smooth=True
    elif kind=="cylinder":
        for p in list(mesh.polygons)[:64]:p.use_smooth=True
    return mesh


def run(plan,out):
    if bpy.app.version < (4,0,0):
        raise RuntimeError("Blender 4.0 or newer is required")
    if hashlib.sha256(canon(plan["payload"])).hexdigest()!=plan["plan_hash"]:
        raise ValueError("plan hash mismatch")
    p=plan["payload"]
    if p["protocol"]!="forge.blender-plan/1":
        raise ValueError("unsupported plan protocol")
    nodes={}
    kinds={"solid.define":{"sphere","box","cylinder","mesh","union","intersection","difference"},
           "surface.define":{"surface"},
           "material.define":{"material"},"instance.place":{"instance"},"group.define":{"group"}}
    for a in p["actions"]:
        if set(a)!={"op","id","kind","params","inputs"} or a["op"] not in kinds:
            raise ValueError("invalid typed action")
        if a["kind"] not in kinds[a["op"]] or a["id"] in nodes or any(i not in nodes for i in a["inputs"]):
            raise ValueError("invalid action order or type")
        nodes[a["id"]]=a
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene=bpy.context.scene
    if scene is None:
        scene=bpy.data.scenes.new("FORGE")
        bpy.context.window.scene=scene
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o,do_unlink=True)
    mesh_cache={};material_mesh_cache={};materials={};visible={}
    def link(o):
        scene.collection.objects.link(o)
        return o
    def material(key):
        if key not in materials:
            n=nodes[key]
            if n["kind"]!="material":raise ValueError("expected material")
            m=bpy.data.materials.new("FORGE "+key)
            m["forge:id"]=key
            m.diffuse_color=(*n["params"]["albedo"],1)
            m.use_nodes=True
            bs=m.node_tree.nodes.get("Principled BSDF")
            bs.inputs["Base Color"].default_value=(*n["params"]["albedo"],1)
            bs.inputs["Roughness"].default_value=.5
            materials[key]=m
        return materials[key]
    def hidden(o):
        o.hide_render=True
        o.hide_set(True)
        return o
    def solid(key,translation,instance):
        n=nodes[key];kind=n["kind"]
        if kind in ("sphere","box","cylinder","mesh","surface"):
            if key not in mesh_cache:mesh_cache[key]=mesh_for(n)
            o=link(bpy.data.objects.new("FORGE "+key,mesh_cache[key]))
            o.location=xyz(translation)
        elif kind in ("union","intersection","difference"):
            left=hidden(solid(n["inputs"][0],translation,instance))
            right=hidden(solid(n["inputs"][1],translation,instance))
            o=left.copy()
            link(o)
            o.hide_render=False
            o.hide_set(False)
            mod=o.modifiers.new("FORGE "+key,"BOOLEAN")
            mod.operation={"union":"UNION","intersection":"INTERSECT","difference":"DIFFERENCE"}[kind]
            mod.solver="EXACT";mod.object=right
        else:
            raise ValueError("expected solid")
        o["forge:geometry_id"]=key
        o["forge:instance_id"]=instance
        o["forge:source_hash"]=p["source_hash"]
        return o
    seen=set()
    def place(key):
        if key in seen:return
        seen.add(key)
        n=nodes[key]
        if n["kind"]=="group":
            for child in n["inputs"]:place(child)
        elif n["kind"]=="instance":
            g,m=n["inputs"]
            o=solid(g,n["params"]["translation"],key)
            o["forge:id"]=key
            o["forge:material_id"]=m
            # glTF exporters may ignore object-linked material overrides.
            # Share a material-bound mesh per (source mesh, semantic material).
            binding=(o.data.as_pointer(),m)
            if binding not in material_mesh_cache:
                mesh=o.data.copy()
                mesh.materials[0]=material(m)
                material_mesh_cache[binding]=mesh
            o.data=material_mesh_cache[binding]
            visible[key]=o
        else:raise ValueError("output must be group or instance")
    for key in p["outputs"]:place(key)
    cam=p["camera"]; cfg=p["config"]
    data=bpy.data.cameras.new("FORGE camera")
    camera=link(bpy.data.objects.new("FORGE camera",data))
    camera.location=xyz(cam["position"])
    z=(Vector(xyz(cam["position"]))-Vector(xyz(cam["look_at"]))).normalized()
    x=Vector(xyz(cam["up"])).cross(z).normalized()
    y=z.cross(x).normalized()
    camera.rotation_euler=Matrix((x,y,z)).transposed().to_euler()
    data.sensor_fit="VERTICAL"
    data.lens=data.sensor_height/(2*math.tan(math.radians(cam["fov_deg"])/2))
    scene.camera=camera
    world=bpy.data.worlds.new("FORGE environment") if scene.world is None else scene.world
    scene.world=world;world.use_nodes=True
    bg=world.node_tree.nodes.get("Background")
    bg.inputs["Color"].default_value=(*p["environment"],1)
    bg.inputs["Strength"].default_value=1
    scene.render.engine="CYCLES";scene.cycles.device="CPU"
    scene.cycles.samples=cfg["samples"];scene.cycles.seed=0
    scene.cycles.use_denoising=False
    scene.render.threads_mode="FIXED";scene.render.threads=1
    scene.render.resolution_x=cfg["width"];scene.render.resolution_y=cfg["height"]
    scene.render.resolution_percentage=100
    frame=data.view_frame(scene=scene)
    slopes=[v.y/-v.z for v in frame]
    vertical_fov=math.degrees(math.atan(max(slopes))-math.atan(min(slopes)))
    if abs(vertical_fov-cam["fov_deg"])>1e-4:
        raise ValueError("Blender camera vertical field of view differs from source")
    scene.render.image_settings.file_format="PNG"
    scene.render.image_settings.color_mode="RGBA"
    scene.render.film_transparent=True
    scene.view_settings.view_transform="Standard"
    scene.view_settings.exposure=0
    scene.view_settings.gamma=1
    bpy.context.view_layer.update()
    deps=bpy.context.evaluated_depsgraph_get()
    inventory=[]
    for key,o in sorted(visible.items()):
        ev=o.evaluated_get(deps)
        me=ev.to_mesh()
        try:
            inventory.append({"id":key,"vertices":len(me.vertices),"polygons":len(me.polygons)})
        finally:ev.to_mesh_clear()
    hits=[]
    for q in p["probes"]:
        o=visible[q["instance"]].evaluated_get(deps)
        # ray_cast is in object coordinates. The host supplies local FORGE rays.
        ok,loc,normal,index=o.ray_cast(Vector(xyz(q["origin"])),Vector(xyz(q["direction"])))
        hits.append(float((loc-Vector(xyz(q["origin"]))).length) if ok else None)
    out=Path(out)
    if "blend" in cfg["artifacts"]:
        bpy.ops.wm.save_as_mainfile(filepath=str(out/"scene.blend"),check_existing=False)
    if "glb" in cfg["artifacts"]:
        bpy.ops.object.select_all(action="DESELECT")
        for o in visible.values():o.select_set(True)
        bpy.context.view_layer.objects.active=next(iter(visible.values()))
        bpy.ops.export_scene.gltf(filepath=str(out/"scene.glb"),export_format="GLB",
            use_selection=True,export_apply=True,export_extras=True)
    if "png" in cfg["artifacts"]:
        scene.render.filepath=str(out/"render.png")
        bpy.ops.render.render(write_still=True)
    return {"protocol":"forge.blender-worker/1","plan_hash":plan["plan_hash"],
            "source_hash":p["source_hash"],"blender_version":bpy.app.version_string,
            "vertical_fov_deg":vertical_fov,
            "instances":inventory,"probe_hits":hits,"artifacts":cfg["artifacts"]}


if __name__=="__main__":
    args=sys.argv[sys.argv.index("--")+1:]
    request,out=args
    plan=json.loads(Path(request).read_text(encoding="utf-8"))
    result=run(plan,out)
    (Path(out)/"worker.json").write_bytes(canon(result))
