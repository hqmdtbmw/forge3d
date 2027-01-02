"""Two-leg pole selection with a temporal clearance objective.

This operates on the existing editable rig, not on a replacement skeleton.
Hip, ankle and toe positions are fixed. Rotating a knee around the hip/ankle
axis preserves both limb lengths and planted foot targets. Capsule clearance
is a *proxy*, not a skin, cloth, or physical-contact certificate.
"""
from __future__ import annotations
import numpy as np

RADII = (.065, .045, .035)


def _point_segment2(p, a, b):
    d = b - a
    den = np.sum(d*d, axis=-1)
    t = np.divide(np.sum((p-a)*d, axis=-1), den,
                  out=np.zeros_like(den), where=den > 1e-18)
    v = p - (a + np.clip(t, 0., 1.)[..., None]*d)
    return np.sum(v*v, axis=-1)


def segment_distance_array(a, b, c, d):
    """Broadcastable closest distance between closed 3D segments."""
    a,b,c,d = np.broadcast_arrays(*(np.asarray(x, float) for x in (a,b,c,d)))
    u,v,w = b-a,d-c,a-c
    aa=np.sum(u*u,axis=-1); bb=np.sum(u*v,axis=-1)
    cc=np.sum(v*v,axis=-1); dd=np.sum(u*w,axis=-1); ee=np.sum(v*w,axis=-1)
    den=aa*cc-bb*bb
    good=den > 1e-14*np.maximum(aa*cc,1e-18)
    s=np.divide(bb*ee-cc*dd,den,out=np.zeros_like(den),where=good)
    t=np.divide(aa*ee-bb*dd,den,out=np.zeros_like(den),where=good)
    inner=np.sum((w+s[...,None]*u-t[...,None]*v)**2,axis=-1)
    inner=np.where(good & (s>=0) & (s<=1) & (t>=0) & (t<=1),inner,np.inf)
    ends=np.minimum.reduce([_point_segment2(a,c,d),_point_segment2(b,c,d),
                            _point_segment2(c,a,b),_point_segment2(d,a,b)])
    return np.sqrt(np.maximum(0.,np.minimum(inner,ends)))


def knee_candidates(leg, angles):
    """Rotate the current knee around the hip-ankle axis without moving endpoints."""
    p=np.asarray(leg,float); ang=np.asarray(angles,float)
    if p.shape!=(4,3) or ang.ndim!=1 or not np.isfinite(p).all() or not np.isfinite(ang).all():
        raise ValueError("finite hip/knee/ankle/toe and angles required")
    axis=p[2]-p[0]; size=np.linalg.norm(axis)
    if size < 1e-8: raise ValueError("degenerate hip-ankle axis")
    axis/=size
    along=float((p[1]-p[0])@axis)
    bend=p[1]-p[0]-along*axis
    if np.linalg.norm(bend)<1e-8: raise ValueError("straight leg has no stable pole")
    rotated=(np.cos(ang)[:,None]*bend+
             np.sin(ang)[:,None]*np.cross(axis,bend))
    out=np.broadcast_to(p,(len(ang),4,3)).copy()
    out[:,1]=p[0]+along*axis+rotated
    return out


def clearance_table(left, right, trim=.12):
    """All left/right candidate combinations; preserve all nine capsule pairs."""
    l=np.asarray(left,float);r=np.asarray(right,float)
    if l.ndim!=3 or r.ndim!=3 or l.shape[1:]!=(4,3) or r.shape[1:]!=(4,3) or not 0<=trim<.5:
        raise ValueError("candidate legs and valid trim required")
    result=np.full((len(l),len(r)),np.inf)
    for i,ra in enumerate(RADII):
        la,lb=l[:,i],l[:,i+1]
        a=la+(lb-la)*trim;b=lb+(la-lb)*trim
        for j,rb in enumerate(RADII):
            rc,rd=r[:,j],r[:,j+1]
            c=rc+(rd-rc)*trim;d=rd+(rc-rd)*trim
            dist=segment_distance_array(a[:,None],b[:,None],c[None,:],d[None,:])
            result=np.minimum(result,dist-ra-rb)
    return result


