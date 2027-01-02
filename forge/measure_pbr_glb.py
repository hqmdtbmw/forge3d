"""Reproduce static PBR GLB export, binary verification and Blender parity."""
from __future__ import annotations
import argparse
import hashlib
import json
import subprocess
from pathlib import Path
import tempfile
import time

from . import pbr_glb,pbr_glb_verify,blender_pbr,gltf_streams
from .dissection import DissectionJournal
from .measure_gltf_seed import PIN,BASE,COMMIT
from .reference_verifier import compare
from .measure_blender_pbr import _foreground


def measure(source_root,blender="blender",renders=None,validator=False):
    root=Path(source_root)
    for name,sha in PIN.items():
        if hashlib.sha256((root/name).read_bytes()).hexdigest()!=sha:
            raise ValueError("source hash mismatch: "+name)
    with tempfile.TemporaryDirectory(prefix="forge-pbr-glb-study-") as td:
        tmp=Path(td);j=DissectionJournal(tmp/"journal")
        t=time.perf_counter();graph,binding=gltf_streams.bind(root/"SciFiHelmet.gltf",root,j.blobs)
        bind_seconds=time.perf_counter()-t
        t=time.perf_counter();raw=pbr_glb.encode(graph,j.blobs);encode_seconds=time.perf_counter()-t
        t=time.perf_counter();verification=pbr_glb_verify.verify(graph,j.blobs,raw)
        verify_seconds=time.perf_counter()-t
        export=tmp/"export";export.mkdir();path=export/"scene.glb";path.write_bytes(raw)
        validation={"status":"UNMEASURED"}
        if validator:
            script=Path(__file__).resolve().parent.parent/"tools"/"validate-pbr-glb.cjs"
            proc=subprocess.run(["node",str(script),str(path)],capture_output=True,text=True,timeout=120)
            if not proc.stdout:raise RuntimeError("glTF Validator failed: "+proc.stderr[-2000:])
            result=json.loads(proc.stdout)
            validation={"status":"PASS" if proc.returncode==0 else "FAIL",
                        "version":result["validator"],"issues":result["issues"]}
        out=Path(renders).absolute() if renders else tmp/"renders"
        out.mkdir(parents=True,exist_ok=False)
        views=[]
        for i,view in enumerate(((1.4,-2.,1.1),(-1.5,-1.,.8),(.5,-1.,2.))):
            dest=out/str(i)
            receipt=blender_pbr.render(graph,j.blobs,dest,blender=blender,width=256,height=256,
                samples=16,view=view,reference=path,reference_root=export)
            score=compare(dest/"canonical.png",dest/"reference.png")
            fg=_foreground(dest/"reference.png")
            views.append({"view":view,"score":score,"foreground":fg,
                          "plan_hash":receipt["plan_hash"],"blender":receipt["worker"]["blender_version"],
                          "export_source":receipt["reference_evidence"]})
        return {"protocol":"forge.pbr-glb-study/1","source":BASE,"source_commit":COMMIT,
                "source_sha256":PIN,"source_bytes":sum((root/k).stat().st_size for k in PIN),
                "graph_hash":graph.source_hash,"binding_hash":binding["evidence_hash"],
                "binary_verification":verification,"khronos_validator":validation,
                "local_wall_seconds":{"bind":bind_seconds,"encode":encode_seconds,"verify":verify_seconds},
                "views":views,"passed":validation["status"]!="FAIL" and all(v["score"]["passed"] and
                    .10<=v["foreground"]["fraction"]<=.90 and v["foreground"]["rgb_std"]>=5 for v in views),
                "physical_timed_instant":"FAIL","realism":"FAIL","frontier_comparator":"UNMEASURED",
                "scope":"Static editable GLB binary parity and three Blender-imported render comparisons; "
                        "local CPU timings, not physical display or universal fidelity."}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--source-root",required=True,type=Path)
    p.add_argument("--blender",default="blender");p.add_argument("--out",required=True,type=Path)
    p.add_argument("--renders",type=Path);p.add_argument("--validator",action="store_true");a=p.parse_args()
    r=measure(a.source_root,a.blender,a.renders,a.validator)
    with a.out.open("x",encoding="utf-8") as f:json.dump(r,f,indent=2,sort_keys=True,allow_nan=False);f.write("\n")
    raise SystemExit(0 if r["passed"] else 2)


if __name__=="__main__":main()
