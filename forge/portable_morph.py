"""Low-rank pre-skin morph residuals for a sampled DQ-to-linear conversion.

This is a clip-specific approximation. It does not certify interpolation,
arbitrary poses, a glTF export, or physical/visual quality.
"""
import numpy as np


def fit(linear, source, baseline, rank=12, rcond=1e-5):
    a=np.asarray(linear,float);src=np.asarray(source,float);base=np.asarray(baseline,float)
    if (a.ndim!=4 or a.shape[-2:]!=(3,3) or src.shape!=a.shape[:2]+(3,) or
        base.shape!=src.shape or not len(a) or not a.shape[1] or
        not all(np.isfinite(x).all() for x in (a,src,base)) or
        type(rank) is not int or not 1<=rank<=min(32,len(a)) or not 0<rcond<1):
        raise ValueError("invalid morph fit")
    u,s,vh=np.linalg.svd(a,full_matrices=False)
    keep=s>rcond*s[...,:1]
    d=src-base
    coeff=np.einsum("...ji,...j->...i",u,d)
    coeff=np.divide(coeff,s,out=np.zeros_like(coeff),where=keep)
    delta=np.einsum("...ji,...j->...i",vh,coeff)
    flat=delta.reshape(len(a),-1)
    # The small temporal Gram matrix avoids a large spatial SVD.
    val,vec=np.linalg.eigh(flat@flat.T)
    order=np.argsort(-val,kind="stable")[:rank]
    modes=vec[:,order].copy()
    for j in range(rank):
        pivot=int(np.argmax(np.abs(modes[:,j])))
        if modes[pivot,j]<0:modes[:,j]*=-1
    basis=(modes.T@flat).reshape(rank,a.shape[1],3)
    weights=modes
    reconstructed=np.einsum("tk,kni->tni",weights,basis)
    error=np.linalg.norm(np.einsum("tnij,tnj->tni",a,reconstructed)-d,axis=-1)
    direct=np.linalg.norm(np.einsum("tnij,tnj->tni",a,delta)-d,axis=-1)
    return basis,weights,{"rank":rank,"singular_values_below_cutoff":int((~keep).sum()),
        "direct_max_m":float(direct.max()),"compressed_p95_m":float(np.quantile(error,.95)),
        "compressed_max_m":float(error.max()),"max_rest_delta_m":float(np.linalg.norm(delta,axis=-1).max())}


def nonnegative_modes(basis, weights):
    """Represent signed modes with [0,1] weights plus one constant offset.

    Some glTF importers clamp negative morph weights. This affine change of
    basis is algebraically exact on the fitted interval and keeps the original
    mesh as the Basis. Linear interpolation commutes with the transformation.
    """
    b=np.asarray(basis,float);w=np.asarray(weights,float)
    if (b.ndim!=3 or b.shape[-1]!=3 or w.ndim!=2 or w.shape[1]!=len(b) or
        not len(w) or not np.isfinite(b).all() or not np.isfinite(w).all()):
        raise ValueError("invalid morph modes")
    lo=w.min(axis=0);span=w.max(axis=0)-lo
    safe=np.where(span>1e-12,span,1.)
    encoded=(w-lo)/safe
    scaled=b*safe[:,None,None]
    offset=np.einsum("k,kni->ni",lo,b)
    return scaled,encoded,offset