def solve(poses, *, max_degrees=60., step_degrees=10., margin_m=.002,
          smooth_weight=.20):
    """Globally select a temporally coherent pair of poles for sampled poses.

    Dynamic programming minimises clearance violations, deviation from the
    source pole and consecutive angle changes. It does not guarantee feasibility;
    the returned clearance is measured and must be independently audited.
    """
    p=np.asarray(poses,float)
    if p.ndim!=4 or p.shape[1:]!=(2,4,3) or len(p)==0 or not np.isfinite(p).all():
        raise ValueError("finite (frames,2,4,3) poses required")
    if not 0<step_degrees<=max_degrees<=85 or not 0<=margin_m<=.02 or smooth_weight<0:
        raise ValueError("invalid solver parameters")
    count=round(max_degrees/step_degrees)
    angles=np.deg2rad(np.linspace(-max_degrees,max_degrees,2*count+1))
    k=len(angles)
    aa,bb=np.meshgrid(angles,angles,indexing="ij")
    states=np.stack((aa.ravel(),bb.ravel()),axis=-1)
    # A single transition matrix enforces temporal coherence for both legs.
    transition=smooth_weight*np.sum(((states[:,None,:]-states[None,:,:])/
                                      np.deg2rad(step_degrees))**2,axis=-1)
    prior=.05*np.sum((states/np.deg2rad(30))**2,axis=-1)
    previous=None;back=[];measure=[]
    for frame in p:
        l=knee_candidates(frame[0],angles);r=knee_candidates(frame[1],angles)
        clear=clearance_table(l,r).ravel()
        violation=np.maximum(0.,margin_m-clear)
        cost=1000.*(violation/.01)**2+prior
        if previous is None:
            accumulated=cost
        else:
            options=previous[:,None]+transition
            ix=np.argmin(options,axis=0)
            accumulated=cost+options[ix,np.arange(k*k)]
            back.append(ix)
        previous=accumulated
        measure.append(clear)
    idx=int(np.argmin(previous));chosen=[idx]
    for ix in reversed(back):
        idx=int(ix[idx]);chosen.append(idx)
    chosen=np.asarray(chosen[::-1])
    selected=states[chosen]
    baseline=np.asarray([clearance_table(f[0:1],f[1:2])[0,0] for f in p])
    raw_clear=np.asarray([m[c] for m,c in zip(measure,chosen)])
    # The angle grid can introduce 10-degree single-frame steps. Smooth the
    # trajectory symmetrically, but accept it only after rechecking every
    # capsule pair on every frame. Never erase an infeasible residual.
    smoothing_width=1
    if np.all(raw_clear >= margin_m):
        for width in (9,5,3):
            x=np.arange(width)-(width-1)/2
            kernel=np.exp(-.5*(x/(width/4))**2);kernel/=kernel.sum()
            candidate=np.column_stack([
                np.convolve(np.pad(selected[:,side],(width//2,width//2),mode="edge"),
                            kernel,"valid") for side in range(2)])
            candidate_poses=np.asarray([
                [knee_candidates(frame[side],[candidate[i,side]])[0]
                 for side in range(2)] for i,frame in enumerate(p)])
            candidate_clear=np.asarray([
                clearance_table(frame[0:1],frame[1:2])[0,0] for frame in candidate_poses])
            if np.all(candidate_clear >= margin_m):
                selected=candidate;smoothing_width=width;break
    corrected=np.empty_like(p)
    for i,frame in enumerate(p):
        for side in range(2):
            corrected[i,side]=knee_candidates(frame[side],[selected[i,side]])[0]
    after=np.asarray([clearance_table(f[0:1],f[1:2])[0,0] for f in corrected])
    return {"poses":corrected,"angles_rad":selected,"clearance_before_m":baseline,
            "clearance_after_m":after,"states_per_frame":k*k,
            "smoothing_width":smoothing_width}
