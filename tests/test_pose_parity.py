import numpy as np
import pytest
from forge.pose_parity import distances,passes


def test_maximum_not_average_controls_gate():
    a=np.zeros((100,3));b=a.copy();b[-1,0]=.01
    row=distances(a,b)
    assert row["p95_m"]==0 and not passes([row],.001,0)


def test_ambiguity_and_invalid_inputs_fail_closed():
    row=distances([[0,0,0]],[[0,0,0]])
    assert passes([row],.001,0) and not passes([row],.001,1)
    with pytest.raises(ValueError):passes([],.001,0)
    with pytest.raises(ValueError):distances([[float('nan'),0,0]],[[0,0,0]])
