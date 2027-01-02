import math
import pytest
from forge.observed_arm import geodesic_weights,lift_delta


def test_geodesic_respects_disconnected_surfaces():
    v=[(0,0,0),(.02,0,0),(.04,0,0),(.06,0,0),(.001,0,0)]
    w=geodesic_weights(v,[(0,1),(1,2),(2,3)],[0],.05)
    assert w[0]==1 and 1>w[1]>w[2]>0 and w[3]==w[4]==0


def test_rigid_core_preserves_distances_and_static_anchor():
    a=(.02,.2,1.23);b=(.05,.19,1.21)
    def moved(v):
        d=lift_delta(v,1)
        return tuple(x+y for x,y in zip(v,d))
    assert math.dist(moved(a),moved(b))==pytest.approx(math.dist(a,b),abs=1e-12)
    assert lift_delta(a,0)==(0.,0.,0.)
    assert lift_delta(a,1)[2]>0


def test_invalid_lift_and_graph_rejected():
    with pytest.raises(ValueError):lift_delta((0,0,0),1,math.pi)
    with pytest.raises(ValueError):geodesic_weights([(0,0,0)],[(0,2)],[0],.1)
