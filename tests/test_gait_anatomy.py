import numpy as np
import pytest
from forge.gait_anatomy import segment_distance,trimmed,angle_deg,sample

def test_segment_distance_crossing_parallel_and_degenerate():
    assert segment_distance([0,0,0],[1,0,0],[.5,-1,0],[.5,1,0])==pytest.approx(0)
    assert segment_distance([0,0,0],[1,0,0],[0,1,0],[1,1,0])==pytest.approx(1)
    assert segment_distance([0,0,0],[0,0,0],[1,0,0],[1,0,0])==pytest.approx(1)
    with pytest.raises(ValueError):segment_distance([float("nan"),0,0],[1,0,0],[0,0,0],[0,1,0])

def test_gait_proxy_reports_lateral_order_and_bend():
    legs={s:np.array([[x,0,1],[x,0,.5],[x,0,.1],[x,.15,.03]]) for s,x in (("L",-.1),("R",.1))}
    r=sample(legs)
    assert r["ankle_lateral_m"]==pytest.approx(.2)
    assert r["knee_flexion_deg"]["L"]==pytest.approx(0)
    assert len(r["pairs"])==9 and r["minimum_capsule_clearance_m"]>0
    with pytest.raises(ValueError):angle_deg([0,0,0],[1,0,0])
    with pytest.raises(ValueError):trimmed([0,0,0],[1,0,0],.5)
