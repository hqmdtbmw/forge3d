"""Measure PBR skinned export on a pinned real mesh with a synthetic rigid rig.

The helmet is a geometry/material stress test, not an anatomical character.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import subprocess
import tempfile
import time

from . import character_pbr,character_pbr_verify,skin_kernel
from .dissection import DissectionJournal
from .gltf_streams import bind
from .measure_gltf_seed import PIN,BASE,COMMIT
from .scenegraph import compile_graph,digest
from .scenegraph_edits import graph_document


def measure(source,validator=False):
    root=Path(source)
    for name,h in PIN.items():
        if hashlib.sha256((root/name).read_bytes()).hexdigest()!=h:raise ValueError("source hash mismatch: "+name)
    with tempfile.TemporaryDirectory(prefix="forge-character-pbr-") as td:
        tmp=Path(td);j=DissectionJournal(tmp/"journal");base,_=bind(root/"SciFiHelmet.gltf",root,j.blobs)
        doc=graph_document(base);inst=next(n.id for n in base.nodes.values() if n.kind=="instance")
        def n(id,kind,params,inputs=()):
            return {"id":id,"kind":kind,"params":params,"inputs":list(inputs)}
        doc["nodes"].extend([
            n("rig","rig",{"joints":[{"id":"root","parent":None,"translation":[0,0,0],"rotation":[0,0,0,1]}]}),
            n("body","body",{},[inst,"rig"]),n("character","character",{},["body","motion"]),
            n("motion","motion",{"duration":1,"tracks":[{"joint":"root","keys":[
                {"time":0,"translation":[0,0,0],"rotation":[0,0,0,1]},
                {"time":1,"translation":[.1,0,0],"rotation":[0,math.sin(.2),0,math.cos(.2)]}]}]},["rig"]),
            n("camera","camera",{"position":[2,2,4],"look_at":[0,0,0],"up":[0,1,0],"fov_deg":40,
                                 "width":64,"height":48}),
            n("sky","environment",{"radiance":[1,1,1]}),
            n("world","world",{"time_seconds":.5},[doc["outputs"][0],"camera","sky","character"])])
        doc["outputs"]=["world"];g=compile_graph(doc)
        skin=skin_kernel.auto_bind(g,inst,"rig","skin",influences=1)
        doc["nodes"].append(skin)
        next(x for x in doc["nodes"] if x["id"]=="body")["inputs"].append("skin")
        g=compile_graph(doc)
        t=time.perf_counter();raw=character_pbr.encode(g,j.blobs,"character","motion");enc=time.perf_counter()-t
        t=time.perf_counter();check=character_pbr_verify.verify(g,j.blobs,"character","motion",raw);ver=time.perf_counter()-t
        val={"status":"UNMEASURED"}
        if validator:
            path=tmp/"character.glb";path.write_bytes(raw)
            script=Path(__file__).resolve().parent.parent/"tools"/"validate-pbr-glb.cjs"
            proc=subprocess.run(["node",str(script),str(path)],capture_output=True,text=True,timeout=120)
            if not proc.stdout:raise RuntimeError(proc.stderr[-2000:])
            data=json.loads(proc.stdout)
            val={"status":"PASS" if proc.returncode==0 else "FAIL","version":data["validator"],
                 "issues":data["issues"]}
        return {"protocol":"forge.character-pbr-study/1","source":BASE,"source_commit":COMMIT,
                "source_sha256":PIN,"source_bytes":sum((root/k).stat().st_size for k in PIN),
                "graph_hash":g.source_hash,"geometry_role":"helmet as rigid synthetic rig stress test",
                "verification":check,"khronos_validator":val,
                "local_wall_seconds":{"encode":enc,"verify":ver},
                "passed":check["passed"] and val["status"]!="FAIL",
                "physical_timed_instant":"FAIL","realism":"FAIL","frontier_comparator":"UNMEASURED",
                "scope":"Static source geometry with a synthetic single-joint motion; not anatomy, "
                        "animated render parity or physical display evidence."}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--source-root",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True);p.add_argument("--validator",action="store_true")
    a=p.parse_args();r=measure(a.source_root,a.validator)
    with a.out.open("x") as f:json.dump(r,f,indent=2,sort_keys=True);f.write("\n")
    raise SystemExit(0 if r["passed"] else 2)


if __name__=="__main__":main()
