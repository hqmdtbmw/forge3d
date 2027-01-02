#!/usr/bin/env python3
"""Bind independent joint, mesh, and foot audits to one retargeted scene."""
import argparse,hashlib,json
from pathlib import Path


def summarize(motion,joints,mesh,walk_base,walk_candidate):
    base=joints["sha256"]["baseline"];candidate=joints["sha256"]["candidate"]
    if (motion["output_sha256"]!=candidate or mesh["baseline_sha256"]!=base or
        mesh["candidate_sha256"]!=candidate or walk_base["scene_sha256"]!=base or
        walk_candidate["scene_sha256"]!=candidate or joints["sample_count"]<3 or
        not mesh["rows"] or not walk_base["cross_part_samples"] or not walk_candidate["cross_part_samples"]):
        raise ValueError("audit inputs do not describe the same scene pair")
    def joint(side):
        j=joints[side];speeds=list(j["local_joint_speed_deg_s"].values())
        return {"maximum_joint_speed_deg_s":max(x["max"] for x in speeds),
          "maximum_p99_joint_speed_deg_s":max(x["p99"] for x in speeds),
          "minimum_capsule_proxy_clearance_m":j["leg_capsule_proxy_clearance_m"]["min"],
          "minimum_knee_flex_deg":min(v["knee_flex_deg"]["min"] for v in j["limbs"].values())}
    def surfaces(side):
        out={}
        for part in ("jacket","trousers"):
            v=[r["parts"][part][side] for r in mesh["rows"]]
            out[part]={"max_p99_edge_ratio":max(x["p99"] for x in v),
                       "intersection_pair_sum":sum(x["unmasked_intersection_pairs"] for x in v)}
        return out
    def walk(w):
        return {"measurement":w["measurement"],
                "peak_cross_part_pairs":max(x["cross_part_pairs"] for x in w["cross_part_samples"])}
    return {"protocol":"forge.leg-reach-comparison/1","scene_sha256":{"baseline":base,"candidate":candidate},
      "settings":{k:motion.get(k) for k in ("minimum_knee_flex_deg","swing_ramp_frames","stride_scale","knee_clearance_target_mm")},
      "max_pelvis_projection_m":motion["max_pelvis_projection_m"],
      "max_ankle_reach_error_m":motion["max_ankle_reach_error_m"],
      "joint_hz":joints["sample_hz"],"joint_samples":joints["sample_count"],
      "joints":{"baseline":joint("baseline"),"candidate":joint("candidate")},
      "mesh_frames":[r["frame"] for r in mesh["rows"]],
      "mesh":{"baseline":surfaces("baseline"),"candidate":surfaces("candidate"),
              "intersection_regressions":mesh["intersection_regressions"],
              "strain_regressions":mesh["strain_regressions"],
              "remaining_intersection_pairs":mesh["remaining_intersection_pairs"]},
      "walk":{"baseline":walk(walk_base),"candidate":walk(walk_candidate)},
      "status":"FAIL_UNMASKED_COLLISIONS" if mesh["remaining_intersection_pairs"] else
               "FAIL_REGRESSION" if mesh["intersection_regressions"] or mesh["strain_regressions"] else
               "CANDIDATE_REQUIRES_REVIEW",
      "physical":"FAIL_NOT_CAPTURED","realism":"FAIL_UNVERIFIED","frontier_comparison":"UNMEASURED",
      "scope":"Sampled retarget diagnostics, not physical proof. Stride scaling changes the source trajectory."}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    names=("motion","joints","mesh","walk-base","walk-candidate","out")
    for n in names:p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args()
    if a.out.exists() or a.out.is_symlink():raise ValueError("fresh output required")
    files={n:getattr(a,n.replace("-","_")) for n in names[:-1]}
    obj={n:json.loads(f.read_text()) for n,f in files.items()}
    result=summarize(obj["motion"],obj["joints"],obj["mesh"],obj["walk-base"],obj["walk-candidate"])
    result["evidence_sha256"]={n:hashlib.sha256(f.read_bytes()).hexdigest() for n,f in files.items()}
    a.out.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")


if __name__=="__main__":main()
