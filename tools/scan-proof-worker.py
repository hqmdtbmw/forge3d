"""Blender worker for fresh full-quality scan display runs.

The worker renders a new frame for every operation. Host timestamps are never
physical presentation timestamps. Run via Blender, not system Python.
"""
import argparse,hashlib,json,math,os,runpy,sys,time,uuid
from datetime import datetime,timezone
from pathlib import Path
import bpy
from mathutils import Quaternion,Vector

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from forge.render_admission import render_slot,RenderBusy,run_exclusive

def sha(path):
    h=hashlib.sha256()
    with Path(path).open("rb") as f:
        for b in iter(lambda:f.read(1<<20),b""):h.update(b)
    return h.hexdigest()
def utc():return datetime.now(timezone.utc).isoformat()
def event(kind,**fields):
    print("FORGE_LIVE "+json.dumps({"event":kind,"utc":utc(),**fields}),flush=True)
def run_script(name,args):
    old=sys.argv
    try:
        sys.argv=[str(ROOT/"tools"/name),"--",*map(str,args)]
        runpy.run_path(sys.argv[0],run_name="__main__")
    finally:sys.argv=old
def check_scene():
    s=bpy.context.scene
    if (s.render.engine!="CYCLES" or (s.render.resolution_x,s.render.resolution_y,
        s.render.resolution_percentage)!=(1920,1080,100) or s.cycles.samples<32 or
        s.cycles.max_bounces<6 or not s.cycles.use_denoising):
        raise ValueError("full 1920x1080, 32-sample, 6-bounce Cycles profile required")
    body=bpy.data.objects.get("Human_inferred_body")
    pins=json.loads((ROOT/"assets/makehuman-core-pins.json").read_text())
    if (body is None or body.get("source_commit")!=pins["commit"] or body.get("wardrobe_policy")!="forge.wardrobe-visibility/1" or not any(m.type=="ARMATURE" for m in body.modifiers)):
        raise ValueError("separate pinned inferred body and rig required")
    return s
def prepare_reference(path,expected):
    if sha(path)!=expected:raise ValueError("reference scene digest mismatch")
    bpy.ops.wm.open_mainfile(filepath=str(path));s=check_scene();s.frame_set(1)
    return s
def full_build(a,folder):
    base=folder/"base";base.mkdir()
    event("phase",phase="compile",input_sha256=sha(a.assets/"HSR0042-Body-011_LOD1.obj"))
    run_script("render-human-scan.py",["--assets",a.assets,"--pins",ROOT/"assets/human-scan-pins.json",
        "--out",base,"--prepare-only"])
    event("phase",phase="underbody")
    run_script("import-human-body.py",["--scene",base/"scene.blend","--assets",a.body_assets,
        "--pins",ROOT/"assets/makehuman-core-pins.json","--out",folder/"scene-core.blend",
        "--report",folder/"body-core-report.json"])
    event("phase",phase="retarget")
    run_script("retarget-human-walk.py",["--scene",folder/"scene-core.blend","--motion",a.motion,
        "--pins",ROOT/"assets/cmu-walk-pins.json","--out",folder/"scene.blend",
        "--report",folder/"motion-report.json"])
    return check_scene()
