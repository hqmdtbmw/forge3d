import importlib.util
from pathlib import Path
import pytest
spec=importlib.util.spec_from_file_location("verify_seam",Path(__file__).resolve().parents[1]/"tools/verify-seam-holdout.py")
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
def fixtures():
    scan={"protocol":"forge.seam-partition-scan/1","input_sha256":{"scene":"abc"},"epsilon_m":1e-5,
      "maximum_seam_width_m":.002,"suppressed_contacts":0,"rows":[{"start_frame":1,"end_frame":1.25,
      "parts":{"jacket":{"observed":{"counts":{"CONTACT_WITHIN_EPSILON":{"localized":3},"UNRESOLVED":{"localized":0}}}}}}]}
    hold={"protocol":"forge.shared-seam-certificate-audit/1","scene_sha256":"abc","epsilon_m":1e-5,
      "maximum_seam_width_m":.002,"suppressed_contacts":0,"rows":[{"start_frame":1,"end_frame":1.25,
      "part":"jacket","reasons":{"shared_edge_non_coplanar_interval":3}}]}
    return scan,hold
def test_verifies_and_detects_mismatch():
    a,b=fixtures();assert m.verify(a,b)["matched"]
    b["rows"][0]["reasons"]["shared_edge_non_coplanar_interval"]=2
    assert not m.verify(a,b)["matched"]
def test_rejects_unbound_scene():
    a,b=fixtures();b["scene_sha256"]="other"
    with pytest.raises(ValueError):m.verify(a,b)

def test_rejects_empty_and_duplicate_evidence():
    a,b=fixtures();b["rows"]=[]
    with pytest.raises(ValueError):m.verify(a,b)
    a,b=fixtures();b["rows"].append(b["rows"][0])
    with pytest.raises(ValueError):m.verify(a,b)
    a,b=fixtures();a["rows"].append(a["rows"][0])
    with pytest.raises(ValueError):m.verify(a,b)
