import numpy as np
import pytest
from forge.skin_contact_guard import guard


def test_guard_rechecks_neighbours_and_preserves_original():
    original=np.zeros((5,2));candidate=np.ones((5,2))
    faces=[(0,1,2),(2,3,4)]
    def oracle(w):
        if w[0,0]>0:return {0}
        if w[3,0]>0:return {1}
        return set()
    out,report=guard(candidate,original,faces,oracle)
    np.testing.assert_array_equal(out,original)
    assert report["round_face_counts"]==[1,1,0]
    assert not report["reverted_entire_part"]
    assert np.all(candidate==1)

def test_guard_rolls_back_whole_part_on_nonconvergence():
    original=np.zeros((4,2));candidate=np.ones((4,2))
    out,report=guard(candidate,original,[(0,1,2)],lambda w:{0} if np.any(w) else set(),rounds=1)
    assert report["reverted_entire_part"]
    np.testing.assert_array_equal(out,original)

def test_guard_rejects_invalid_oracle():
    with pytest.raises(ValueError):
        guard(np.ones((3,2)),np.zeros((3,2)),[(0,1,2)],lambda w:{3})

def test_position_only_matches_differentiable_skin():
    from forge.skin_contact_guard import positions
    from forge.pose_skin_fit import dual_quaternion_skin
    p=np.array([[1.,0.,0.],[0.,1.,0.]])
    ids=np.array([[0,1],[1,0]]);w=np.array([[.6,.4],[.2,.8]])
    q=np.array([[[1.,0.,0.,0.],[.8,0.,0.,.6]]])
    t=np.array([[[.1,0,0],[0,.3,0]]])
    np.testing.assert_allclose(positions(p,ids,w,q,t),dual_quaternion_skin(p,ids,w,q,t)[0],atol=1e-12)
