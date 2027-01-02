#!/usr/bin/env python3
"""Compare reference scatter and histogram seam solvers on a pinned scan."""
import argparse,hashlib,json,os,sys,time
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from forge.human_scan import read_obj,split_part
from forge.scan_segmentation import segment
from forge.scan_binding import cohere_bindings
from forge.human_rig import BONES

def main():
    p=argparse.ArgumentParser();p.add_argument("--assets",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    if a.out.exists():raise ValueError("fresh report required")
    pins=json.loads((ROOT/"assets/human-scan-pins.json").read_text())
    obj=a.assets/"HSR0042-Body-011_LOD1.obj"
    source=hashlib.sha256(obj.read_bytes()).hexdigest()
    if source!=pins["files"][obj.name]:raise ValueError("source digest mismatch")
    with obj.open() as f:mesh=read_obj(f)
    groups,_,_=segment(mesh);parts={}
    for name,faces in groups.items():
        ids,fs,_=split_part(mesh,faces);edges=set()
        for f in fs:
            for u,v in zip(f,f[1:]+f[:1]):edges.add((min(u,v),max(u,v)))
        parts[name]=([mesh.vertices[i] for i in ids],list(sorted(edges)),ids)
    def run(solver):
        t=time.perf_counter();out,_=cohere_bindings(parts,solver=solver)
        return out,time.perf_counter()-t
    ref,tr=run("scatter_reference");fast,tf=run("histogram")
    maxerr=0.;bad=0
    for name in ref:
        a1,w1=ref[name];a2,w2=fast[name]
        x=np.zeros((len(a1),len(BONES)));y=np.zeros_like(x)
        np.put_along_axis(x,a1,w1,axis=1);np.put_along_axis(y,a2,w2,axis=1)
        err=np.max(np.abs(x-y),axis=1);maxerr=max(maxerr,float(err.max()))
        bad+=int(np.sum(err>1e-10))
    result={"protocol":"forge.scan-binding-comparison/1","source_sha256":source,
      "source_faces":len(mesh.faces),"vertices_with_part_duplicates":sum(len(x[0]) for x in parts.values()),
      "scatter_seconds":tr,"histogram_seconds":tf,"speedup":tr/tf,
      "max_weight_error":maxerr,"vertices_over_1e_10":bad,
      "scope":"one host CPU run per solver; not full build, render, physical or frontier timing",
      "openblas_threads":os.environ.get("OPENBLAS_NUM_THREADS")}
    a.out.write_text(json.dumps(result,indent=2)+"\n");print(json.dumps(result))
    if bad:raise SystemExit(2)
if __name__=="__main__":main()
