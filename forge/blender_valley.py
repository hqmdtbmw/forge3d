"""Cycles reference backend for forge.world. Run with Blender's Python.

All terrain, water and vegetation are editable separate objects.  The source
asset closure is external and hash-pinned.  No photo is used as a backdrop.
"""
import argparse, json, math, os, sys, time, hashlib
from pathlib import Path
import bpy
import numpy as np
from mathutils import Vector

def arguments():
    p=argparse.ArgumentParser()
    p.add_argument("--world",required=True);p.add_argument("--assets",required=True)
    p.add_argument("--out",required=True);p.add_argument("--events")
    p.add_argument("--width",type=int,default=1280);p.add_argument("--height",type=int,default=720)
    p.add_argument("--samples",type=int,default=16);p.add_argument("--threads",type=int,default=8)
    p.add_argument("--build-only",action="store_true");p.add_argument("--edit",type=float,default=0.0)
    return p.parse_args(sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else [])

A=arguments();WORLD=Path(A.world);ASSETS=Path(A.assets);OUT=Path(A.out)
OUT.parent.mkdir(parents=True,exist_ok=True)
def event(name,**kw):
    r={"event":name,"monotonic_ns":time.perf_counter_ns(),"wall_ns":time.time_ns(),**kw}
    if A.events:
        with open(A.events,"a") as f:f.write(json.dumps(r)+"\n");f.flush()
    print("FORGE_EVENT",json.dumps(r),flush=True)
event("backend_start",resolution=[A.width,A.height],samples=A.samples,device="CPU",threads=A.threads)
desc=json.loads((WORLD/"scene.json").read_text());D=np.load(WORLD/"world.npz")
bindings=desc.get("materials",{});light=desc.get("light",{})
terrain_binding=bindings.get("terrain",{})
bpy.ops.object.select_all(action="SELECT");bpy.ops.object.delete(use_global=False)
scene=bpy.context.scene
scene.render.engine="CYCLES";scene.cycles.device="CPU";scene.cycles.samples=A.samples
scene.cycles.use_denoising=False;scene.cycles.use_adaptive_sampling=True
scene.cycles.adaptive_threshold=.035;scene.cycles.max_bounces=6;scene.cycles.transparent_max_bounces=6
scene.render.threads_mode="FIXED";scene.render.threads=A.threads
scene.render.resolution_x=A.width;scene.render.resolution_y=A.height;scene.render.resolution_percentage=100
scene.render.image_settings.file_format="OPEN_EXR";scene.render.image_settings.color_mode="RGB"
scene.render.image_settings.color_depth="32"
scene.view_settings.view_transform="AgX";scene.view_settings.look="AgX - Medium High Contrast"
scene.view_settings.exposure=-.25

def mesh_object(name,coords,faces):
    me=bpy.data.meshes.new(name);me.from_pydata(coords.tolist(),[],faces.tolist());me.update()
    ob=bpy.data.objects.new(name,me);bpy.context.collection.objects.link(ob);return ob

