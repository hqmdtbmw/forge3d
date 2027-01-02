"""Build an editable scene from a licensed real scan; NOT a realism certificate.

The source is one posed outer surface. Partitioning it does not reconstruct
occluded skin, hair, garment interiors, or a validated motion rig. Those remain
explicit failures until independently reconstructed and tested.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils import Quaternion, Vector

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from forge.human_scan import PARTS, read_obj, partition, split_part


def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


from forge.human_rig import BONES
from forge.scan_binding import cohere_bindings, regularize_bindings
from forge.scan_segmentation import segment


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--assets", type=Path, required=True)
    p.add_argument("--pins", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--action", choices=("build","edit","camera"), default="build")
    p.add_argument("--prepare-only", action="store_true", help="save the editable scene for a downstream render")
    p.add_argument("--binding-diffusion",type=int,default=0,help="opt-in source-topology weight smoothing iterations (0–300)")
    a = p.parse_args(sys.argv[sys.argv.index("--")+1:])
    if not 0<=a.binding_diffusion<=300:raise ValueError("invalid binding diffusion")
    pins = json.loads(a.pins.read_text())
    for name, expected in pins["files"].items():
        path = a.assets / name
        if path.is_symlink() or sha(path) != expected:
            raise ValueError("source digest mismatch: " + name)
    if not a.out.is_dir():
        raise ValueError("existing output directory required")
    obj = a.assets / "HSR0042-Body-011_LOD1.obj"
    texture = a.assets / "HSR0042-Body-011_LOD1_u0_v0_diffuse.png"
    with obj.open() as f:
        mesh = read_obj(f)
    groups, confidence, segmentation = segment(mesh)
    if sorted(i for ids in groups.values() for i in ids) != list(range(len(mesh.faces))):
        raise ValueError("partition is not a bijection on source faces")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    # Full source normals are shared across partition boundaries.
    source = bpy.data.meshes.new("temporary source normals")
    source.from_pydata(mesh.vertices, [], [[v for v,t in f] for f in mesh.faces])
    source.update()
    for poly in source.polygons: poly.use_smooth = True
    source.update()
    normals = [v.normal.copy() for v in source.vertices]
    bpy.data.meshes.remove(source)
    arm_data = bpy.data.armatures.new("Scan pose rig (unvalidated)")
    arm = bpy.data.objects.new("HumanRig", arm_data)
    scene.collection.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    arm.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    for name, parent, head, tail, radius in BONES:
        bone = arm_data.edit_bones.new(name)
        bone.head, bone.tail = head, tail
        if parent:
            bone.parent = arm_data.edit_bones[parent]
    bpy.ops.object.mode_set(mode="OBJECT")
    arm["semantic_id"] = "human/rig"
    arm["binding_status"] = "heuristic scan-specific; motion not certified"
    image = bpy.data.images.load(str(texture), check_existing=True)
    image.colorspace_settings.name = "sRGB"
    part_objects = {}
    for part in PARTS:
        face_ids = groups[part]
        if not face_ids: raise ValueError("empty expected part: " + part)
        source_ids, faces, uv_faces = split_part(mesh, face_ids)
        verts = [mesh.vertices[i] for i in source_ids]
        data = bpy.data.meshes.new(part + " surface")
        data.from_pydata(verts, [], faces); data.update()
        uv = data.uv_layers.new(name="ScanUV")
        for poly, corners in zip(data.polygons, uv_faces):
            poly.use_smooth = True
            for li, co in zip(poly.loop_indices, corners): uv.data[li].uv = co
        data.normals_split_custom_set_from_vertices([normals[i] for i in source_ids])
        vi = data.attributes.new("source_vertex_id", "INT", "POINT")
        for item, index in zip(vi.data, source_ids): item.value = index
        fi = data.attributes.new("source_face_id", "INT", "FACE")
        for item, index in zip(fi.data, face_ids): item.value = index
        ob = bpy.data.objects.new("Human_" + part, data)
        scene.collection.objects.link(ob)
        ob["semantic_id"] = "human/" + part
        ob["source_sha256"] = pins["files"][obj.name]
        ob["provenance"] = "observed surface partition; occluded anatomy not reconstructed"
        if part=="scan_artifact":
            ob.hide_render=True
            ob["visibility_reason"]="suspected planar scan-floor fragments; reversible mask"
        ob.parent = arm
        mod = ob.modifiers.new("Shared scan-pose rig", "ARMATURE"); mod.object = arm
        mod.use_deform_preserve_volume = True
        mat = bpy.data.materials.new("Scan_" + part); mat.use_nodes = True
        nt = mat.node_tree; bs = nt.nodes.get("Principled BSDF")
        tex = nt.nodes.new("ShaderNodeTexImage"); tex.name = "Observed colour"; tex.image = image
        nt.links.new(tex.outputs["Color"], bs.inputs["Base Color"])
        bs.inputs["Roughness"].default_value = {"body":.55,"jacket":.78,"trousers":.78,"shoes":.60,"headwear":.82,"scan_artifact":.85}[part]
        data.materials.append(mat)
        part_objects[part] = ob
    inputs={}
    for part,ob in part_objects.items():
        data=ob.data
        inputs[part]=([tuple(v.co) for v in data.vertices],
                      [tuple(e.vertices) for e in data.edges],
                      [x.value for x in data.attributes["source_vertex_id"].data])
    bindings,binding_report=cohere_bindings(inputs)
    if a.binding_diffusion:
        bindings,regularization=regularize_bindings(inputs,bindings,iterations=a.binding_diffusion)
        binding_report["regularization"]=regularization
    for part,ob in part_objects.items():
        ids,weights=bindings[part]
        ob["binding_method"]="semantic geodesics + screened shared-boundary coherence"
        vertex_groups=[ob.vertex_groups.new(name=name) for name,*_ in BONES]
        for v,(bone_ids,values) in enumerate(zip(ids,weights)):
            for bone_id,weight in zip(bone_ids,values):
                if weight>1e-6:vertex_groups[int(bone_id)].add([v],float(weight),"REPLACE")
    if a.action == "edit":
        mat = part_objects["jacket"].data.materials[0]
        nt = mat.node_tree; bs = nt.nodes.get("Principled BSDF")
        old = bs.inputs["Base Color"].links[0].from_socket
        mix = nt.nodes.new("ShaderNodeMixRGB"); mix.name = "Reversible jacket tint"
        mix.blend_type = "MULTIPLY"; mix.inputs[0].default_value = 1
        mix.inputs[2].default_value = (.55,.75,1.,1)
        nt.links.new(old,mix.inputs[1]); nt.links.new(mix.outputs[0],bs.inputs["Base Color"])
    def aim(ob, target):
        ob.rotation_euler = (Vector(target)-ob.location).to_track_quat("-Z","Y").to_euler()
    world = bpy.data.worlds.new("Neutral studio"); scene.world = world; world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    bg.inputs["Color"].default_value = (.23,.26,.30,1)
    bg.inputs["Strength"].default_value = .4
    for loc, power, size, colour in [
        ((-2,3,3.5),500,3,(1,.94,.87)), ((2,2,2.1),220,2.5,(.84,.91,1)),
        ((1,-2,3),400,2,(1,.95,.89))]:
        light = bpy.data.lights.new("Softbox","AREA");light.energy=power
        light.shape="DISK";light.size=size;light.color=colour
        ob=bpy.data.objects.new("Softbox",light);scene.collection.objects.link(ob)
        ob.location=loc;aim(ob,(.06,0,1))
    # Seamless physical cyclorama, not an image or composited background.
    verts=[]; steps=32; radius=1.5
    yz=[(9.,-.004),(-3.,-.004)]
    for i in range(1,steps+1):
        t=(math.pi/2)*i/steps
        yz.append((-3.-radius*math.sin(t), -.004+radius*(1-math.cos(t))))
    yz.append((-4.5,8.))
    for y,z in yz: verts.extend([(-12,y,z),(12,y,z)])
    faces=[(2*i,2*i+1,2*i+3,2*i+2) for i in range(len(yz)-1)]
    data=bpy.data.meshes.new("Cyclorama");data.from_pydata(verts,[],faces);data.update()
    floor=bpy.data.objects.new("StudioCyclorama",data);scene.collection.objects.link(floor)
    for poly in data.polygons:poly.use_smooth=True
    mat=bpy.data.materials.new("Cyclorama neutral");mat.use_nodes=True
    bs=mat.node_tree.nodes.get("Principled BSDF")
    bs.inputs["Base Color"].default_value=(.16,.18,.19,1);bs.inputs["Roughness"].default_value=.85
    data.materials.append(mat)
    camera_data=bpy.data.cameras.new("BeautyCamera");cam=bpy.data.objects.new("BeautyCamera",camera_data)
    scene.collection.objects.link(cam)
    cam.location=(-1.1,6.5,1.5) if a.action=="camera" else (1.1,6.5,1.5)
    aim(cam,(.06,0,.92));camera_data.lens=55;scene.camera=cam
    scene.render.engine="CYCLES";scene.cycles.device="CPU";scene.cycles.samples=32
    scene.cycles.max_bounces=6;scene.cycles.use_denoising=True
    scene.render.resolution_x=1920;scene.render.resolution_y=1080;scene.render.resolution_percentage=100
    scene.render.image_settings.file_format="PNG";scene.render.image_settings.color_mode="RGB"
    scene.view_settings.view_transform="AgX"
    scene.render.filepath=str(a.out/"render.png")
    scene["source_credit"]=pins["credit"];scene["source_url"]=pins["source"]
    scene["source_license"]=pins["license_url"];scene["source_modifications"]="partitioned, approximate skin weights, relit"
    bpy.ops.file.pack_all()
    bpy.ops.wm.save_as_mainfile(filepath=str(a.out/"scene.blend"),compress=True)
    settings={"protocol":"forge.blender-beauty-settings/1","engine":scene.render.engine,
      "width":1920,"height":1080,"percentage":100,"samples":32,"bounces":6,"denoise":True,
      "blender":bpy.app.version_string,"action":a.action,"source_commit":pins["commit"],
      "source_profile":"real-photogrammetry-scan","rig_bones":len(BONES),
      "parts":{k:{"faces":len(v),"vertices":len(part_objects[k].data.vertices)} for k,v in groups.items()},
      "source_vertices":len(mesh.vertices),"source_faces":len(mesh.faces),"packed_images":1,
      "uncertain_faces":sum(c<.5 for c in confidence),
      "segmentation":segmentation,"binding":binding_report,
      "hidden_body_reconstruction":"MISSING","motion_validation":"FAIL",
      "physical_timed_instant":"FAIL","realism":"FAIL"}
    (a.out/"render-settings.json").write_text(json.dumps(settings,indent=2)+"\n")
    (a.out/"ATTRIBUTION.txt").write_text(
        pins["credit"]+"\n"+pins["source"]+"\nCC BY 4.0: "+pins["license_url"]+
        "\nChanges: surface partition, approximate skin weights, studio lighting. "
        "No endorsement implied. Hidden anatomy is not reconstructed.\n")
    if not a.prepare_only:
        bpy.ops.render.render(write_still=True)


if __name__=="__main__":
    main()
