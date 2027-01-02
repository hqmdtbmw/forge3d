import numpy as np
import pytest
from forge.parametric_body import _rot,_up,target_for,constrain_nearest,TARGETS

def test_coordinate_conversion_is_proper_rotation():
    a=_up(np.eye(3))
    assert np.isclose(np.linalg.det(a),1)

@pytest.mark.parametrize("a,b",[
    ([1.,0,0],[0,1.,0]),([1.,0,0],[-1.,0,0]),([0,0,1.],[0,0,1.])])
def test_rotation_aligns_axes_without_reflection(a,b):
    a=np.array(a);b=np.array(b);r=_rot(a,b)
    assert np.allclose(r@a,b)
    assert np.allclose(r.T@r,np.eye(3)) and np.isclose(np.linalg.det(r),1)

def test_target_mapping_follows_face_bone_ancestry():
    bones={"jaw":{"parent":"head"},"finger2-1.L":{"parent":"wrist.L"}}
    assert target_for("jaw",bones)=="head"
    assert target_for("finger2-1.L",bones)=="hand.L"
    assert target_for("upperleg02.R",bones)=="thigh.R"

def test_projection_preserves_unconstrained_input_and_reports_moves():
    body={"vertices":np.array([[0.,0.,.02],[0,0,0]]),
          "bone_indices":np.array([[0],[0]]),"bone_weights":np.ones((2,1)),
          "visible_mask":np.array([True,False])}
    out=constrain_nearest(body,lambda p,r,d:(np.array([0.,0.,0.]),np.array([0.,0.,1.])))
    assert out["vertices"][0,2]==pytest.approx(-.008)
    assert body["vertices"][0,2]==.02
    assert out["nearest_projection"]["corrected_vertices"]==1
    with pytest.raises(ValueError):constrain_nearest(body,lambda *a:None,margin=0)

def test_base_reader_filters_helpers_and_preserves_uv(tmp_path):
    from forge.parametric_body import read_base
    p=tmp_path/"base.obj"
    p.write_text("""v 0 0 0
v 1 0 0
v 0 1 0
vt 0 0
vt 1 0
vt 0 1
g body
f 1/1 2/2 3/3
g helper
f 1/1 3/3 2/2
""")
    v,uv,f=read_base(p)
    assert v.shape==(3,3) and uv.shape==(3,2)
    assert f==[((0,0),(1,1),(2,2))]

def test_non_cc0_source_is_rejected_before_fitting():
    from forge.parametric_body import fit_body
    with pytest.raises(ValueError,match="CC0"):
        fit_body(np.zeros((1,3)),np.zeros((1,2)),[],{"license":"unknown"},{"license":"CC0"})

def test_pins_have_complete_hashes_and_fixed_commit():
    import json,re
    from pathlib import Path
    p=json.loads((Path(__file__).resolve().parents[1]/"assets/makehuman-core-pins.json").read_text())
    assert re.fullmatch("[0-9a-f]{40}",p["commit"])
    assert all(re.fullmatch("[0-9a-f]{64}",f["sha256"]) and p["commit"] in f["url"]
               for f in p["files"].values())
