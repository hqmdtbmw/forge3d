import numpy as np
import pytest
from forge.gait_trajectory import angular_speed,knee_flex,summary


def test_quaternion_sign_does_not_create_speed_spike():
    q=np.array([[1.,0,0,0],[-1.,0,0,0],[0.,0,0,1.]])
    assert np.allclose(angular_speed(q,2),[0,360])


def test_flex_and_invalid_limb():
    h=np.zeros((2,3));k=np.array([[0.,0,1],[0.,0,1]])
    a=np.array([[0.,0,2],[1.,0,1]])
    assert np.allclose(knee_flex(h,k,a),[0,90])
    with pytest.raises(ValueError):knee_flex(h,h,a)
    assert summary([0,1,2])["median"]==1
