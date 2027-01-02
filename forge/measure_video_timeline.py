"""Real CC0 asset timeline/export study; not a production video or physical proof."""
import argparse
import hashlib
import json
from pathlib import Path
import tempfile
import time

import numpy as np
from PIL import Image

from . import video_timeline as video
from .dissection import DissectionJournal
from .gltf_streams import bind
from .measure_gltf_seed import PIN,BASE,COMMIT
from .scenegraph import compile_graph,digest
from .scenegraph_edits import graph_document


def measure(source,blender="blender"):
    root=Path(source)
    for name,h in PIN.items():
        if video.sha(root/name)!=h:raise ValueError("pinned source hash mismatch: "+name)
    with tempfile.TemporaryDirectory(prefix="forge-video-study-") as td:
        tmp=Path(td);j=DissectionJournal(tmp/"journal");base,_=bind(root/"SciFiHelmet.gltf",root,j.blobs)
        lo,hi=np.asarray(base.all_bounds()[base.outputs[0]],float);center=(lo+hi)/2
        radius=float(np.linalg.norm(hi-lo)/2)
        cam={"position":(center+radius*np.array([1.5,.8,3.5])).tolist(),
             "look_at":center.tolist(),"up":[0,1,0],"fov_deg":40,"width":128,"height":96}
        doc=graph_document(base)
        doc["nodes"] += [
            {"id":"study.camera","kind":"camera","params":cam,"inputs":[]},
            {"id":"study.sky","kind":"environment","params":{"radiance":[.5,.5,.5]},"inputs":[]},
            {"id":"study.world","kind":"world","params":{"time_seconds":0},
             "inputs":[doc["outputs"][0],"study.camera","study.sky"]}]
        doc["outputs"]=["study.world"];world=compile_graph(doc)
        cut=dict(cam,position=(center+radius*np.array([-2.,.8,3.5])).tolist())
        plan={"protocol":video.PROTOCOL,"source_hash":world.source_hash,"fps":[2,1],"start":[0,1],
              "frames":3,"width":128,"height":96,"samples":4,"cuts":[{"frame":2,"camera":cut}]}
        t=time.perf_counter();report=video.export(world,j.blobs,plan,tmp/"export",blender=blender)
        export_seconds=time.perf_counter()-t
        t=time.perf_counter();verified=video.verify_export(world,j.blobs,tmp/"export")
        verify_seconds=time.perf_counter()-t
        def pixels(i):
            with Image.open(tmp/"export"/"frames"/f"frame-{i:06d}.png") as im:
                return np.asarray(im.convert("RGB")).copy()
        changed=int(np.any(pixels(0)!=pixels(2),axis=2).sum())
        result={"protocol":"forge.video-timeline-study/1","source":BASE,"source_commit":COMMIT,
                "source_sha256":PIN,"license":"CC0-1.0","source_bytes":sum((root/k).stat().st_size for k in PIN),
                "vertices":sum(len(n.spec()["params"]["vertices"]) for n in world.nodes.values()
                               if n.kind in ("mesh","surface")),
                "plan":plan,"export_wall_seconds":export_seconds,"verify_wall_seconds":verify_seconds,
                "video_bytes":(tmp/"export"/"video.mkv").stat().st_size,"video_sha256":report["video_sha256"],
                "manifest_hash":report["manifest_hash"],"video_check":report["video_check"],
                "independent_verification":verified,"camera_cut_changed_pixels":changed,
                "timing":report["timing"],"passed":verified["verified"] and changed>0,
                "physical_timed_instant":"FAIL","realism":"FAIL","one_hour_export":"UNMEASURED",
                "frontier_comparator":"UNMEASURED",
                "scope":"Three CPU-rendered frames of a pinned artist asset with a camera cut; "
                        "silent lossless encoding and exact decoded pixels, not production realism or speed proof."}
        return dict(result,evidence_hash=digest(result))


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--source-root",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True);p.add_argument("--blender",default="blender")
    a=p.parse_args();r=measure(a.source_root,a.blender)
    with a.out.open("x") as f:json.dump(r,f,indent=2,sort_keys=True,allow_nan=False);f.write("\n")
    raise SystemExit(0 if r["passed"] else 2)


if __name__=="__main__":main()
