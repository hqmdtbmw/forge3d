import numpy as np
import pytest
from forge.seam_partition import partition

A=np.array([[[0.,0,0],[1,0,0],[.5,1,0]]])
B=np.array([[[0.,0,0],[1,0,0],[.5,0,1]]])
def q(kind="CONTACT_WITHIN_EPSILON"):
    return {"contacts":int(kind=="CONTACT_WITHIN_EPSILON"),"uncertain":int(kind=="UNRESOLVED"),
      "candidates":1,"truncated":False,"events":[{"a":0,"b":0,"kind":kind,"lo":.5,"hi":.5}]}
def test_localized_contact_is_retained_in_raw_and_not_suppressed():
    r=partition(q(),[[1,2,3]],[[1,2,4]],A,A,B,B)
    assert r["raw_contacts"]==1 and r["suppressed_contacts"]==0
    assert r["counts"]["CONTACT_WITHIN_EPSILON"]["localized"]==1
def test_uncertainty_remains_a_failure_even_when_localized():
    r=partition(q("UNRESOLVED"),[[1,2,3]],[[1,2,4]],A,A,B,B)
    assert r["nonlocal_or_unresolved"]==1 and r["raw_uncertain"]==1
def test_nonlocal_and_truncated_fail_closed():
    r=partition(q(),[[1,2,3]],[[4,5,6]],A,A,B,B)
    assert r["nonlocal_or_unresolved"]==1
    bad=q();bad["truncated"]=True
    with pytest.raises(ValueError):partition(bad,[[1,2,3]],[[1,2,4]],A,A,B,B)
    bad=q();bad["contacts"]=2
    with pytest.raises(ValueError):partition(bad,[[1,2,3]],[[1,2,4]],A,A,B,B)


def test_rejects_malformed_ids_timing_and_counts():
    with pytest.raises(ValueError):partition(q(),[[1.,2.,3.]],[[1,2,4]],A,A,B,B)
    with pytest.raises(ValueError):partition(q(),[[1,1,3]],[[1,2,4]],A,A,B,B)
    bad=q();bad["events"][0]["hi"]=float("nan")
    with pytest.raises(ValueError):partition(bad,[[1,2,3]],[[1,2,4]],A,A,B,B)
    bad=q();bad["candidates"]=0
    with pytest.raises(ValueError):partition(bad,[[1,2,3]],[[1,2,4]],A,A,B,B)
