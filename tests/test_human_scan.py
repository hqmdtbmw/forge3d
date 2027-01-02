import pytest
from forge.human_scan import read_obj, classify_face, partition, split_part

def small():
    return read_obj("""v 0 0 1.3 .1 .3 .2
v 1 0 1.3 .1 .3 .2
v 0 1 1.3 .1 .3 .2
v 0 0 .3 .1 .1 .1
v 1 0 .3 .1 .1 .1
v 0 1 .3 .1 .1 .1
vt 0 0
vt 1 0
vt 0 1
vt .5 .5
f 1/1 2/2 3/3
f 4/4 5/2 6/3
""".splitlines())

def test_partition_is_bijective_and_preserves_uv_corners():
    m=small(); parts,confidence=partition(m)
    assert sorted(i for ids in parts.values() for i in ids)==[0,1]
    assert parts['jacket']==[0] and parts['trousers']==[1]
    ids,faces,uvs=split_part(m,parts['trousers'])
    assert ids==(3,4,5) and faces==((0,1,2),)
    assert uvs[0][0]==(.5,.5)
    assert len(confidence)==2

def test_relative_obj_indices_and_seams():
    m=read_obj("""v 0 0 0 1 0 0
v 1 0 0 1 0 0
v 0 1 0 1 0 0
vt 0 0
vt 1 0
vt 0 1
f -3/-3 -2/-2 -1/-1
""".splitlines())
    assert m.faces==(((0,0),(1,1),(2,2)),)

@pytest.mark.parametrize('line',[
 'v nan 0 1 0 0 0','v 0 0 0 2 0 0','vt inf 0','f 0/1 1/1 2/1',
 'f 1//1 2//1 3//1','f 1/1 1/1 1/1'])
def test_rejects_invalid_geometry(line):
    prefix=['v 0 0 0 1 0 0','v 1 0 0 1 0 0','v 0 1 0 1 0 0','vt 0 0']
    with pytest.raises((ValueError,IndexError)):
        read_obj(prefix+[line])


def test_semantic_masks_prevent_arm_weights_on_legs():
    import numpy as np
    from forge.human_rig import BONES,skin_weights
    p=[(-.10,0.,.60),(.18,-.13,.50),(-.14,.18,.81),(.38,-.12,.83)]
    c=[(.14,.14,.14),(.14,.14,.14),(.50,.32,.25),(.50,.32,.25)]
    ids,w=skin_weights(p,c)
    assert np.allclose(w.sum(axis=1),1)
    arms={i for i,b in enumerate(BONES) if b[0].startswith(('upper_arm','forearm','hand'))}
    assert all(sum(q for i,q in zip(ids[n],w[n]) if int(i) in arms)<1e-8 for n in (0,1))
    assert all(sum(q for i,q in zip(ids[n],w[n]) if int(i) in arms)>.5 for n in (2,3))


def test_sole_rigid_and_cross_leg_weights_do_not_leak():
    import numpy as np
    from forge.human_rig import BONES,skin_weights
    ids,w=skin_weights([(-.08,.10,.03),(.20,-.20,.03),(.04,0.,.50),(.08,0.,.50)],
                       [(.2,.2,.2)]*4)
    for row,side in ((0,"L"),(1,"R")):
        assert sum(q for b,q in zip(ids[row],w[row]) if BONES[int(b)][0]=="foot."+side)==pytest.approx(1.)
    for row,opposite in ((2,"R"),(3,"L")):
        assert sum(q for b,q in zip(ids[row],w[row]) if BONES[int(b)][0].endswith("."+opposite))<1e-8
    assert np.allclose(w.sum(axis=1),1)


def test_floor_mask_is_reversible_and_only_flags_outside_fragments():
    from forge.human_scan import ScanMesh,floor_artifact_faces
    # Synthetic geometry is a unit fixture, not a human realism proof.
    v=((-1.,-1.,.03),(-1.,1.,.03),(-.1,0.,.03),
       (.1,0.,.03),(1.,-1.,.03),(1.,1.,.03),
       (-2.,-2.,0.),(-1.8,-2.,0.),(-2.,-1.8,0.),
       (.3,-.2,0.),(.4,-.2,0.),(.3,-.1,0.))
    m=ScanMesh(v,tuple((0.,0.,0.) for _ in v),((0.,0.),),
               (((6,0),(7,0),(8,0)),((9,0),(10,0),(11,0))))
    assert floor_artifact_faces(m)=={0}
    assert len(m.faces)==2  # classification never mutates the source
