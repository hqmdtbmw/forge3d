import importlib.util
from pathlib import Path
import pytest
spec=importlib.util.spec_from_file_location("morph_summary",Path(__file__).resolve().parents[1]/"tools/summarize-portable-morphs.py")
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)

def fixture():
    fit={"input_sha256":{"scene":"s"},"output_sha256":"c","rank":2,"morph_targets":3,
         "frames":[1,2],"sampled_gate":"PASS","wall_ms":2}
    ex={"source_sha256":"c","glb_sha256":"g","baseline_no_morph":False,"bytes":12,"wall_ms":3}
    base={"source_sha256":"s","baseline_no_morph":True,"bytes":10,"wall_ms":2}
    glb={"input_sha256":{"scene":"s","glb":"g"},"correspondence":"source_vertex_id",
         "ambiguous_vertices":0,"linear_gltf":[{"p95_m":.0001,"max_m":.0002}],
         "tolerance_m":.001,"portable_gate":"PASS"}
    samples={"input_sha256":{"source":"s","candidate":"c"},"sample_step":.5,
             "holdout_gate":"PASS","rows":[{"cohort":c,"p95_m":.0001,"max_m":.0002}
                                          for c in ("train","holdout")]}
    return [fit,ex,base,glb,samples]

def test_summary_keeps_cost_and_unverified_gates():
    r=m.summarize(*fixture())
    assert r["size"]["delta_bytes"]==2 and not r["size"]["baseline_is_quality_equivalent"]
    assert r["gates"]["physical"]=="FAIL_NOT_CAPTURED"

def test_mixed_evidence_rejected():
    f=fixture();f[3]["input_sha256"]["glb"]="other"
    with pytest.raises(ValueError):m.summarize(*f)
