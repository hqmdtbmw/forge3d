import importlib.util
from pathlib import Path
import pytest

spec=importlib.util.spec_from_file_location("contact_summary",
    Path(__file__).resolve().parents[1]/"tools/summarize-continuous-contact.py")
mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)

def fixture():
    q={"candidates":3,"contacts":1,"uncertain":0,"events":[{"a":1,"b":2}]}
    parts={p:q.copy() for p in mod.PARTS}
    raw={"protocol":"forge.linear-continuous-scan/1","scene_sha256":"a",
      "native_library_sha256":"b","intervals":1,"rows":[{"start_frame":1,"end_frame":1.25,"parts":parts}],
      "totals":{p:{k:q[k] for k in ("candidates","contacts","uncertain")} for p in mod.PARTS},
      "implementation_sha256":{},"sample_hz":120,"fps":30,"epsilon_m":1e-5,
      "subdivision_depth":8,"wall_ms":1,"linear_motion_gate":"FAIL"}
    parity={"protocol":"forge.native-contact-parity/1","scene_sha256":"a","library_sha256":"b","static_parity":"PASS"}
    return raw,parity

def test_summary_binds_inputs_and_preserves_counts():
    r,p=fixture();out=mod.summarize(r,p)
    assert out["totals"]["jacket"]["contacts"]==1
    assert out["physical"]=="FAIL_NOT_CAPTURED"

def test_summary_rejects_mismatched_evidence():
    r,p=fixture();p["scene_sha256"]="different"
    with pytest.raises(ValueError):mod.summarize(r,p)
    r,p=fixture();r["totals"]["jacket"]["contacts"]=0
    with pytest.raises(ValueError):mod.summarize(r,p)
