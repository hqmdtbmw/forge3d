import numpy as np
import pytest
from forge.portable_morph import fit,nonnegative_modes


def test_full_rank_recovers_known_pre_skin_residual():
    a=np.tile(np.eye(3),(4,5,1,1));a[:,:,0,0]=.4
    base=np.zeros((4,5,3));target=base.copy()
    target[:, :, 0]=np.arange(4)[:,None]*.01
    basis,w,stats=fit(a,target,base,rank=4)
    pred=np.einsum("tnij,tnj->tni",a,np.einsum("tk,kni->tni",w,basis))
    assert np.max(np.abs(pred-target))<1e-12 and stats["compressed_max_m"]<1e-12


def test_singular_mapping_is_reported_not_hidden():
    a=np.tile(np.diag([1.,1.,0.]),(3,2,1,1));base=np.zeros((3,2,3));target=base.copy();target[:,:,2]=.1
    _,_,r=fit(a,target,base,rank=2)
    assert r["singular_values_below_cutoff"]==6 and r["direct_max_m"]==pytest.approx(.1)


def test_rank_and_invalid_data_rejected():
    with pytest.raises(ValueError):fit(np.zeros((2,1,3,3)),np.zeros((2,1,3)),np.zeros((2,1,3)),rank=3)


def test_nonnegative_reencoding_preserves_signed_and_constant_modes():
    rng=np.random.default_rng(17);basis=rng.normal(size=(5,7,3))
    w=rng.uniform(-.8,.6,size=(9,5));w[:,2]=.3
    b,c,offset=nonnegative_modes(basis,w)
    assert c.min()>=-1e-12 and c.max()<=1+1e-12
    assert np.allclose(np.einsum('tk,kni->tni',w,basis),
                       np.einsum('tk,kni->tni',c,b)+offset)
