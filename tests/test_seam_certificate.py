import numpy as np
from forge.seam_certificate import certify

A=np.array([[0.,0,0],[1.,0,0],[.5,1,0]])
B=np.array([[0.,0,0],[1.,0,0],[.5,0,1]])
def check(b0,b1,**kw):return certify([1,2,3],[1,2,4],A,A,b0,b1,**kw)

def test_edge_localisation_is_bounded_for_entire_interval():
    q=check(B,B,max_width_m=.001)
    assert q["eligible"] and 0<q["max_distance_to_shared_edge_m"]<.001

def test_fold_through_coplanarity_is_not_certified():
    b=B.copy();b[2,2]=-1
    assert not check(B,b)["eligible"]
    flat=B.copy();flat[2]=[.5,.5,0]
    assert not check(flat,flat)["eligible"]

def test_unrelated_or_noncoincident_geometry_is_not_certified():
    assert not certify([1,2,3],[1,4,5],A,A,B,B)["eligible"]
    b=B.copy();b[0,0]=.01
    assert not check(b,b)["eligible"]
    assert not check(B,B,max_width_m=1e-8)["eligible"]
