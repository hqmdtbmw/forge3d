"""Private Blender process: load one verified PBR scene, render camera cuts."""
import hashlib
import json
import math
import os
from pathlib import Path
import re
import runpy
import sys
import traceback

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Matrix,Vector


def canonical(x):return json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode()
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def digest(x):return hashlib.sha256(canonical(x)).hexdigest()
def atomic(path,x):
    tmp=path.with_suffix(path.suffix+".tmp");tmp.write_bytes(canonical(x));tmp.replace(path)
def static(payload):return digest({k:v for k,v in payload.items() if k not in ("source_hash","camera")})


def main():
    args=sys.argv[sys.argv.index("--")+1:]
    if len(args)!=2 or args[1] not in ("0","1"):raise ValueError("invalid persistent-data mode")
    root=Path(args[0]).resolve(strict=True);persistent_data=args[1]=="1"
    jobs=root/"jobs";jobs.mkdir(exist_ok=True)
    worker_path=Path(__file__).with_name("_blender_pbr_worker.py").resolve()
    worker=runpy.run_path(str(worker_path));loaded=None
    atomic(root/"ready.json",{"protocol":"forge.blender-camera-server/1","pid":os.getpid(),
           "server_sha256":sha(__file__),"worker_sha256":sha(worker_path),"blender_version":bpy.app.version_string,
           "persistent_data":persistent_data})
    def plan(job):
        data=json.loads((job/"plan.json").read_bytes());p=data["payload"]
        if (data["hash"]!=digest(p) or p.get("protocol")!="forge.blender-pbr-plan/2" or
            p["worker_sha256"]!=sha(worker_path) or p["camera"]["mode"]!="perspective" or
            p["lighting"]["mode"]!="uniform-radiance"):
            raise ValueError("invalid camera plan")
        return data,p
    def set_camera(scene,c):
        cam=c["spec"];obj=scene.camera
        eye=Vector(worker["xyz"](cam["position"]));target=Vector(worker["xyz"](cam["look_at"]))
        z=(eye-target).normalized();x=Vector(worker["xyz"](cam["up"])).cross(z).normalized()
        y=z.cross(x).normalized()
        obj.location=eye;obj.rotation_euler=Matrix((x,y,z)).transposed().to_euler()
        obj.data.type="PERSP";obj.data.sensor_fit="VERTICAL"
        obj.data.lens=obj.data.sensor_height/(2*math.tan(math.radians(cam["fov_deg"])/2))
        obj.data.clip_start=c["clip"]["near_m"];obj.data.clip_end=c["clip"]["far_m"]
        bpy.context.view_layer.update()
    while True:
        line=sys.stdin.buffer.readline(4097)
        if not line:break
        if len(line)>4096 or not line.endswith(b"\n"):raise ValueError("invalid command length")
        cmd=json.loads(line)
        if cmd=={"op":"stop"}:break
        if (not isinstance(cmd,dict) or set(cmd)!={"op","id"} or cmd["op"] not in ("load","cut") or
            not isinstance(cmd["id"],str) or not re.fullmatch(r"[0-9a-f]{32}",cmd["id"])):
            raise ValueError("invalid command")
        job=jobs/cmd["id"]
        if job.is_symlink() or not job.is_dir() or job.resolve().parent!=jobs.resolve() or (job/"done.json").exists():
            raise ValueError("invalid job path")
        try:
            manifest,p=plan(job)
            if cmd["op"]=="load":
                if loaded is not None:raise ValueError("scene already loaded")
                bpy.ops.wm.read_factory_settings(use_empty=True)
                for name,h in p["textures"].items():worker["asset"](job,name,h)
                worker["canonical_scene"](job,p);worker["setup"](p)
                bpy.context.scene.render.use_persistent_data=persistent_data
                # Load texture bytes into the scene before any later cut. The
                # private source files are retained, but cuts never rely on rereading them.
                for image in bpy.data.images:
                    if image.source=="FILE" and image.filepath and not image.packed_file:
                        image.pack()
                loaded=static(p)
                done={"protocol":"forge.blender-camera-job/1","id":cmd["id"],"status":"complete",
                      "pid":os.getpid(),"static_hash":loaded,"plan_hash":manifest["hash"]}
            else:
                if loaded is None or static(p)!=loaded:raise ValueError("camera cut changed static scene")
                scene=bpy.context.scene;set_camera(scene,p["camera"])
                scene.render.filepath=str(job/"canonical.png")
                bpy.ops.render.render(write_still=True)
                projected=[]
                for point in p["camera"]["probe"]["points"]:
                    v=world_to_camera_view(scene,scene.camera,Vector(worker["xyz"](point)))
                    projected.append([v.x,1-v.y,v.z])
                peak_rss=None
                try:
                    import resource
                    peak_rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
                    if sys.platform.startswith("linux"):peak_rss*=1024
                    elif sys.platform!="darwin":peak_rss=None
                except ImportError:pass
                receipt={"plan_hash":manifest["hash"],"images":{"canonical.png":sha(job/"canonical.png")},
                         "blender_version":bpy.app.version_string,"engine":"CYCLES_CPU",
                         "camera_projections":projected,"execution":"in-memory-camera-only",
                         "persistent_data":bool(scene.render.use_persistent_data),"peak_rss_bytes":peak_rss}
                atomic(job/"worker.json",receipt)
                done={"protocol":"forge.blender-camera-job/1","id":cmd["id"],"status":"complete",
                      "pid":os.getpid(),"static_hash":loaded,"plan_hash":manifest["hash"],
                      "worker_receipt_sha256":sha(job/"worker.json")}
            atomic(job/"done.json",done)
        except Exception as exc:
            loaded=None  # Never reuse a scene after a failed job.
            traceback.print_exc()
            atomic(job/"done.json",{"protocol":"forge.blender-camera-job/1","id":cmd["id"],
                "status":"failed","pid":os.getpid(),"error":str(exc)[:2000]})


if __name__=="__main__":main()
