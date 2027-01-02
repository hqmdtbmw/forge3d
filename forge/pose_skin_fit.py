"""Pose-aware, contact-constrained fitting of editable dual-quaternion skin weights.

A candidate compiler pass, not a cloth simulator or collision certificate. It
keeps each vertex's existing bone support and fixed seam weights. All results
must be checked in the target DCC on held-out poses and unmasked geometry.
"""
from __future__ import annotations
import numpy as np


def multiply(a,b):
    a,b=np.broadcast_arrays(a,b)
    s=a[...,0]*b[...,0]-np.sum(a[...,1:]*b[...,1:],axis=-1)
    v=a[...,0,None]*b[...,1:]+b[...,0,None]*a[...,1:]+np.cross(a[...,1:],b[...,1:])
    return np.concatenate((s[...,None],v),axis=-1)


def conjugate(q):
    out=q.copy();out[...,1:]*=-1
    return out


def dual_quaternion_skin(points,ids,weights,rotations,translations):
    """Return posed positions and their derivatives wrt each influence weight.

    Coordinates and transforms must be in the same rest frame. Quaternions
    are wxyz, bone transforms are rest-to-pose rigid transforms. The result
    matches Blender's preserve-volume armature for the supported poses;
    the adapter must measure that parity before accepting a fit.
    """
    p=np.asarray(points,float);ids=np.asarray(ids,int);w=np.asarray(weights,float)
    r=np.asarray(rotations,float);t=np.asarray(translations,float)
    if (p.ndim!=2 or p.shape[1]!=3 or ids.ndim!=2 or ids.shape!=w.shape or
        len(ids)!=len(p) or r.ndim!=3 or r.shape[-1]!=4 or
        t.shape!=r.shape[:2]+(3,) or np.any(ids<0) or np.any(ids>=r.shape[1]) or
        not all(np.isfinite(x).all() for x in (p,w,r,t)) or np.any(w<0) or
        not np.allclose(w.sum(axis=1),1.) or
        not np.allclose(np.linalg.norm(r,axis=-1),1.,atol=1e-5)):
        raise ValueError("invalid rigid skin inputs")
    q=r[:,ids,:];q=q*np.where(q[...,0:1]<0,-1.,1.)
    tr=t[:,ids,:]
    tq=np.concatenate((np.zeros(tr.shape[:-1]+(1,)),tr),axis=-1)
    dual=.5*multiply(tq,q)
    real=np.sum(w[None,...,None]*q,axis=2)
    imag=np.sum(w[None,...,None]*dual,axis=2)
    pq=np.concatenate((np.zeros((len(p),1)),p),axis=-1)[None,...]
    rr=np.sum(real*real,axis=-1)
    if np.any(rr<1e-12):raise ValueError("degenerate blended rotation")
    pos=(multiply(multiply(real,pq),conjugate(real))+2*multiply(imag,conjugate(real)))[...,1:]/rr[...,None]
    r4=real[:,:,None,:];d4=imag[:,:,None,:];p4=pq[:,:,None,:];rr4=rr[:,:,None,None]
    jac=(multiply(multiply(q,p4),conjugate(r4))+multiply(multiply(r4,p4),conjugate(q))+
         2*multiply(dual,conjugate(r4))+2*multiply(d4,conjugate(q)))[...,1:]/rr4
    jac-=pos[:,:,None,:]*(2*np.sum(r4*q,axis=-1,keepdims=True)/rr4)
    return pos,jac


def _simplex(w,support):
    z=np.where(support,w,-1e9)
    v=np.sort(z,axis=1)[:,::-1];c=np.cumsum(v,axis=1)-1
    k=np.sum(v-c/np.arange(1,w.shape[1]+1)>0,axis=1)-1
    theta=c[np.arange(len(w)),k]/(k+1)
    return np.where(support,np.maximum(z-theta[:,None],0.),0.)


