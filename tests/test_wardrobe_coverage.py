import math
import pytest
from forge.wardrobe_coverage import allowed,choose,erode_labels

def test_anatomical_exposure_is_never_hidden():
    for n in ("head","neck","hand.L","hand.R"):
        assert allowed(n,1.2)==()
    assert allowed("thigh.L",.6)==("trousers",)
    assert "jacket" in allowed("forearm.R",.95)

def test_uncertain_or_boundary_hits_do_not_mask_skin():
    assert choose([("jacket",.02,.01,.01)],("jacket",)) is None
    assert choose([("jacket",.02,.04,.09)],("jacket",)) is None
    assert choose([("jacket",math.nan,.04,0)],("jacket",)) is None
    assert choose([("trousers",.02,.04,0)],("jacket",)) is None
    assert choose([("jacket",.03,.04,.01)],("jacket",))=="jacket"

def test_erosion_keeps_boundary_faces_unmasked():
    faces=[(0,1,2),(0,2,3)]
    assert erode_labels(faces,["jacket","jacket","jacket",None])==[None,"jacket",None,None]
    with pytest.raises(ValueError):erode_labels([(0,1,9)],[None,None])
