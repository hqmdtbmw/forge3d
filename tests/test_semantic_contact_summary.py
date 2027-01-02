import importlib.util
from pathlib import Path
import pytest

spec=importlib.util.spec_from_file_location("semantic_summary",
    Path(__file__).resolve().parents[1]/"tools/summarize-semantic-contact.py")
mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)

def example():
    counts={p:{s:{"candidates":1,"contacts":1,"uncertain":0} for s in mod.SURFACES} for p in mod.PARTS}
    return {"protocol":"forge.semantic-contact/1","intervals":1,"totals":counts,
            "rows":[{"start_frame":1,"end_frame":1.25,"parts":counts}],
            "semantic_linear_gate":"FAIL","ownership_coverage":"UNVERIFIED"}

def test_summary_preserves_all_surfaces_and_failure():
    r=mod.summarize(example())
    assert r["semantic_linear_gate"]=="FAIL" and r["ownership_coverage"]=="UNVERIFIED"
    assert r["rows"][0]["parts"]["jacket"]["observed_scan_skin"]["contacts"]==1

def test_summary_rejects_gate_forgery():
    r=example();r["semantic_linear_gate"]="PASS"
    with pytest.raises(ValueError):mod.summarize(r)
