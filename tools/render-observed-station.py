#!/usr/bin/env python3
"""Compose a new shot in a licensed 3D set; this is not a physical proof.

The human is a measured static scan. A tiny coherent breathing field is a
candidate motion, not an anatomically validated performance. No rendered
reference image is used as scene geometry or background.
"""
import argparse
import hashlib
import json
import math
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from forge.human_scan import read_obj
from forge.observed_station import split_all, breath_delta, nod_delta


def sha(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def utc():
    return datetime.now(timezone.utc).isoformat()


def verify(root, entry):
    for name, expected in entry["files"].items():
        p = root / name
        if (not p.resolve().is_relative_to(root.resolve()) or p.is_symlink()
            or not p.is_file() or sha(p) != expected):
            raise ValueError("unverified input: " + name)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--assets", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--preview", action="store_true", help="internal diagnostic only")
    a = p.parse_args(sys.argv[sys.argv.index("--")+1:])
    if a.out.exists() or a.out.is_symlink():
        raise ValueError("fresh output directory required")
    pins_path = ROOT/"assets/observed-station-pins.json"
    pins = json.loads(pins_path.read_text())
    started, t0 = utc(), time.perf_counter()
    verify(a.assets/"scan", pins["scan"])
    verify(a.assets/"set", pins["set"])
    a.out.mkdir(parents=True)
    bpy.ops.wm.open_mainfile(filepath=str((a.assets/"set/pawn_shop.blend").resolve()))
    scene = bpy.context.scene
    scene.frame_set(5)
    # The source includes auxiliary mist/depth passes. Render only the beauty
    # layer for this new shot; otherwise each auxiliary layer reloads every
    # texture and can exhaust host memory.
    main_layer=scene.view_layers.get("scene_main") or scene.view_layers[0]
    for layer in scene.view_layers: layer.use=(layer==main_layer)
    scene.use_nodes=False
    scene.render.use_compositing=False
    scene.render.use_sequencer=False
    scene.render.resolution_x=1920;scene.render.resolution_y=1080
    scene.render.resolution_percentage=100
    # The old shot is only a set. A new camera, actor, lighting and motion
    # define this shot; no original rendered frame is accepted as output.
    def link(name, data):
        ob = bpy.data.objects.new(name, data)
        scene.collection.objects.link(ob)
        return ob
    def aim(ob, target):
        ob.rotation_euler = (Vector(target)-ob.location).to_track_quat("-Z","Y").to_euler()
    cam = link("FORGE | pawn visit camera", bpy.data.cameras.new("Visit camera"))
    cam.location = (3.28,-5.10,1.23); cam.data.lens = 32
    aim(cam, (3.50,-1.65,.74))
    scene.camera = cam
    bpy.context.view_layer.update()

    # Cull only distant set objects outside an expanded camera frustum.
    # This is a new shot-specific set, not a claim of parity with the source.
    hidden = []
    for ob in list(scene.objects):
        if ob.type != "MESH" or ob.hide_render:
            continue
        corners = [ob.matrix_world @ Vector(v) for v in ob.bound_box]
        center = sum(corners, Vector()) / len(corners)
        if (center-cam.location).length < 2.0:
            continue  # retain nearby occluders and bounce surfaces
        uv = [world_to_camera_view(scene, cam, v) for v in corners]
        if all(v.z < 0 for v in uv):
            outside = True
        elif any(v.z < .05 for v in uv):
            outside = False
        else:
            outside = (max(v.x for v in uv)<-.2 or min(v.x for v in uv)>1.2 or
                       max(v.y for v in uv)<-.2 or min(v.y for v in uv)>1.2)
        if outside:
            ob.hide_render = True
            hidden.append(ob.name)

    obj = a.assets/"scan/HSR0015-Body-009_LOD1.obj"
    tex = a.assets/"scan/HSR0015-Body-009_LOD1_u0_v0_diffuse.png"
    with obj.open() as f: scan = read_obj(f)
    pieces, groups, confidence = split_all(scan)
    if sorted(i for g in groups.values() for i in g) != list(range(len(scan.faces))):
        raise ValueError("non-bijective surface partition")
    full = bpy.data.meshes.new("Temporary source normals")
    full.from_pydata(scan.vertices, [], [[v for v, _ in f] for f in scan.faces])
    full.update()
    for poly in full.polygons: poly.use_smooth = True
    full.update()
    normals = [v.normal.copy() for v in full.vertices]
    bpy.data.meshes.remove(full)
    image = bpy.data.images.load(str(tex.resolve()), check_existing=True)
    image.colorspace_settings.name = "sRGB"
    origin = Vector((3.15,-1.65,-.0905))
    part_counts = {}
    for name, (ids, faces, uv_faces) in pieces.items():
        mesh = bpy.data.meshes.new("Observed "+name)
        mesh.from_pydata([scan.vertices[i] for i in ids], [], faces); mesh.update()
        uv = mesh.uv_layers.new(name="ScanUV")
        for poly, coords in zip(mesh.polygons, uv_faces):
            poly.use_smooth = True
            for li, co in zip(poly.loop_indices, coords): uv.data[li].uv = co
        mesh.normals_split_custom_set_from_vertices([normals[i] for i in ids])
        vi = mesh.attributes.new("source_vertex_id","INT","POINT")
        for v, i in zip(vi.data, ids): v.value = i
        fi = mesh.attributes.new("source_face_id","INT","FACE")
        for v, i in zip(fi.data, groups[name]): v.value = i
        ob = link("Visit | "+name, mesh)
        ob.location = origin; ob.rotation_euler.z = math.pi
        ob["semantic_id"] = "visit/observed/"+name
        ob["label_status"] = "heuristic; source surface only"
        mat = bpy.data.materials.new("Observed "+name); mat.use_nodes = True
        nt = mat.node_tree; bs = nt.nodes.get("Principled BSDF")
        bs.inputs["Roughness"].default_value = {
            "boots":.57,"denim":.82,"outerwear":.65,"head_hair":.55,
            "knit_hat":.84,"exposed_skin":.59,"handheld":.42,"uncertain":.7}[name]
        image_node = nt.nodes.new("ShaderNodeTexImage"); image_node.image = image
        nt.links.new(image_node.outputs["Color"], bs.inputs["Base Color"])
        mesh.materials.append(mat)
        ob.shape_key_add(name="Observed basis")
        key = ob.shape_key_add(name="Coherent breath candidate")
        for v, i in zip(key.data, ids):
            co = Vector(scan.vertices[i]); v.co = co + Vector(breath_delta(co))
        for frame, value in ((1,0.),(38,1.),(76,0.),(90,.1)):
            key.value = value; key.keyframe_insert(data_path="value",frame=frame)
        nod=ob.shape_key_add(name="Candidate head nod")
        for v,i in zip(nod.data,ids):
            co=Vector(scan.vertices[i]);v.co=co+Vector(nod_delta(co))
        for frame,value in ((1,0.),(24,1.),(48,.3),(75,0.),(90,0.)):
            nod.value=value;nod.keyframe_insert(data_path="value",frame=frame)
        part_counts[name] = {"vertices":len(ids),"faces":len(faces)}
    # A broad local bounce fills the scanned face; the set's own lights remain.
    fill = bpy.data.lights.new("Visit | soft bounce","AREA");fill.energy=220
    fill.shape="DISK";fill.size=1.2;fill.color=(1.,.88,.74)
    light=link("Visit | soft bounce",fill);light.location=(1.8,-3.1,3.0);aim(light,(3.15,-1.65,1.05))
    scene.frame_start=1;scene.frame_end=90;scene.frame_set(1)
    scene.render.engine="CYCLES";scene.cycles.device="CPU"
    scene.cycles.samples=12 if a.preview else 64
    # Full shot exports the original linear beauty and denoising feature
    # passes. A separate process denoises them, avoiding simultaneous
    # scene/denoiser memory peaks. Never substitute a preview for this stage.
    scene.cycles.use_denoising=False
    if not a.preview:
        main_layer.cycles.use_denoising=False
        main_layer.cycles.denoising_store_passes=True
        main_layer.use_pass_vector=True  # required by Blender's offline operator
    scene.cycles.max_bounces=6
    scene.render.use_simplify=bool(a.preview)
    if a.preview: scene.cycles.texture_limit_render="1024"
    scene.render.resolution_x=960 if a.preview else 1920
    scene.render.resolution_y=540 if a.preview else 1080
    scene.render.resolution_percentage=100
    scene.view_settings.view_transform="AgX"
    scene.render.image_settings.file_format="PNG" if a.preview else "OPEN_EXR_MULTILAYER"
    scene.render.image_settings.color_mode="RGB" if a.preview else "RGBA"
    if not a.preview: scene.render.image_settings.color_depth="32"
    bpy.context.view_layer.update()
    projected=[world_to_camera_view(scene,cam,origin+Vector((-v[0],-v[1],v[2])))
               for v in scan.vertices]
    containment={"min_x":min(v.x for v in projected),"max_x":max(v.x for v in projected),
                 "min_y":min(v.y for v in projected),"max_y":max(v.y for v in projected),
                 "min_depth":min(v.z for v in projected)}
    if (containment["min_x"]<0 or containment["max_x"]>1 or
        containment["min_y"]<0 or containment["max_y"]>1 or containment["min_depth"]<=0):
        raise ValueError("scan extends outside the camera frame")
    scene["credit_scan"]=pins["scan"]["credit"]
    scene["credit_set"]=pins["set"]["credit"]
    scene["scope"]="New staged shot; observed surfaces and breath candidate, not validated human motion."
    image_path=a.out/("render.png" if a.preview else "raw.exr")
    scene.render.filepath=str(image_path.resolve())
    bpy.ops.wm.save_as_mainfile(filepath=str((a.out/"scene.blend").resolve()),
                               compress=True,relative_remap=True)
    built=time.perf_counter()
    print("FORGE_VISIT_RENDER_START",utc(),flush=True)
    bpy.ops.render.render(write_still=True)
    finished=time.perf_counter();ended=utc()
    report={"protocol":"forge.observed-visit/1","scan":pins["scan"]["credit"],
      "set":pins["set"]["credit"],"scan_license":pins["scan"]["license"],
      "set_license":pins["set"]["license"],"pins_sha256":sha(pins_path),
      "renderer_sha256":sha(Path(__file__)),"partition_sha256":sha(ROOT/"forge/observed_station.py"),
      "scene_sha256":sha(a.out/"scene.blend"),"render_sha256":sha(image_path) if a.preview else None,
      "raw_sha256":None if a.preview else sha(image_path),
      "stage":"PREVIEW_ONLY" if a.preview else "RAW_FULL_REQUIRES_OFFLINE_DENOISE",
      "input_archive_sha256":{k:pins[k]["archive_sha256"] for k in ("scan","set")},
      "started_utc":started,"ended_utc":ended,"build_host_ms":(built-t0)*1000,
      "render_host_ms":(finished-built)*1000,"total_host_ms":(finished-t0)*1000,
      "resolution":[scene.render.resolution_x,scene.render.resolution_y],
      "samples":scene.cycles.samples,"denoised":False,
      "color_look":scene.view_settings.look,"exposure":scene.view_settings.exposure,
      "gamma":scene.view_settings.gamma,
      "preview":a.preview,"parts":part_counts,
      "source_faces":len(scan.faces),"low_confidence_faces":sum(c<.7 for c in confidence),
      "source_vertex_camera_bounds":containment,"render_layer":main_layer.name,
      "auxiliary_passes":"DISABLED_FOR_NEW_SHOT",
      "culled_set_objects":len(hidden),"culled_names_sha256":hashlib.sha256(
          json.dumps(sorted(hidden)).encode()).hexdigest(),
      "blender":bpy.app.version_string,"blender_build_hash":bpy.app.build_hash.decode(errors="replace"),
      "model_calls":0,"physical_visible_frame":"FAIL_NOT_CAPTURED",
      "realism":"FAIL_NOT_INDEPENDENTLY_REVIEWED","motion":"FAIL_UNVALIDATED_BREATH",
      "separability":"OBSERVED_SURFACES_HEURISTIC_ONLY","frontier_comparison":"UNMEASURED",
      "energy":"UNMEASURED","scope":"New shot using a licensed authored set and measured scan. Host timing only."}
    (a.out/"receipt.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    (a.out/"ATTRIBUTION.txt").write_text(pins["scan"]["credit"]+"\n"+pins["scan"]["source"]+
      "\nCC BY 4.0: "+pins["scan"]["license"]+"\n"+pins["set"]["credit"]+"\n"+
      pins["set"]["source"]+"\nCC0: "+pins["set"]["license"]+
      "\nChanges: new composition, lighting, approximate surface partition and small breath field. "
      "No endorsement or validated anatomy implied.\n")
    print("FORGE_VISIT_RECEIPT",json.dumps(report),flush=True)


if __name__=="__main__": main()
