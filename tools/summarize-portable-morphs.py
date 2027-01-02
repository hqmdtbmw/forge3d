#!/usr/bin/env python3
"""Bind fit, export, size baseline, source-ID GLB and holdout evidence."""
import argparse,hashlib,json
from pathlib import Path

def summarize(fit,export,baseline,glb,samples):
    src=fit["input_sha256"]["scene"];candidate=fit["output_sha256"]
    if (export["source_sha256"]!=candidate or baseline["source_sha256"]!=src or
        glb["input_sha256"]["scene"]!=src or glb["input_sha256"]["glb"]!=export["glb_sha256"] or
        samples["input_sha256"]["source"]!=src or samples["input_sha256"]["candidate"]!=candidate or
        not baseline["baseline_no_morph"] or export["baseline_no_morph"] or
        glb["correspondence"]!="source_vertex_id" or glb["ambiguous_vertices"]):
        raise ValueError("evidence does not bind the same source, candidate and export")
    if not glb["linear_gltf"] or not samples["rows"]:raise ValueError("empty evidence")
    def stats(rows):
        return {"samples":len(rows),"worst_p95_m":max(r["p95_m"] for r in rows),
                "max_m":max(r["max_m"] for r in rows)}
    train=[r for r in samples["rows"] if r["cohort"]=="train"]
    hold=[r for r in samples["rows"] if r["cohort"]=="holdout"]
    if not train or not hold:raise ValueError("both train and holdout required")
    return {"protocol":"forge.portable-morph-evidence/1","source_sha256":src,
      "candidate_sha256":candidate,"glb_sha256":export["glb_sha256"],"rank":fit["rank"],
      "morph_targets":fit["morph_targets"],"fit_step_frames":fit["frames"][1]-fit["frames"][0],
      "sample_step_frames":samples["sample_step"],"tolerance_m":glb["tolerance_m"],
      "blender_train":stats(train),"blender_holdout":stats(hold),"glb_linear":stats(glb["linear_gltf"]),
      "correspondence":glb["correspondence"],"ambiguous_vertices":glb["ambiguous_vertices"],
      "gates":{"fit":fit["sampled_gate"],"holdout":samples["holdout_gate"],
               "portable_glb":glb["portable_gate"],"physical":"FAIL_NOT_CAPTURED",
               "realism":"FAIL_UNVERIFIED","frontier":"UNMEASURED"},
      "size":{"baseline_bytes":baseline["bytes"],"corrected_bytes":export["bytes"],
              "delta_bytes":export["bytes"]-baseline["bytes"],
              "baseline_is_quality_equivalent":False},
      "host_single_run_ms":{"fit":fit["wall_ms"],"export":export["wall_ms"],
                            "baseline_export":baseline["wall_ms"]},
      "model_calls":0,"energy":"UNMEASURED",
      "scope":"One mesh and one clip; sampled parity only. No general viewer or physical pass."}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    names=("fit","export","baseline","glb","samples","out")
    for n in names:p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args()
    if a.out.exists() or a.out.is_symlink():raise ValueError("fresh output required")
    files={n:getattr(a,n) for n in names[:-1]}
    result=summarize(**{n:json.loads(f.read_text()) for n,f in files.items()})
    result["evidence_sha256"]={n:hashlib.sha256(f.read_bytes()).hexdigest() for n,f in files.items()}
    a.out.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")

if __name__=="__main__":main()
