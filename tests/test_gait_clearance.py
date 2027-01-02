import numpy as np
import pytest
from forge.gait_anatomy import segment_distance, sample
from forge.gait_clearance import (segment_distance_array, knee_candidates,
                                  clearance_table, solve)


def test_broadcast_distance_matches_independent_scalar_reference():
    rng=np.random.default_rng(12)
    segments=rng.normal(size=(4,300,3))
    segments[:,0]=[[0,0,0],[0,0,0],[1,0,0],[1,0,0]]
    segments[:,1]=[[0,0,0],[1,0,0],[.5,-1,0],[.5,1,0]]
    segments[:,2]=[[0,0,0],[1,0,0],[0,1,0],[1,1,0]]
    actual=segment_distance_array(*segments)
    expected=[segment_distance(*row) for row in segments.transpose(1,0,2)]
    np.testing.assert_allclose(actual,expected,rtol=1e-10,atol=1e-10)


def test_knee_rotation_keeps_endpoints_and_both_bone_lengths():
    leg=np.array([[0.,0.,1.],[.1,.2,.5],[0.,0.,0.],[0.,.15,0.]])
    candidates=knee_candidates(leg,np.deg2rad([-60,0,60]))
    for candidate in candidates:
        np.testing.assert_array_equal(candidate[[0,2,3]],leg[[0,2,3]])
        for i in (0,1):
            assert np.linalg.norm(candidate[i+1]-candidate[i]) == pytest.approx(
                np.linalg.norm(leg[i+1]-leg[i]))
    np.testing.assert_allclose(candidates[1],leg,atol=1e-12)


def test_clearance_table_matches_full_independent_audit():
    legs=np.array([[[0,0,1],[.08,.2,.55],[0,0,.1],[0,.15,.05]],
                   [[.18,0,1],[.1,.2,.55],[.18,0,.1],[.18,.15,.05]]],float)
    result=clearance_table(legs[:1],legs[1:])[0,0]
    expected=sample(dict(zip(("L","R"),legs)))["minimum_capsule_clearance_m"]
    assert result == pytest.approx(expected,abs=1e-10)


def test_temporal_solver_preserves_endpoints_and_reduces_collision():
    legs=np.array([[[-.09,0,1],[.02,.2,.55],[-.09,0,.1],[-.09,.15,.05]],
                   [[.09,0,1],[-.02,.2,.55],[.09,0,.1],[.09,.15,.05]]],float)
    poses=np.repeat(legs[None],5,axis=0)
    result=solve(poses)
    assert result["clearance_before_m"].min()<0
    assert result["clearance_after_m"].min()>result["clearance_before_m"].min()
    np.testing.assert_allclose(result["poses"][:,:,[0,2,3]],poses[:,:,[0,2,3]],atol=1e-12)
    np.testing.assert_allclose(result["angles_rad"],np.repeat(result["angles_rad"][:1],5,axis=0))
    for i in (0,1):
        np.testing.assert_allclose(np.linalg.norm(np.diff(result["poses"][:,:,i:i+2],axis=2),axis=-1),
                                   np.linalg.norm(np.diff(poses[:,:,i:i+2],axis=2),axis=-1))


def test_infeasible_geometry_is_not_reported_as_clear():
    leg=np.array([[0,0,1],[.1,.2,.5],[0,0,.1],[0,.15,0]],float)
    result=solve(np.array([[leg,leg]]))
    assert result["clearance_after_m"].min()<0  # fixed, coincident feet
    with pytest.raises(ValueError):
        solve(np.full((1,2,4,3),np.nan))
    with pytest.raises(ValueError):
        knee_candidates([[0,0,1],[0,0,.5],[0,0,0],[0,1,0]],[0])
    with pytest.raises(ValueError):
        solve(np.array([[leg,leg]]),max_degrees=90)
