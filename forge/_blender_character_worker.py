"""Fixed Blender worker for posed character GLB render comparisons."""
import hashlib
import json
from pathlib import Path
import runpy
import sys
import bpy


def sha(raw):return hashlib.sha256(raw).hexdigest()
def canonical(x):return json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode()


def main():
    root=Path(sys.argv[sys.argv.index("--")+1])
    req=json.loads((root/"request.json").read_bytes());p=req["payload"]
    shared=Path(__file__).with_name("_blender_pbr_worker.py")
    if (sha(canonical(p))!=req["hash"] or sha(Path(__file__).read_bytes())!=p["worker_sha256"] or
        sha(shared.read_bytes())!=p["pbr_worker_sha256"] or
        sha((root/"reference.glb").read_bytes())!=p["glb_sha256"]):
        raise ValueError("character render request binding mismatch")
    plan=json.loads((root/"plan.json").read_bytes())
    if plan["hash"]!=p["plan_hash"] or sha(canonical(plan["payload"]))!=plan["hash"]:
        raise ValueError("character render plan mismatch")
    setup=runpy.run_path(str(shared))["setup"];outputs={}
    for label,t in (("reference",p["time_seconds"]),("wrong-time",p["negative_time_seconds"])):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        scene=bpy.context.scene;scene.render.fps=24;scene.render.fps_base=1
        bpy.ops.import_scene.gltf(filepath=str(root/"reference.glb"))
        frame=t*24;whole=int(frame);scene.frame_set(whole,subframe=frame-whole)
        for obj in list(scene.objects):
            if obj.type in ("CAMERA","LIGHT"):bpy.data.objects.remove(obj,do_unlink=True)
        setup(plan["payload"]);scene.render.filepath=str(root/(label+".png"))
        bpy.ops.render.render(write_still=True)
        outputs[label+".png"]=sha((root/(label+".png")).read_bytes())
    (root/"worker.json").write_bytes(canonical({"request_hash":req["hash"],"images":outputs,
                                                "blender":bpy.app.version_string}))
if __name__=="__main__":main()