# Direct bulk mesh construction avoids millions of Python tuple allocations.
h=D["height"].astype(np.float32);nr,nc=h.shape;w=desc["width_m"];he=desc["height_m"]
x=np.linspace(-w/2,w/2,nc,dtype=np.float32)
y=np.linspace(he/2,-he/2,nr,dtype=np.float32)
xx,yy=np.meshgrid(x,y);co=np.stack([xx,yy,h],axis=-1).reshape(-1,3)
a=(np.arange(nr-1,dtype=np.int32)[:,None]*nc+np.arange(nc-1,dtype=np.int32)[None,:]).ravel()
indices=np.stack([a,a+nc,a+nc+1,a+1],axis=1).ravel();nf=len(a)
me=bpy.data.meshes.new("USGS_3DEP_terrain");me.vertices.add(len(co));me.vertices.foreach_set("co",co.ravel())
me.loops.add(nf*4);me.loops.foreach_set("vertex_index",indices)
me.polygons.add(nf);me.polygons.foreach_set("loop_start",np.arange(nf,dtype=np.int32)*4)
me.polygons.foreach_set("loop_total",np.full(nf,4,dtype=np.int32))
me.polygons.foreach_set("use_smooth",np.ones(nf,dtype=bool))
me.update();terrain=bpy.data.objects.new("terrain / 3DEP",me);bpy.context.collection.objects.link(terrain)
# UVs for the georeferenced land-cover evidence.
uv=me.uv_layers.new(name="UTM11N")
vi=indices;uvco=np.stack([(vi%nc)/(nc-1),1-(vi//nc)/(nr-1)],axis=1).astype(np.float32)
uv.data.foreach_set("uv",uvco.ravel());del co,xx,yy,indices,a,uvco
event("terrain_mesh_ready",vertices=nr*nc,faces=nf)

def image(path,noncolor=False):
    im=bpy.data.images.load(str(path),check_existing=True)
    if noncolor:im.colorspace_settings.name="Non-Color"
    return im

def node(nt,typ,x,y):
    n=nt.nodes.new(typ);n.location=(x,y);return n

def vecscale(nt,out,scale,x,y):
    n=node(nt,"ShaderNodeVectorMath",x,y);n.operation="SCALE";nt.links.new(out,n.inputs[0]);n.inputs["Scale"].default_value=scale
    return n.outputs["Vector"]

def box_tex(nt,im,coord,x,y):
    n=node(nt,"ShaderNodeTexImage",x,y);n.image=im;n.projection="BOX";n.projection_blend=.18
    nt.links.new(coord,n.inputs["Vector"]);return n

def maprange(nt,out,lo,hi,x,y):
    n=node(nt,"ShaderNodeMapRange",x,y);n.clamp=True;nt.links.new(out,n.inputs["Value"])
    n.inputs["From Min"].default_value=lo;n.inputs["From Max"].default_value=hi
    return n.outputs["Result"]

mat=bpy.data.materials.new("terrain / slope + cover / PBR");mat.use_nodes=True;nt=mat.node_tree
bs=nt.nodes.get("Principled BSDF");bs.location=(900,100)
geo=node(nt,"ShaderNodeNewGeometry",-1200,400)
rockcoord=vecscale(nt,geo.outputs["Position"],.012,-1000,500)
groundcoord=vecscale(nt,geo.outputs["Position"],.24,-1000,100)
rdir=ASSETS/"rock_face_03/textures";gdir=ASSETS/"forest_ground_04/textures";adir=ASSETS/"aerial_grass_rock/textures"
rock=box_tex(nt,image(ASSETS/terrain_binding.get("rock","rock_face_03/textures/rock_face_03_diff_1k.jpg")),rockcoord,-750,700)
# Granite joints are tens to hundreds of metres tall, not a repeating 12 m tile.
macrovec=node(nt,"ShaderNodeVectorMath",-1100,1450);macrovec.operation="MULTIPLY"
nt.links.new(geo.outputs["Position"],macrovec.inputs[0]);macrovec.inputs[1].default_value=(.022,.022,.004)
mac=node(nt,"ShaderNodeTexNoise",-880,1450);nt.links.new(macrovec.outputs[0],mac.inputs["Vector"])
mac.inputs["Scale"].default_value=1;mac.inputs["Detail"].default_value=4
mac.inputs["Roughness"].default_value=.72;mac.inputs["Distortion"].default_value=.35
gran=node(nt,"ShaderNodeValToRGB",-640,1450)
gran.color_ramp.elements[0].position=.22;gran.color_ramp.elements[0].color=(.105,.125,.135,1)
gran.color_ramp.elements[1].position=.78;gran.color_ramp.elements[1].color=(.38,.36,.32,1)
nt.links.new(mac.outputs["Fac"],gran.inputs[0])
desat=node(nt,"ShaderNodeHueSaturation",-510,850);desat.inputs["Saturation"].default_value=.15
desat.inputs["Value"].default_value=1.2;nt.links.new(rock.outputs["Color"],desat.inputs["Color"])
granmix=node(nt,"ShaderNodeMixRGB",-230,850);granmix.inputs[0].default_value=.18
nt.links.new(gran.outputs[0],granmix.inputs[1]);nt.links.new(desat.outputs[0],granmix.inputs[2])
jv=node(nt,"ShaderNodeVectorMath",-1100,1800);jv.operation="MULTIPLY"
nt.links.new(geo.outputs["Position"],jv.inputs[0]);jv.inputs[1].default_value=(.009,.009,.0018)
joint=node(nt,"ShaderNodeTexVoronoi",-850,1800);joint.feature="DISTANCE_TO_EDGE"
nt.links.new(jv.outputs[0],joint.inputs["Vector"]);joint.inputs["Scale"].default_value=1
jr=node(nt,"ShaderNodeMapRange",-610,1800);jr.clamp=True
nt.links.new(joint.outputs["Distance"],jr.inputs["Value"]);jr.inputs["From Max"].default_value=.055
jr.inputs["To Min"].default_value=.72;jr.inputs["To Max"].default_value=1
jmix=node(nt,"ShaderNodeMixRGB",-30,950);jmix.blend_type="MULTIPLY";jmix.inputs[0].default_value=.65
nt.links.new(granmix.outputs[0],jmix.inputs[1]);nt.links.new(jr.outputs[0],jmix.inputs[2])
ground=box_tex(nt,image(ASSETS/terrain_binding.get("ground","forest_ground_04/textures/forest_ground_04_diff_1k.jpg")),groundcoord,-750,350)
grass=box_tex(nt,image(ASSETS/terrain_binding.get("grass","aerial_grass_rock/textures/aerial_grass_rock_diff_1k.jpg")),groundcoord,-750,0)
cover=node(nt,"ShaderNodeTexImage",-750,-350);cover.image=image(WORLD/"forest-mask.png",True)
uvn=node(nt,"ShaderNodeTexCoord",-1200,-350);nt.links.new(uvn.outputs["UV"],cover.inputs["Vector"])
mixg=node(nt,"ShaderNodeMixRGB",-250,150);mixg.blend_type="MIX"
nt.links.new(cover.outputs["Color"],mixg.inputs[0]);nt.links.new(grass.outputs["Color"],mixg.inputs[1]);nt.links.new(ground.outputs["Color"],mixg.inputs[2])
sep=node(nt,"ShaderNodeSeparateXYZ",-750,1050);nt.links.new(geo.outputs["Normal"],sep.inputs[0])
slope=maprange(nt,sep.outputs["Z"],.58,.88,-480,1000)
mix=node(nt,"ShaderNodeMixRGB",120,460);nt.links.new(slope,mix.inputs[0])
nt.links.new(jmix.outputs[0],mix.inputs[1]);nt.links.new(mixg.outputs[0],mix.inputs[2])
# Broad non-tiling modulation, independent of the photographic microtexture.
noise=node(nt,"ShaderNodeTexNoise",-740,-700);nt.links.new(geo.outputs["Position"],noise.inputs["Vector"])
noise.inputs["Scale"].default_value=.012;noise.inputs["Detail"].default_value=4;noise.inputs["Roughness"].default_value=.72
ramp=node(nt,"ShaderNodeValToRGB",-260,-420);ramp.color_ramp.elements[0].color=(.55,.58,.53,1)
ramp.color_ramp.elements[1].color=(1.12,1.08,.99,1);nt.links.new(noise.outputs["Fac"],ramp.inputs[0])
mul=node(nt,"ShaderNodeMixRGB",380,430);mul.blend_type="MULTIPLY";mul.inputs[0].default_value=.56
nt.links.new(mix.outputs[0],mul.inputs[1]);nt.links.new(ramp.outputs[0],mul.inputs[2]);nt.links.new(mul.outputs[0],bs.inputs["Base Color"])
bs.inputs["Roughness"].default_value=terrain_binding.get("roughness",.83);bs.inputs["Specular IOR Level"].default_value=.28
# Multi-scale relief from the scanned surface plus fine-grain noise.
fine=node(nt,"ShaderNodeTexNoise",-270,-800);nt.links.new(geo.outputs["Position"],fine.inputs["Vector"])
fine.inputs["Scale"].default_value=3.8;fine.inputs["Detail"].default_value=3
bump1=node(nt,"ShaderNodeBump",150,-270);bump1.inputs["Strength"].default_value=.32;bump1.inputs["Distance"].default_value=2.8
nt.links.new(mac.outputs["Fac"],bump1.inputs["Height"])
bump2=node(nt,"ShaderNodeBump",600,-120);bump2.inputs["Strength"].default_value=.23;bump2.inputs["Distance"].default_value=.018
nt.links.new(fine.outputs["Fac"],bump2.inputs["Height"]);nt.links.new(bump1.outputs["Normal"],bump2.inputs["Normal"])
nt.links.new(bump2.outputs["Normal"],bs.inputs["Normal"]);terrain.data.materials.append(mat)

water=mesh_object("water / NHD river surface",D["water_vertices"],D["water_faces"])
for p in water.data.polygons:p.use_smooth=True
wm=bpy.data.materials.new("river / moving Fresnel surface");wm.use_nodes=True
nt=wm.node_tree;bs=nt.nodes.get("Principled BSDF")
bs.inputs["Base Color"].default_value=(.55,.68,.59,1)
bs.inputs["Roughness"].default_value=bindings.get("water",{}).get("roughness",.065)
bs.inputs["IOR"].default_value=bindings.get("water",{}).get("ior",1.333)
bs.inputs["Transmission Weight"].default_value=1
pos=node(nt,"ShaderNodeNewGeometry",-800,0);stretch=node(nt,"ShaderNodeVectorMath",-600,0)
stretch.operation="MULTIPLY";nt.links.new(pos.outputs["Position"],stretch.inputs[0]);stretch.inputs[1].default_value=(.28,1.8,1)
wn=node(nt,"ShaderNodeTexNoise",-360,0);nt.links.new(stretch.outputs[0],wn.inputs["Vector"])
wn.inputs["Scale"].default_value=1.3;wn.inputs["Detail"].default_value=3.5;wn.inputs["Roughness"].default_value=.62
wb=node(nt,"ShaderNodeBump",-100,0);wb.inputs["Strength"].default_value=.36;wb.inputs["Distance"].default_value=.095
nt.links.new(wn.outputs["Fac"],wb.inputs["Height"]);nt.links.new(wb.outputs["Normal"],bs.inputs["Normal"])
water.data.materials.append(wm)
event("terrain_water_ready",water_vertices=len(D["water_vertices"]))

# Linked library meshes: genuine scanned/reference vegetation, with LOD retained.
fir=ASSETS/bindings.get("trees",{}).get("asset","fir_full/fir_tree_01_1k.blend")
names=[f"fir_tree_01_{v}_LOD{lod}" for lod in (1,2) for v in "abc"]
with bpy.data.libraries.load(str(fir),link=False) as (src,dst):
    missing=set(names)-set(src.objects)
    if missing:raise RuntimeError("missing tree variants: "+str(missing))
    dst.objects=list(names)
loaded={o.name:o for o in dst.objects}
for im in bpy.data.images:
    if im.filepath and im.filepath.startswith("//"):
        path=fir.parent/im.filepath[2:]
        if not path.exists():raise RuntimeError("missing tree texture: "+str(path))
        im.filepath=str(path);im.reload()
tree_collections={}
for name,o in loaded.items():
    col=bpy.data.collections.new("asset / "+name)
    o.location=(0,0,0);col.objects.link(o);tree_collections[name]=col

# Load CC0 glTF assets into unlinked collections so only instances are rendered.
def imported_collection(path,label):
    bpy.ops.object.select_all(action="DESELECT")
    bpy.ops.import_scene.gltf(filepath=str(path))
    objs=list(bpy.context.selected_objects);col=bpy.data.collections.new("asset / "+label)
    for o in objs:
        for old in list(o.users_collection):old.objects.unlink(o)
        col.objects.link(o)
    if not objs:raise RuntimeError("empty asset "+label)
    return col
broadfile=ASSETS/bindings.get("broadleaf",{}).get("asset","tree_small_full/tree_small_02_1k.blend")
with bpy.data.libraries.load(str(broadfile),link=False) as (src,dst):
    dst.objects=["tree_small_02_LOD1"]
broadobj=dst.objects[0];broadobj.location=(0,0,0)
broadcol=bpy.data.collections.new("asset / riparian broadleaf");broadcol.objects.link(broadobj)
for im in bpy.data.images:
    if im.filepath and im.filepath.startswith("//"):
        path=broadfile.parent/im.filepath[2:]
        if not path.exists():raise RuntimeError("missing broadleaf texture: "+str(path))
        im.filepath=str(path);im.reload()
rockcol=imported_collection(ASSETS/bindings.get("rocks",{}).get("asset","rock_moss_set_01/rock_moss_set_01.gltf"),"moss rocks")
grasscol=imported_collection(ASSETS/bindings.get("grass",{}).get("asset","grass_medium_01/grass_medium_01.gltf"),"forest grass")
ferncol=imported_collection(ASSETS/bindings.get("ferns",{}).get("asset","fern_02/fern_02.gltf"),"forest fern")

def scatter(name,pts,col,scale_factor=1):
    if not len(pts):return
    mesh=bpy.data.meshes.new(name+" points");mesh.vertices.add(len(pts))
    coords=np.asarray(pts[:,:3],dtype=np.float32);mesh.vertices.foreach_set("co",coords.ravel());mesh.update()
    rot=mesh.attributes.new("rotation","FLOAT_VECTOR","POINT")
    rv=np.zeros((len(pts),3),np.float32);rv[:,2]=pts[:,3];rot.data.foreach_set("vector",rv.ravel())
    sc=mesh.attributes.new("scale","FLOAT_VECTOR","POINT")
    sv=np.repeat((pts[:,4]*scale_factor)[:,None],3,axis=1).astype(np.float32);sc.data.foreach_set("vector",sv.ravel())
    obj=bpy.data.objects.new(name,mesh);bpy.context.collection.objects.link(obj)
    ng=bpy.data.node_groups.new(name+" / instance compiler","GeometryNodeTree")
    ng.interface.new_socket(name="Geometry",in_out="INPUT",socket_type="NodeSocketGeometry")
    ng.interface.new_socket(name="Geometry",in_out="OUTPUT",socket_type="NodeSocketGeometry")
    ni=ng.nodes.new("NodeGroupInput");no=ng.nodes.new("NodeGroupOutput")
    mp=ng.nodes.new("GeometryNodeMeshToPoints");mp.mode="VERTICES";ng.links.new(ni.outputs["Geometry"],mp.inputs["Mesh"])
    ci=ng.nodes.new("GeometryNodeCollectionInfo");ci.inputs["Collection"].default_value=col
    ins=ng.nodes.new("GeometryNodeInstanceOnPoints")
    ng.links.new(mp.outputs["Points"],ins.inputs["Points"]);ng.links.new(ci.outputs["Instances"],ins.inputs["Instance"])
    for key,socket in [("rotation","Rotation"),("scale","Scale")]:
        na=ng.nodes.new("GeometryNodeInputNamedAttribute");na.data_type="FLOAT_VECTOR";na.inputs["Name"].default_value=key
        ng.links.new(na.outputs["Attribute"],ins.inputs[socket])
    ng.links.new(ins.outputs["Instances"],no.inputs["Geometry"])
    mod=obj.modifiers.new("editable instancing","NODES");mod.node_group=ng

trees=D["trees"]
for v,letter in enumerate("abc"):
    for lod,sel in [(1,trees[:,6]<190),(2,trees[:,6]>=190)]:
        subset=trees[(trees[:,5].astype(int)==v)&sel]
        scatter(f"forest / {letter} / LOD{lod}",subset,tree_collections[f"fir_tree_01_{letter}_LOD{lod}"])
scatter("understory / grass",D["grass"],grasscol,.65)
scatter("understory / ferns",D["ferns"],ferncol,.75)
scatter("riparian / broadleaf",D["broadleaf"],broadcol)
for v,letter in enumerate("abc"):
    subset=D["young"][D["young"][:,5].astype(int)==v]
    scatter("young forest / "+letter,subset,tree_collections[f"fir_tree_01_{letter}_LOD2"])
scatter("geology / moss rocks",D["rocks"],rockcol,.65)
event("instances_ready",trees=len(trees),grass=len(D["grass"]),rocks=len(D["rocks"]))

# Camera and physically based sky/sun. The sun is a separate finite source.
camdata=bpy.data.cameras.new("camera / 30mm");cam=bpy.data.objects.new("camera / valley bank",camdata)
bpy.context.collection.objects.link(cam);cam.location=desc["camera"]["position"]
cam.rotation_euler=(Vector(desc["camera"]["look_at"])-cam.location).to_track_quat("-Z","Y").to_euler()
camdata.lens=desc["camera"]["lens_mm"];camdata.clip_end=80000;scene.camera=cam
world=bpy.data.worlds.new("Nishita sky / high valley");scene.world=world;world.use_nodes=True
nt=world.node_tree;bg=nt.nodes.get("Background")
sky=nt.nodes.new("ShaderNodeTexSky");sky.sky_type="NISHITA";sky.sun_disc=False
sky.sun_elevation=math.radians(light.get("sun_elevation_deg",30))
sky.sun_rotation=math.radians(light.get("sun_rotation_deg",225))
sky.altitude=light.get("altitude_m",1200);sky.air_density=light.get("air_density",1)
sky.dust_density=light.get("dust_density",1.1);sky.ozone_density=light.get("ozone_density",1)
nt.links.new(sky.outputs["Color"],bg.inputs["Color"]);bg.inputs["Strength"].default_value=light.get("sky_strength",.60)
sd=bpy.data.lights.new("sun / key","SUN");sd.energy=light.get("sun_strength",3.4)
sd.angle=math.radians(light.get("sun_angular_diameter_deg",.65))
sun=bpy.data.objects.new("sun / key",sd);bpy.context.collection.objects.link(sun)
el=math.radians(light.get("sun_elevation_deg",30));az=math.radians(light.get("sun_rotation_deg",225))
sun.rotation_euler=Vector((-math.cos(el)*math.cos(az),-math.cos(el)*math.sin(az),-math.sin(el))).to_track_quat("-Z","Y").to_euler()
# High, optically thin cloud layer: world-space, perspective-correct and
# independent of the terrain. No sky photo is used as a background.
bpy.ops.mesh.primitive_plane_add(size=100000,location=(0,0,2900))
cloud=bpy.context.object;cloud.name="atmosphere / high thin cloud layer"
cloud.visible_shadow=False;cloud.visible_diffuse=False
cm=bpy.data.materials.new("atmosphere / cirrus");cm.use_nodes=True;cloud.data.materials.append(cm)
ct=cm.node_tree;ct.nodes.clear()
cg=ct.nodes.new("ShaderNodeNewGeometry")
cn=ct.nodes.new("ShaderNodeTexNoise");ct.links.new(cg.outputs["Position"],cn.inputs["Vector"])
cn.inputs["Scale"].default_value=.00065;cn.inputs["Detail"].default_value=6
cn.inputs["Roughness"].default_value=.67;cn.inputs["Distortion"].default_value=.38
cr=ct.nodes.new("ShaderNodeValToRGB");cr.color_ramp.elements[0].position=.49
cr.color_ramp.elements[0].color=(0,0,0,1);cr.color_ramp.elements[1].position=.71
cr.color_ramp.elements[1].color=(.74,.74,.74,1);ct.links.new(cn.outputs["Fac"],cr.inputs[0])
tr=ct.nodes.new("ShaderNodeBsdfTransparent")
em=ct.nodes.new("ShaderNodeEmission");em.inputs["Color"].default_value=(.78,.84,.92,1);em.inputs["Strength"].default_value=1.15
cmix=ct.nodes.new("ShaderNodeMixShader");ct.links.new(cr.outputs[0],cmix.inputs[0])
ct.links.new(tr.outputs[0],cmix.inputs[1]);ct.links.new(em.outputs[0],cmix.inputs[2])
cout=ct.nodes.new("ShaderNodeOutputMaterial");ct.links.new(cmix.outputs[0],cout.inputs["Surface"])
# Exponential aerial perspective on finite surfaces; sky is left unchanged.
scene.view_layers[0].use_pass_z=True;scene.use_nodes=True;nt=scene.node_tree;nt.nodes.clear()
rl=nt.nodes.new("CompositorNodeRLayers");rl.location=(-700,0)
mul=nt.nodes.new("CompositorNodeMath");mul.operation="MULTIPLY";mul.inputs[1].default_value=-.00010
nt.links.new(rl.outputs["Depth"],mul.inputs[0])
ex=nt.nodes.new("CompositorNodeMath");ex.operation="EXPONENT";nt.links.new(mul.outputs[0],ex.inputs[0])
sub=nt.nodes.new("CompositorNodeMath");sub.operation="SUBTRACT";sub.inputs[0].default_value=1;nt.links.new(ex.outputs[0],sub.inputs[1])
finite=nt.nodes.new("CompositorNodeMath");finite.operation="LESS_THAN";finite.inputs[1].default_value=1e6;nt.links.new(rl.outputs["Depth"],finite.inputs[0])
factor=nt.nodes.new("CompositorNodeMath");factor.operation="MULTIPLY";nt.links.new(sub.outputs[0],factor.inputs[0]);nt.links.new(finite.outputs[0],factor.inputs[1])
mix=nt.nodes.new("CompositorNodeMixRGB");mix.blend_type="MIX";mix.inputs[2].default_value=(.40,.52,.62,1)
nt.links.new(factor.outputs[0],mix.inputs[0]);nt.links.new(rl.outputs["Image"],mix.inputs[1])
comp=nt.nodes.new("CompositorNodeComposite");nt.links.new(mix.outputs[0],comp.inputs[0])
scene.view_layers[0].use_pass_normal=True;scene.view_layers[0].use_pass_diffuse_color=True
# Export independent guides for the external Open Image Denoise backend.
for label,socket in [("normal","Normal"),("albedo","DiffCol")]:
    fo=nt.nodes.new("CompositorNodeOutputFile");fo.base_path=str(OUT.parent)
    fo.format.file_format="OPEN_EXR";fo.format.color_mode="RGB";fo.format.color_depth="32"
    fo.file_slots[0].path=OUT.stem+"-"+label+"-"
    nt.links.new(rl.outputs[socket],fo.inputs[0])
event("scene_ready",objects=len(bpy.data.objects),materials=len(bpy.data.materials),images=len(bpy.data.images))
if A.build_only:
    event("build_only_end")
else:
    event("render_start")
    scene.render.filepath=str(OUT);bpy.ops.render.render(write_still=True)
    event("render_end",bytes=OUT.stat().st_size,sha256=hashlib.sha256(OUT.read_bytes()).hexdigest())
