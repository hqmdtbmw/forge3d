import importlib.util
from pathlib import Path
import pytest
spec=importlib.util.spec_from_file_location("leg_summary",Path(__file__).resolve().parents[1]/"tools/summarize-leg-reach.py")
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)

def fixture():
    j={"sha256":{"baseline":"a","candidate":"b"},"sample_count":3,"sample_hz":120}
    side={"local_joint_speed_deg_s":{"x":{"max":3,"p99":2}},
          "leg_capsule_proxy_clearance_m":{"min":.006},
          "limbs":{"L":{"knee_flex_deg":{"min":10}},"R":{"knee_flex_deg":{"min":11}}}}
    j.update(baseline=side,candidate=side)
    mesh={"baseline_sha256":"a","candidate_sha256":"b","intersection_regressions":[],
          "strain_regressions":[],"remaining_intersection_pairs":1,
          "rows":[{"frame":2,"parts":{p:{"baseline":{"p99":2,"unmasked_intersection_pairs":1},
                                       "candidate":{"p99":1.5,"unmasked_intersection_pairs":1}}
                                      for p in ("jacket","trousers")}}]}
    motion={"output_sha256":"b","max_pelvis_projection_m":.1,"max_ankle_reach_error_m":0}
    walk=lambda x:{"scene_sha256":x,"measurement":{},"cross_part_samples":[{"cross_part_pairs":0}]}
    return [motion,j,mesh,walk("a"),walk("b")]

def test_summary_never_promotes_remaining_collisions():
    assert m.summarize(*fixture())["status"]=="FAIL_UNMASKED_COLLISIONS"

def test_summary_rejects_mixed_scene_evidence():
    f=fixture();f[-1]["scene_sha256"]="wrong"
    with pytest.raises(ValueError):m.summarize(*f)