class Reference:
    def __init__(self,scene):
        self.scene=scene;self.cam=scene.camera
        self.matrix=self.cam.matrix_world.copy()
        self.cam.animation_data_clear()
        self.mat=bpy.data.objects["Human_jacket"].data.materials[0]
        nt=self.mat.node_tree;bs=next(n for n in nt.nodes if n.type=="BSDF_PRINCIPLED")
        inp=bs.inputs["Base Color"];mix=nt.nodes.new("ShaderNodeMixRGB")
        mix.name="FORGE live reversible tint";mix.blend_type="MULTIPLY";mix.inputs[0].default_value=1.
        if inp.is_linked:nt.links.new(inp.links[0].from_socket,mix.inputs[1])
        else:mix.inputs[1].default_value=inp.default_value
        nt.links.new(mix.outputs[0],inp);self.tint=mix.inputs[2]
        self.tint.default_value=(1,1,1,1)
    def apply(self,op):
        self.cam.matrix_world=self.matrix.copy()
        self.tint.default_value=(1,1,1,1)
        if op=="edit":self.tint.default_value=(.35,.55,1,1)
        elif op=="camera":
            target=Vector((.06,0,.92));loc=self.matrix.translation
            loc=target+Quaternion((0,0,1),math.radians(24))@(loc-target)
            self.cam.location=loc
            self.cam.rotation_euler=(target-loc).to_track_quat("-Z","Y").to_euler()
        elif op!="build":raise ValueError("unknown operation")
        bpy.context.view_layer.update()
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--mode",choices=("serve","once"),required=True)
    p.add_argument("--scene",type=Path,required=True);p.add_argument("--scene-sha",required=True)
    p.add_argument("--assets",type=Path,required=True);p.add_argument("--motion",type=Path,required=True)
    p.add_argument("--body-assets",type=Path,required=True);p.add_argument("--out-root",type=Path,required=True);p.add_argument("--id");p.add_argument("--op",choices=("build","edit","camera"))
    a=p.parse_args(sys.argv[sys.argv.index("--")+1:]);a.out_root.mkdir(parents=True,exist_ok=True)
    a.scene=a.scene.resolve(strict=True);a.assets=a.assets.resolve(strict=True);a.motion=a.motion.resolve(strict=True)
    a.body_assets=a.body_assets.resolve(strict=True)
    a.out_root=a.out_root.resolve();ref=None
    def prepare():
        nonlocal ref
        t=time.perf_counter();ref=Reference(prepare_reference(a.scene,a.scene_sha))
        event("ready",scene_sha256=a.scene_sha,preparation_ms=(time.perf_counter()-t)*1000,
              physical_verified=False,cache="scene-preloaded-no-frame-cache")
    def run(id,op,cache):
        nonlocal ref
        if str(uuid.UUID(id))!=id or op not in ("build","edit","camera"):raise ValueError("invalid request")
        folder=a.out_root/id;folder.mkdir(mode=0o700)
        t=time.perf_counter_ns();started=utc()
        event("start",id=id,operation=op,cache=cache,command="scan-proof-worker.py",
              scene_sha256=a.scene_sha,source_obj_sha256=sha(a.assets/"HSR0042-Body-011_LOD1.obj"))
        if op=="build":
            s=full_build(a,folder);s.frame_set(1)
        else:
            if cache=="cold" or ref is None:prepare()
            ref.apply(op);s=check_scene()
        s.render.use_persistent_data=cache=="warm"
        s.render.filepath=str(folder/"render.png")
        bpy.ops.render.render(write_still=True)
        image=folder/"render.png";end=time.perf_counter_ns()
        receipt={"protocol":"forge.live-render-receipt/1","id":id,"operation":op,"cache":cache,
          "started":started,"ended":utc(),"host_elapsed_ms":(end-t)/1e6,
          "reference_scene_sha256":a.scene_sha,"source_obj_sha256":sha(a.assets/"HSR0042-Body-011_LOD1.obj"),
          "source_motion_sha256":sha(a.motion),"body_profile":"cc0-inferred",
          "body_manifest_sha256":sha(ROOT/"assets/makehuman-core-pins.json"),"output_sha256":sha(image),"resolution":[1920,1080],
          "samples":s.cycles.samples,"bounces":s.cycles.max_bounces,"denoise":s.cycles.use_denoising,
          "persistent_data":bool(s.render.use_persistent_data),"physical_verified":False,
          "timing_scope":"host render complete, not visible or optical"}
        (folder/"receipt.json").write_text(json.dumps(receipt,indent=2)+"\n")
        event("frame",id=id,output_sha256=receipt["output_sha256"],host_elapsed_ms=receipt["host_elapsed_ms"],
              physical_verified=False)
        # Restore a canonical source for the next warm operation. For builds,
        # scene replacement is explicit preparation, never hidden in the next run.
        if cache=="warm":
            if op=="build":prepare()
            else:ref.apply("build")
            event("available",id=id)
    if a.mode=="once":
        if not a.id or not a.op:raise ValueError("once requires id and op")
        run_exclusive("scan-proof-cold",lambda:run(a.id,a.op,"cold"));return
    prepare()
    for line in sys.stdin:
        q={}
        try:
            q=json.loads(line)
            with render_slot("scan-proof-warm"):
                run(q["id"],q["operation"],"warm")
        except RenderBusy as exc:
            event("error",message=str(exc),id=q.get("id"),status="BUSY")
            event("available",id=q.get("id"))
        except Exception as exc:
            event("error",message=str(exc),id=q.get("id"))
            prepare()
if __name__=="__main__":main()
