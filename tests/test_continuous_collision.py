import shutil
import numpy as np
import pytest
from forge.continuous_collision import ContinuousContact,build_native


@pytest.fixture(scope="module")
def native(tmp_path_factory):
    compiler=shutil.which("c++")
    if not compiler:pytest.skip("explicit C++ compiler unavailable")
    return ContinuousContact(build_native(tmp_path_factory.mktemp("ccd")/"contact.so",compiler))


def triangle(z=0):
    return np.array([[[0.,0.,z],[1.,0.,z],[0.,1.,z]]])


def test_detects_mid_interval_contact_and_reports_truncation(native):
    a=triangle();b0=triangle(-1);b1=triangle(1)
    q=native.query(a,a,b0,b1,max_events=0)
    assert q["contacts"]==1 and not q["separated"] and q["truncated"]
    q=native.query(a,a,b0,b1)
    assert q["events"][0]["kind"]=="CONTACT_WITHIN_EPSILON"
    assert q["events"][0]["lo"]==pytest.approx(.5)


def test_separation_and_unresolved_are_distinct(native):
    a=triangle();b0=triangle()+np.array([-1.2,2.8,0]);b1=triangle()+np.array([2.8,-1.2,0])
    shallow=native.query(a,a,b0,b1,depth=0)
    deep=native.query(a,a,b0,b1,depth=12)
    assert shallow["uncertain"]==1 and not shallow["separated"]
    assert deep["separated"] and not deep["truncated"]
    assert native.query(a,a,triangle(2),triangle(2))["separated"]


def test_contact_between_sample_midpoints_cannot_be_called_separated(native):
    a=triangle();q=native.query(a,a,triangle(-.37),triangle(.63),depth=10)
    assert q["contacts"]+q["uncertain"]>=1
    assert not q["separated"]


def test_edge_face_and_coplanar_overlap(native):
    a=triangle()
    crossing=np.array([[[.2,.2,-1],[.2,.2,1],[.3,.2,1]]])
    assert native.query(a,a,crossing,crossing)["contacts"]==1
    coplanar=np.array([[[.2,.2,0],[.8,.2,0],[.2,.8,0]]])
    assert native.query(a,a,coplanar,coplanar)["contacts"]==1


def test_invalid_inputs_fail_closed(native):
    a=triangle()
    with pytest.raises(ValueError):native.query(a,a,a,np.full_like(a,np.nan))
    with pytest.raises(ValueError):native.query(a,a,a,a,depth=-1)
    with pytest.raises(ValueError):native.query(a,a,a,a,epsilon_m=0)
    with pytest.raises(ValueError):native.query(a,a,a[:0],a)
    with pytest.raises(ValueError):native.query(a[:0],a[:0],a,a)
    with pytest.raises(ValueError):native.query(a+1e15,a+1e15,a,a)


def test_random_crossing_times_never_report_separation(native):
    rng=np.random.default_rng(819)
    offsets=np.zeros((50,1,3));offsets[:,0,0]=3*np.arange(50)
    a=np.broadcast_to(triangle(),(50,3,3)).copy()+offsets
    b0=a.copy();b1=a.copy()
    b0[:,:,2]=-rng.uniform(.1,2.,(50,1))
    b1[:,:,2]=rng.uniform(.1,2.,(50,1))
    result=native.query(a,a,b0,b1,depth=12,max_events=100)
    assert not result["separated"]
    assert result["contacts"]+result["uncertain"]==50
    assert {(e["a"],e["b"]) for e in result["events"]}=={(i,i) for i in range(50)}
