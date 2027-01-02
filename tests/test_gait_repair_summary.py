import importlib.util
import json
from pathlib import Path
import pytest

spec=importlib.util.spec_from_file_location("gait_summary",
    Path(__file__).resolve().parents[1]/"tools/summarize-gait-repair.py")
summary=importlib.util.module_from_spec(spec);spec.loader.exec_module(summary)

def evidence(tmp_path):
    scene="a"*64
    docs={
      "motion.json":{"output_sha256":scene,"motion_sha256":"b"*64,
                     "max_pelvis_projection_m":.1,"max_ankle_reach_error_m":.001},
      "human-anatomy.json":{"protocol":"forge.gait-anatomy-proxy/1","scene_sha256":scene,
        "sample_hz":120,"frames":1,"rows":[{}],"max_capsule_overlap_m":.01,
        "max_joint_speed_deg_s":50,"proxy_pass":False},
      "inferred-body.json":{"protocol":"forge.inferred-body-audit/2","scene_sha256":scene,
        "unmasked_for_collision":True,"sampled_no_intersections":False,
        "frames":[{"frame":1,"intersection_pairs":{"unmasked":{"jacket":2}}}]},
      "scan-strain.json":{"protocol":"forge.scan-strain-audit/1","scene_sha256":scene,
        "frames":[{"seam_max_m":0,"strain":{"jacket":{"p99":2}}}]}}
    for k,v in docs.items():(tmp_path/("test-"+k)).write_text(json.dumps(v))
    return tmp_path/"test-"

def test_summary_never_promotes_sampled_proxy_to_physical_pass(tmp_path):
    result=summary.collect(evidence(tmp_path))
    assert result["gait_proxy_pass"] is False
    assert result["physical"]=="FAIL_NOT_CAPTURED"
    assert result["continuous_collision"]=="FAIL_NOT_TESTED"
    assert len(result["audit_sha256"])==4

def test_summary_rejects_scene_mismatch_and_masked_collision(tmp_path):
    prefix=evidence(tmp_path);p=tmp_path/"test-inferred-body.json"
    doc=json.loads(p.read_text());doc["unmasked_for_collision"]=False;p.write_text(json.dumps(doc))
    with pytest.raises(ValueError):summary.collect(prefix)
    doc["unmasked_for_collision"]=True;doc["scene_sha256"]="different";p.write_text(json.dumps(doc))
    with pytest.raises(ValueError):summary.collect(prefix)
