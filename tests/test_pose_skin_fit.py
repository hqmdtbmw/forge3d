import numpy as np
import pytest
from forge.pose_skin_fit import dual_quaternion_skin,fit


def fixture():
    p=np.array([[0.,0.,0.],[1.,0.,0.],[0.,1.,0.]])
    ids=np.tile([0,1],(3,1))
    w=np.array([[.9,.1],[.1,.9],[.8,.2]])
    q=np.zeros((2,2,4));q[...,0]=1
    t=np.zeros((2,2,3));t[:,1,0]=[.6,1.]
    return p,ids,w,q,t

def test_dual_quaternion_translation_and_weight_derivative():
    p,ids,w,q,t=fixture()
    x,j=dual_quaternion_skin(p,ids,w,q,t)
    np.testing.assert_allclose(x[0],p+w[:,1,None]*np.array([.6,0,0]))
    eps=1e-6;w1=w.copy();w1[:,0]+=eps;w1[:,1]-=eps
    xp,_=dual_quaternion_skin(p,ids,w1,q,t)
    np.testing.assert_allclose((xp-x)/eps,j[:,:,0]-j[:,:,1],atol=1e-8)

def test_rotated_dual_quaternion_derivative_matches_finite_difference():
    p,ids,w,q,t=fixture();q[:,1]=[np.cos(.4),0,0,np.sin(.4)]
    x,j=dual_quaternion_skin(p,ids,w,q,t)
    eps=1e-6;w1=w.copy();w1[:,0]+=eps;w1[:,1]-=eps
    xp,_=dual_quaternion_skin(p,ids,w1,q,t)
    np.testing.assert_allclose((xp-x)/eps,j[:,:,0]-j[:,:,1],atol=2e-6)

def test_fit_preserves_fixed_seams_support_and_simplex():
    p,ids,w,q,t=fixture();edges=np.array([[0,1],[0,2],[1,2]])
    normals=np.zeros((2,3,3));signed=np.full((2,3),np.inf)
    fixed=np.array([True,False,False])
    out,stats=fit(p,edges,ids,w,q,t,normals,signed,fixed,steps=24)
    np.testing.assert_array_equal(out[fixed],w[fixed])
    np.testing.assert_allclose(out.sum(axis=1),1)
    assert np.min(out)>=0 and stats["status"]=="CANDIDATE_REQUIRES_INDEPENDENT_AUDIT"
    assert max(stats["p99_after_by_frame"])<max(stats["p99_before_by_frame"])
    np.testing.assert_array_equal(w,fixture()[2])  # input unchanged

def test_invalid_contact_and_transforms_reject():
    p,ids,w,q,t=fixture();edges=np.array([[0,1]])
    n=np.zeros((2,3,3));d=np.zeros((2,3))
    with pytest.raises(ValueError):fit(p,edges,ids,w,q,t,n,d,[False]*3,steps=1)
    with pytest.raises(ValueError):dual_quaternion_skin(p,ids,w*2,q,t)
    with pytest.raises(ValueError):dual_quaternion_skin(p,ids,w,q*2,t)


def test_pose_budget_is_measured_after_nonlinear_fit():
    p,ids,w,q,t=fixture();e=np.array([[0,1],[0,2],[1,2]])
    out,stats=fit(p,e,ids,w,q,t,np.zeros((2,3,3)),np.full((2,3),np.inf),
                  [True,False,False],steps=1,max_pose_delta_m=.001)
    assert stats["max_position_delta_m"]<=.001+1e-9
    assert stats["clipped_vertices"]>0
    np.testing.assert_array_equal(out[0],w[0])
