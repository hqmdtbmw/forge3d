import importlib.util
from pathlib import Path
import pytest
spec=importlib.util.spec_from_file_location("seam_summary",Path(__file__).resolve().parents[1]/"tools/summarize-seam-partition.py")
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)

def fixture():
    raw={p:{"raw_inferred":{"contacts":1,"uncertain":0,"candidates":2},
            "owned_inferred":{"contacts":1,"uncertain":0,"candidates":2},
            "observed":{"raw_contacts":1,"raw_uncertain":0,"candidates":2,
              "localized_contacts":1,"unclassified_contacts":0,"localized_uncertain":0,
              "unclassified_uncertain":0,"counts":{"CONTACT_WITHIN_EPSILON":{"localized":1,"unclassified":0},
              "UNRESOLVED":{"localized":0,"unclassified":0}},"suppressed_contacts":0,
              "max_localized_width_m":.001,"witnesses":{}}} for p in m.PARTS}
    totals={p:{s:{k:v for k,v in q.items() if type(v) is int and k!="suppressed_contacts"}
                for s,q in r.items()} for p,r in raw.items()}
    return {"protocol":"forge.seam-partition-scan/1","intervals":1,"totals":totals,
            "suppressed_contacts":0,"rows":[{"start_frame":1,"end_frame":1.25,"parts":raw}]}

def test_summary_keeps_localized_in_raw():
    r=m.summarize(fixture())
    assert r["totals"]["jacket"]["observed"]["raw_contacts"]==1
    assert r["suppressed_contacts"]==0

def test_summary_rejects_suppression():
    r=fixture();r["rows"][0]["parts"]["jacket"]["observed"]["suppressed_contacts"]=1
    with pytest.raises(ValueError):m.summarize(r)
