#!/usr/bin/env python3
"""Summarize bound gait/strain/body audits. Never promote a proxy to proof."""
import argparse
import hashlib
import json
from pathlib import Path


def digest(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda:f.read(1<<20),b""): h.update(chunk)
    return h.hexdigest()


def collect(prefix):
    suffixes={"motion":"motion.json","gait":"human-anatomy.json",
              "body":"inferred-body.json","strain":"scan-strain.json"}
    paths={key:Path(str(prefix)+suffix) for key,suffix in suffixes.items()}
    data={key:json.loads(path.read_text()) for key,path in paths.items()}
    motion,gait,body,strain=(data[k] for k in ("motion","gait","body","strain"))
    scene=motion["output_sha256"]
    if (gait["protocol"]!="forge.gait-anatomy-proxy/1" or
        body["protocol"]!="forge.inferred-body-audit/2" or
        strain["protocol"]!="forge.scan-strain-audit/1" or
        any(x["scene_sha256"]!=scene for x in (gait,body,strain)) or
        not body["unmasked_for_collision"] or len(gait["rows"])!=gait["frames"]):
        raise ValueError("inconsistent or unmasked audit evidence")
    return {
        "scene_sha256":scene,"motion_sha256":motion["motion_sha256"],
        "audit_sha256":{k:digest(p) for k,p in paths.items()},
        "sample_hz":gait["sample_hz"],"sample_count":gait["frames"],
        "max_capsule_overlap_mm":1000*gait["max_capsule_overlap_m"],
        "max_joint_speed_deg_s":gait["max_joint_speed_deg_s"],
        "max_pelvis_projection_mm":1000*motion["max_pelvis_projection_m"],
        "max_ankle_reach_error_mm":1000*motion["max_ankle_reach_error_m"],
        "max_sampled_p99_edge_strain":{part:max(r["strain"][part]["p99"]
             for r in strain["frames"]) for part in strain["frames"][0]["strain"]},
        "max_sampled_seam_gap_m":max(r["seam_max_m"] for r in strain["frames"]),
        "unmasked_intersection_pairs":[{"frame":r["frame"],**r["intersection_pairs"]["unmasked"]}
                                       for r in body["frames"]],
        "gait_proxy_pass":gait["proxy_pass"],
        "sampled_body_collision_pass":body["sampled_no_intersections"],
        "physical":"FAIL_NOT_CAPTURED","continuous_collision":"FAIL_NOT_TESTED",
        "realism":"FAIL_UNVERIFIED","frontier_comparison":"UNMEASURED"
    }


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--baseline-prefix",type=Path,required=True)
    p.add_argument("--candidate-prefix",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    if a.out.exists():p.error("fresh output required")
    old=collect(a.baseline_prefix);new=collect(a.candidate_prefix)
    if old["motion_sha256"]!=new["motion_sha256"]:
        raise ValueError("different motion inputs")
    result={"protocol":"forge.gait-repair-comparison/1","baseline":old,"candidate":new,
            "scope":"same pinned motion and source scan; sampled proxies only, not physical proof",
            "gates":{"physical_timed_instant":"FAIL","realism":"FAIL","continuous_collision":"FAIL",
                     "same_brief_frontier":"UNMEASURED","hour_export":"UNMEASURED"}}
    a.out.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")


if __name__=="__main__":main()
