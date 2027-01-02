"""Pinned real-asset chunked video study; one-hour indexing is not rendering."""
import argparse
import hashlib
import json
from pathlib import Path
import tempfile
import time

import numpy as np
from . import video_chunks as chunks
from .dissection import DissectionJournal
from .gltf_streams import bind
from .measure_gltf_seed import PIN,BASE,COMMIT
from .scenegraph import compile_graph,digest
from .scenegraph_edits import graph_document


def measure(source,blender="blender"):
    root=Path(source)
    for name,h in PIN.items():
        if hashlib.sha256((root/name).read_bytes()).hexdigest()!=h:raise ValueError("source hash mismatch: "+name)
    with tempfile.TemporaryDirectory(prefix="forge-chunk-study-") as td:
        tmp=Path(td);j=DissectionJournal(tmp/"journal");base,_=bind(root/"SciFiHelmet.gltf",root,j.blobs)
        lo,hi=np.asarray(base.all_bounds()[base.outputs[0]],float);center=(lo+hi)/2
        radius=float(np.linalg.norm(hi-lo)/2)
        camera={"position":(center+radius*np.array([1.5,.8,3.5])).tolist(),"look_at":center.tolist(),
                "up":[0,1,0],"fov_deg":40,"width":128,"height":96}
        doc=graph_document(base)
        doc["nodes"] += [
            {"id":"study.camera","kind":"camera","params":camera,"inputs":[]},
            {"id":"study.sky","kind":"environment","params":{"radiance":[.5,.5,.5]},"inputs":[]},
            {"id":"study.world","kind":"world","params":{"time_seconds":0},
             "inputs":[doc["outputs"][0],"study.camera","study.sky"]}]
        doc["outputs"]=["study.world"];world=compile_graph(doc)
        cut=dict(camera,position=(center+radius*np.array([-2.,.8,3.5])).tolist())
        plan={"protocol":chunks.PROTOCOL,"source_hash":world.source_hash,"fps":[2,1],"start":[0,1],
              "frames":4,"chunk_frames":2,"width":128,"height":96,"samples":4,
              "cuts":[{"frame":2,"camera":cut}]}
        work=tmp/"chunks";m=chunks.create(world,plan,work);h=m["hash"];t=time.perf_counter()
        second=chunks.render_chunk(world,j.blobs,work,1,expected_hash=h,blender=blender)
        first=chunks.render_chunk(world,j.blobs,work,0,expected_hash=h,blender=blender)
        render_seconds=time.perf_counter()-t
        t=time.perf_counter();reuse=chunks.render_chunk(world,j.blobs,work,1,expected_hash=h,blender=blender)
        reuse_seconds=time.perf_counter()-t
        t=time.perf_counter();joined=chunks.join(world,j.blobs,work,tmp/"joined",expected_hash=h)
        join_seconds=time.perf_counter()-t
        t=time.perf_counter();check=chunks.verify_join(world,j.blobs,work,tmp/"joined",expected_hash=h)
        verify_seconds=time.perf_counter()-t
        hour=dict(plan,fps=[30,1],frames=108000,chunk_frames=240,cuts=[])
        _,_,hour_chunks=chunks.validate(world,hour)
        last=chunks.subplan(world,hour,hour_chunks-1)
        report={"protocol":"forge.chunked-video-study/1","source":BASE,"source_commit":COMMIT,
            "source_sha256":PIN,"vertices":sum(len(n.spec()["params"]["vertices"])
                for n in world.nodes.values() if n.kind in ("mesh","surface")),
            "plan":plan,"render_chunks_seconds":render_seconds,"verified_reuse_seconds":reuse_seconds,
            "join_seconds":join_seconds,"independent_verify_seconds":verify_seconds,
            "chunk_statuses":[first["status"],second["status"],reuse["status"]],
            "join_hash":joined["hash"],"video_sha256":joined["video_sha256"],
            "video_bytes":(tmp/"joined"/"video.mkv").stat().st_size,"verification":check,
            "hour_index_only":{"frames":108000,"fps":30,"chunks":hour_chunks,"last_chunk_start":last["start"],
                               "rendered":False},
            "passed":check["verified"] and reuse["status"]=="verified-reuse",
            "one_hour_export":"UNMEASURED","physical_timed_instant":"FAIL","realism":"FAIL",
            "frontier_comparator":"UNMEASURED",
            "scope":"Four real CPU-rendered frames in two chunks, one verified reuse and joined pixel decode. "
                    "The hour result is index arithmetic only, not an hour of rendered footage."}
        return dict(report,evidence_hash=digest(report))


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--source-root",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True);p.add_argument("--blender",default="blender");a=p.parse_args()
    if a.out.exists() or a.out.is_symlink():p.error("output must be a new path")
    r=measure(a.source_root,a.blender)
    with a.out.open("x") as f:json.dump(r,f,indent=2,sort_keys=True,allow_nan=False);f.write("\n")
    raise SystemExit(0 if r["passed"] else 2)


if __name__=="__main__":main()