def fit(points,edges,ids,weights,rotations,translations,normals,signed,fixed,
        *,steps=32,learning_rate=.012,max_pose_delta_m=.008):
    """Fit against edge lengths with projected, local body-contact constraints.

    Normals/signed distances come from the *original*, unmasked body at each
    training pose. Halfspaces are local approximations. No collision guarantee
    follows from this solver; independently audit candidate triangle pairs.
    """
    p=np.asarray(points,float);e=np.asarray(edges,int);ids=np.asarray(ids,int)
    w0=np.asarray(weights,float);n=np.asarray(normals,float);d0=np.asarray(signed,float)
    fixed=np.asarray(fixed,bool);rot=np.asarray(rotations,float);tr=np.asarray(translations,float)
    frames=len(rot);count=len(p)
    if (not 2<=frames<=16 or e.ndim!=2 or e.shape[1]!=2 or np.any(e<0) or np.any(e>=count) or
        n.shape!=(frames,count,3) or d0.shape!=(frames,count) or fixed.shape!=(count,) or
        not np.isfinite(n).all() or np.isnan(d0).any() or np.isneginf(d0).any() or
        np.any(np.isfinite(d0) & (np.abs(np.linalg.norm(n,axis=-1)-1.)>1e-4)) or
        type(steps) is not int or not 1<=steps<=64 or not 0<learning_rate<=.05 or
        not 0<max_pose_delta_m<=.05):
        raise ValueError("invalid fit constraints")
    base,_=dual_quaternion_skin(p,ids,w0,rot,tr)
    a,b=e.T;rest=np.linalg.norm(p[a]-p[b],axis=1);valid=rest>.0003
    a,b,rest=a[valid],b[valid],rest[valid]
    if not len(rest):raise ValueError("no measurable edges")
    degree=np.maximum(1,np.bincount(np.r_[a,b],minlength=count))
    support=w0>1e-6
    if not support.any(axis=1).all():raise ValueError("empty influence support")
    near=np.isfinite(d0);d=np.where(near,d0,0.)
    slack=np.where(near,np.minimum(0.,.002-d),0.)
    w=w0.copy();moment=np.zeros_like(w);variance=np.zeros_like(w)
    for it in range(1,steps+1):
        pos,jac=dual_quaternion_skin(p,ids,w,rot,tr)
        dx=pos[:,a]-pos[:,b];length=np.linalg.norm(dx,axis=-1)
        ratio=length/rest[None,:]
        unit=np.divide(dx,length[...,None],out=np.zeros_like(dx),where=length[...,None]>1e-10)
        edge_grad=(2*(ratio-1)/rest[None,:])[...,None]*unit
        gx=np.zeros_like(pos)
        for f in range(frames):
            for axis in range(3):
                gx[f,:,axis]=(np.bincount(a,weights=edge_grad[f,:,axis],minlength=count)-
                              np.bincount(b,weights=edge_grad[f,:,axis],minlength=count))
        gx/=degree[None,:,None]
        gx+=.15*(pos-base)/(.02**2)
        change=np.sum((pos-base)*n,axis=-1)
        violation=np.where(near,np.maximum(0.,np.minimum(.002,d+.0005)-d-change),0.)
        gx-=.6*np.minimum(violation,.003)[...,None]*n/(.002**2)
        grad=np.einsum("fnc,fnkc->nk",gx,jac)/frames+.1*(w-w0)
        grad[fixed]=0
        moment=.9*moment+.1*grad;variance=.999*variance+.001*grad*grad
        update=(moment/(1-.9**it))/(np.sqrt(variance/(1-.999**it))+1e-8)
        candidate=_simplex(w-learning_rate*update,support)
        # Sequential halfspace projection in the supported simplex tangent.
        axes=np.einsum("fnc,fnkc->fnk",n,jac)
        axes=np.where(support[None,:,:],axes,0.)
        axes-=support[None,:,:]*np.sum(axes,axis=-1,keepdims=True)/support.sum(axis=1)[None,:,None]
        norm2=np.sum(axes*axes,axis=-1)
        for _ in range(4):
            for f in range(frames):
                delta=np.sum(axes[f]*(candidate-w),axis=1)
                violation=np.where(near[f],np.maximum(0.,slack[f]-delta),0.)
                step=np.divide(violation,norm2[f],out=np.zeros_like(violation),where=norm2[f]>1e-12)
                candidate=_simplex(candidate+step[:,None]*axes[f],support)
        candidate[fixed]=w0[fixed];w=candidate
    # Bound actual nonlinear pose displacement, not just the linearised
    # contact prediction. Scaling toward the original weights preserves the
    # simplex, support and seam pins. Revert any residual violation.
    final,_=dual_quaternion_skin(p,ids,w,rot,tr)
    unconstrained=np.linalg.norm(final-base,axis=-1).max(axis=0)
    clipped=unconstrained>max_pose_delta_m
    for _ in range(3):
        delta=np.linalg.norm(final-base,axis=-1).max(axis=0)
        factor=np.minimum(1.,max_pose_delta_m/np.maximum(delta,1e-12))*.999999
        active=delta>max_pose_delta_m
        if not np.any(active):break
        w[active]=w0[active]+factor[active,None]*(w[active]-w0[active])
        final,_=dual_quaternion_skin(p,ids,w,rot,tr)
    residual=np.linalg.norm(final-base,axis=-1).max(axis=0)>max_pose_delta_m+1e-9
    if np.any(residual):
        w[residual]=w0[residual]
        final,_=dual_quaternion_skin(p,ids,w,rot,tr)
    def strain(x):
        return np.linalg.norm(x[:,a]-x[:,b],axis=-1)/rest[None,:]
    before,after=strain(base),strain(final)
    return w,{"training_frames":frames,"steps":steps,
        "p99_before_by_frame":np.quantile(before,.99,axis=1).tolist(),
        "p99_after_by_frame":np.quantile(after,.99,axis=1).tolist(),
        "max_pose_delta_budget_m":max_pose_delta_m,
        "clipped_vertices":int(clipped.sum()),"reverted_vertices":int(residual.sum()),
        "unconstrained_max_position_delta_m":float(unconstrained.max()),
        "max_position_delta_m":float(np.linalg.norm(final-base,axis=-1).max()),
        "max_weight_l1_change":float(np.abs(w-w0).sum(axis=1).max()),
        "status":"CANDIDATE_REQUIRES_INDEPENDENT_AUDIT"}
