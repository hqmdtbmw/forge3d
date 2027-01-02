import math
import pytest
from forge.leg_reach import maximum_reach,ramp_swing_lifts,support_weight


def test_cosine_law_and_legacy_limit():
    assert maximum_reach(.5,.5)==pytest.approx(1.)
    assert maximum_reach(.5,.5,30)==pytest.approx(math.cos(math.pi/12))
    assert maximum_reach(.5,.5,25)<maximum_reach(.5,.5,15)


def test_rejects_invalid_anatomy_and_flex():
    for args in ((0,.5,0),(.5,-1,0),(.5,.5,90),(.5,.5,float("nan"))):
        with pytest.raises(ValueError):maximum_reach(*args)


def test_swing_ramp_has_zero_support_and_monotone_ease():
    z=ramp_swing_lifts([0.,.02,.02,.02,.02],[True,False,False,False,False],4)
    assert z[0]==0 and 0<z[1]<z[2]<z[3]<z[4]==pytest.approx(.02)
    with pytest.raises(ValueError):ramp_swing_lifts([.01],[True],33)


def test_support_anchor_remains_locked_during_low_swing():
    assert support_weight(6,8)==1.
    assert 0<support_weight(7,8)<1.
    assert support_weight(32,8)==0.
    assert support_weight(0,0)==1.
