"""Compare a posed GLB import on the pinned real helmet with canonical rendering."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import tempfile

from .character_render_verify import compare_pose
from .dissection import DissectionJournal
from .gltf_streams import bind
from .measure_gltf_seed import PIN,BASE,COMMIT
from . import skin_kernel
from .scenegraph import compile_graph
from .scenegraph_edits import graph_document


def measure(source,blender="blender",renders=None):
    root=Path(source)
    for name,h in PIN.items():
        if hashlib.sha256((root/name).read_bytes()).hexdigest()!=h:raise ValueError("source hash mismatch: "+name)
    with tempfile.TemporaryDirectory(prefix="forge-posed-study-") as td:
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
        skin=skin_kernel.auto_bind(g,inst,"rig","skin",influences=1);doc["nodes"].append(skin)
        next(x for x in doc["nodes"] if x["id"]=="body")["inputs"].append("skin")
        g=compile_graph(doc)
        out=Path(renders).absolute() if renders else tmp/"posed"
        report=compare_pose(g,j.blobs,"character","motion",.5,out,blender=blender,
                            width=192,height=192,samples=32)
        return {"protocol":"forge.posed-character-study/1","source":BASE,"source_commit":COMMIT,
                "source_sha256":PIN,"source_geometry":"real CC0 helmet",
                "motion":"synthetic one-joint rigid pose","result":report,"passed":report["passed"],
                "physical_timed_instant":"FAIL","realism":"FAIL",
                "scope":"Numerical Blender-import render parity at one time/view; not anatomy or physical proof."}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--source-root",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True);p.add_argument("--blender",default="blender")
    p.add_argument("--renders",type=Path);a=p.parse_args();r=measure(a.source_root,a.blender,a.renders)
    with a.out.open("x") as f:json.dump(r,f,indent=2,sort_keys=True);f.write("\n")
    raise SystemExit(0 if r["passed"] else 2)


if __name__=="__main__":main()
