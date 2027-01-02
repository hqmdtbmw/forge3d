import numpy as np
import pytest
from forge.human_rig import BONES
from forge.human_scan import read_obj
from forge.scan_binding import _adjacency,_distance,bind_part,cohere_bindings
from forge.scan_segmentation import segment

def dense(ids,weights):
    w=np.zeros((len(ids),len(BONES)))
    np.put_along_axis(w,ids,weights,axis=1)
    return w

def test_surface_distance_does_not_shortcut_touching_surfaces():
    p=np.array([[0,0,0],[0,1,0],[1,1,0],[1,0,0]],float)
    e=np.array([[0,1],[1,2],[2,3]])
    d=_distance(_adjacency(p,e),np.array([True,False,False,False]))
    assert np.allclose(d,[0,1,2,3])

def test_trouser_binding_cannot_follow_a_nearby_hand():
    p=[[-.14,.12,.77],[-.13,.12,.77],[-.12,.12,.77],[-.08,.05,.15]]
    ids,w,_=bind_part("trousers",p,[[0,1],[1,2],[2,3]])
    names=[BONES[int(i)][0] for row in ids for i in row]
    assert not any(n.startswith(("hand","forearm","upper_arm")) for n in names)
    assert np.allclose(w.sum(axis=1),1)

def test_shared_source_seam_has_identical_pruned_weights():
    p=[[.06,0,1.0],[.08,0,1.0],[.06,.03,1.02]]
    parts={"jacket":(p,[[0,1],[1,2],[2,0]],[1,2,3]),
           "trousers":(p,[[0,1],[1,2],[2,0]],[1,4,5])}
    out,meta=cohere_bindings(parts,iterations=2)
    assert meta["shared_source_vertices"]==1
    assert np.allclose(dense(*out["jacket"])[0],dense(*out["trousers"])[0])
    assert all(np.allclose(w.sum(axis=1),1) for _,w in out.values())

def test_duplicate_source_ids_are_rejected():
    with pytest.raises(ValueError,match="unique source"):
        cohere_bindings({"body":([[0,0,1],[1,0,1]],[[0,1]],[7,7])})

def test_segmentation_is_bijective_and_deterministic():
    m=read_obj("""v 0 0 .4 0 0 0
v 1 0 .4 0 0 0
v 0 1 .4 0 0 0
v 0 0 1.3 0 0 0
v 1 0 1.3 0 0 0
v 0 1 1.3 0 0 0
vt 0 0
vt 1 0
vt 0 1
f 1/1 2/2 3/3
f 4/1 5/2 6/3
""".splitlines())
    a,conf,meta=segment(m);b,_,_=segment(m)
    assert a==b
    assert sorted(i for ids in a.values() for i in ids)==[0,1]
    assert len(conf)==2 and meta["method"].startswith("source-specific")

def test_hidden_scan_artifact_does_not_pull_shoe_off_the_foot():
    p=[[-.08,.03,.02],[-.07,.04,.02],[-.09,.05,.03]]
    out,meta=cohere_bindings({
       "shoes":(p,[[0,1],[1,2],[2,0]],[11,12,13]),
       "scan_artifact":(p,[[0,1],[1,2],[2,0]],[11,22,23])
    },iterations=2)
    shoe=dense(*out["shoes"]);artifact=dense(*out["scan_artifact"])
    assert meta["shared_source_vertices"]==0
    assert shoe[0,[i for i,b in enumerate(BONES) if b[0]=="foot.L"][0]]==pytest.approx(1)
    assert not np.allclose(shoe[0],artifact[0])

def test_fast_boundary_extension_matches_scatter_reference():
    from forge.scan_binding import _extend_boundary
    rng=np.random.default_rng(91);n=30;k=5
    a=rng.integers(0,n,60);b=rng.integers(0,n,60);w=rng.random(60)+.1
    den=np.zeros(n);np.add.at(den,a,w);np.add.at(den,b,w)
    fixed=np.zeros(n,bool);fixed[[1,8,15]]=True
    c=np.zeros((n,k));c[fixed,:2]=rng.normal(size=(3,2))
    att=np.full(n,.9);expected=c.copy();boundary=c[fixed].copy()
    for _ in range(12):
        d=np.zeros_like(c)
        np.add.at(d,a,expected[b]*w[:,None]);np.add.at(d,b,expected[a]*w[:,None])
        expected=np.divide(d,den[:,None],out=np.zeros_like(d),where=den[:,None]>0)*att[:,None]
        expected[fixed]=boundary
    assert np.allclose(_extend_boundary(c,a,b,w,den,att,fixed,12),expected,atol=1e-14)
