import numpy as np
import pytest
from forge.human_rig import BONES
from forge.scan_binding import regularize_bindings

N=len(BONES)
def binding(n, bone):
    return np.tile([bone,0,0,0],(n,1)),np.tile([1.,0,0,0],(n,1))
def dense(pair):
    ids,w=pair
    out=np.zeros((len(ids),N))
    np.add.at(out,(np.arange(len(ids))[:,None],ids),w)
    return out

def fixture():
    parts={"jacket":([[0,0,1],[1,0,1],[2,0,1]],[[0,1],[1,2]],[1,2,3]),
           "trousers":([[2,0,1],[3,0,1]],[[0,1]],[3,4]),
           "shoes":([[0,2,.05],[1,2,.2]],[[0,1]],[5,6]),
           "scan_artifact":([[0,2,.05]],np.empty((0,2),int),[5])}
    b={"jacket":binding(3,1),"trousers":binding(2,1),
       "shoes":binding(2,2),"scan_artifact":binding(1,3)}
    b["jacket"][0][1,0]=4
    return parts,b

def test_smoothing_preserves_seams_anchors_normalization_and_artifacts():
    p,b=fixture();o,meta=regularize_bindings(p,b,iterations=20)
    assert meta["fixed_vertices"]==1
    np.testing.assert_allclose(dense(o["jacket"])[-1],dense(o["trousers"])[0])
    np.testing.assert_allclose(dense(o["shoes"])[0],dense(b["shoes"])[0])
    np.testing.assert_allclose(dense(o["scan_artifact"]),dense(b["scan_artifact"]))
    assert not np.allclose(dense(o["jacket"])[1],dense(b["jacket"])[1])
    for pair in o.values():
        assert pair[0].shape[1]==4
        np.testing.assert_allclose(pair[1].sum(axis=1),1)
        assert np.min(pair[1])>=0

def test_disconnected_coincident_source_vertices_do_not_share_weights():
    p={"jacket":([[0,0,1],[1,0,1]],[[0,1]],[1,2]),
       "trousers":([[0,0,1],[1,0,1]],[[0,1]],[3,4])}
    b={"jacket":binding(2,1),"trousers":binding(2,2)}
    o,_=regularize_bindings(p,b,iterations=10)
    np.testing.assert_allclose(dense(o["jacket"]),dense(b["jacket"]))
    np.testing.assert_allclose(dense(o["trousers"]),dense(b["trousers"]))

def test_reject_bad_topology_and_inconsistent_shared_vertex():
    p,b=fixture()
    p["trousers"]=([[8,0,1],[3,0,1]],[[0,1]],[3,4])
    with pytest.raises(ValueError,match="inconsistent position"):
        regularize_bindings(p,b)
    with pytest.raises(ValueError):
        regularize_bindings(*fixture(),iterations=-1)
    with pytest.raises(ValueError):
        regularize_bindings(*fixture(),diffusion=float("nan"))
