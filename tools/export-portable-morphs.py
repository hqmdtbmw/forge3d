#!/usr/bin/env python3
"""Export one authored scene timeline with its rig and morph channels joined."""
import argparse,hashlib,json,sys,tempfile,time
from pathlib import Path
import bpy
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from forge.glb_animation import convert,split

def sha(p):
    h=hashlib.sha256()
    with Path(p).open("rb") as f:
        for b in iter(lambda:f.read(1<<20),b""):h.update(b)
    return h.hexdigest()

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("scene","out","report"):p.add_argument("--"+n,type=Path,required=True)
    p.add_argument("--mesh",required=True)
    p.add_argument("--time-oversample",type=int,default=4,choices=(1,2,4,8))
    p.add_argument("--baseline-no-morph",action="store_true",help="size-only LBS baseline, not quality equivalent")
    a=p.parse_args(sys.argv[sys.argv.index("--")+1:])
    if (any(x.exists() or x.is_symlink() for x in (a.out,a.report)) or a.out.resolve()==a.report.resolve()
        or a.out.suffix!=".glb" or a.report.suffix!=".json"):raise ValueError("distinct fresh outputs required")
    started=time.perf_counter()
    source=sha(a.scene);bpy.ops.wm.open_mainfile(filepath=str(a.scene.resolve()))
    ob=bpy.data.objects[a.mesh]
    mods=[m for m in ob.modifiers if m.type=="ARMATURE"]
    if ob.type!="MESH" or len(mods)!=1 or not mods[0].object:
        raise ValueError("single armature modifier required")
    if a.baseline_no_morph:
        if ob.data.shape_keys:raise ValueError("baseline must not contain morph keys")
        mods[0].use_deform_preserve_volume=False
    elif mods[0].use_deform_preserve_volume or not ob.data.shape_keys or len(ob.data.shape_keys.key_blocks)<2:
        raise ValueError("linear-skinned morph mesh required")
    rig=mods[0].object
    attrs=ob.data.attributes
    if "source_vertex_id" not in attrs or "_FORGE_SOURCE_ID" in attrs:
        raise ValueError("unique source_vertex_id required")
    ids=[v.value for v in attrs["source_vertex_id"].data]
    if len(ids)!=len(ob.data.vertices) or len(set(ids))!=len(ids) or min(ids)<0 or max(ids)>=2**24:
        raise ValueError("source IDs must be unique and exactly representable as float32")
    # This attribute exists only in the in-memory export copy.
    import numpy as np
    tag=attrs.new("_FORGE_SOURCE_ID","FLOAT","POINT")
    tag.data.foreach_set("value",np.asarray(ids,dtype=np.float32))
    # Scene-mode export samples integer frames. Rescale *only the in-memory
    # export copy* so quarter-frame authored motion is not reduced to 30 Hz.
    scene=bpy.context.scene;factor=a.time_oversample
    for owner in ((rig,) if a.baseline_no_morph else (rig,ob.data.shape_keys)):
        ad=owner.animation_data
        if not ad or not ad.action or ad.nla_tracks or ad.drivers:
            raise ValueError("direct, unlayered animation actions required")
        action=ad.action.copy();ad.action=action
        for curve in action.fcurves:
            for key in curve.keyframe_points:
                key.co.x*=factor;key.handle_left.x*=factor;key.handle_right.x*=factor
            curve.update()
    scene.frame_start*=factor;scene.frame_end*=factor
    scene.render.fps*=factor
    scene.frame_set(scene.frame_start)
    bpy.ops.object.select_all(action="DESELECT");ob.select_set(True);rig.select_set(True)
    bpy.context.view_layer.objects.active=rig
    with tempfile.TemporaryDirectory() as tmp:
        raw=Path(tmp)/"scene.glb";joined=Path(tmp)/"joined.glb"
        bpy.ops.export_scene.gltf(filepath=str(raw),export_format="GLB",use_selection=True,
          export_animations=True,export_animation_mode="SCENE",export_frame_range=True,
          export_force_sampling=True,export_frame_step=1,export_all_influences=True,
          export_morph=True,export_morph_animation=True,export_morph_normal=False,export_attributes=True)
        convert(raw,joined);doc,_=split(joined.read_bytes())
        paths={c["target"]["path"] for c in doc["animations"][0]["channels"]}
        if not any("_FORGE_SOURCE_ID" in p["attributes"] for m in doc["meshes"] for p in m["primitives"]):
            raise ValueError("source identity attribute missing from GLB")
        required={"rotation"} if a.baseline_no_morph else {"weights","rotation"}
        if not required<=paths:raise ValueError("missing required animation channels")
        if sha(a.scene)!=source:raise ValueError("source changed")
        with a.out.open("xb") as f:f.write(joined.read_bytes())
    report={"protocol":"forge.portable-morph-export/1","source_sha256":source,
      "glb_sha256":sha(a.out),"bytes":a.out.stat().st_size,"animations":len(doc["animations"]),
      "channel_paths":sorted(paths),"baseline_no_morph":a.baseline_no_morph,
      "wall_ms":(time.perf_counter()-started)*1000,"model_calls":0,"time_oversample":factor,"export_fps":scene.render.fps,
      "blender":bpy.app.version_string,
      "scope":"Single authored scene; independently audit posed geometry and interpolation."}
    a.report.write_text(json.dumps(report,indent=2)+"\n")
    print("PORTABLE_EXPORT",json.dumps(report),flush=True)

if __name__=="__main__":main()
