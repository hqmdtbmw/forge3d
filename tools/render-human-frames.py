"""Render consecutive full-quality frames of the saved animated scene."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import time

import bpy

def sha(p):
    h=hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda:f.read(1<<20),b""):h.update(b)
    return h.hexdigest()

def main():
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True)
    p.add_argument("--count",type=int,default=4);a=p.parse_args(sys.argv[sys.argv.index("--")+1:])
    if not 1<=a.count<=120 or not a.out.is_dir() or list(a.out.iterdir()):
        raise ValueError("fresh directory and 1–120 frames required")
    scene=bpy.context.scene
    if (scene.render.engine!="CYCLES" or scene.cycles.samples<32 or not scene.cycles.use_denoising
        or (scene.render.resolution_x,scene.render.resolution_y,scene.render.resolution_percentage)!=(1920,1080,100)
        or scene.render.fps!=30 or a.count>scene.frame_end-scene.frame_start+1):
        raise ValueError("full quality animated scene required")
    scene.render.use_persistent_data=True
    rows=[]
    for i in range(a.count):
        frame=scene.frame_start+i;scene.frame_set(frame)
        dest=a.out/f"frame-{i+1:06d}.png";scene.render.filepath=str(dest)
        t=time.perf_counter();bpy.ops.render.render(write_still=True);h=sha(dest)
        row={"frame":frame,"file":dest.name,"sha256":h,"host_render_ms":(time.perf_counter()-t)*1000}
        rows.append(row)
        print("FORGE_EVENT "+json.dumps({"event":"frame_complete",**row}),flush=True)
    (a.out/"frame-times.json").write_text(json.dumps({"protocol":"forge.human-frames/1",
      "resolution":[1920,1080],"samples":scene.cycles.samples,"fps":30,
      "persistent_data":True,"cached_frames":False,"frames":rows},indent=2)+"\n")

if __name__=="__main__":main()
