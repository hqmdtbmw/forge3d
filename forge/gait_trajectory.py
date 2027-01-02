"""Joint trajectory diagnostics for comparing retarget candidates."""
import numpy as np


def angular_speed(quaternions,hz):
    q=np.asarray(quaternions,float)
    if (q.ndim!=2 or q.shape[1]!=4 or len(q)<2 or not np.isfinite(q).all() or
        not np.isfinite(hz) or hz<=0):raise ValueError("invalid quaternion trajectory")
    length=np.linalg.norm(q,axis=1)
    if np.any(length<1e-10):raise ValueError("zero quaternion")
    q=q/length[:,None]
    return np.rad2deg(2*np.arccos(np.clip(np.abs(np.sum(q[1:]*q[:-1],axis=1)),-1.,1.)))*hz


def knee_flex(hip,knee,ankle):
    h,k,a=(np.asarray(x,float) for x in (hip,knee,ankle))
    if h.shape!=k.shape or h.shape!=a.shape or h.ndim!=2 or h.shape[1]!=3 or not np.isfinite([h,k,a]).all():
        raise ValueError("invalid joint trajectory")
    u=k-h;v=a-k;den=np.linalg.norm(u,axis=1)*np.linalg.norm(v,axis=1)
    if np.any(den<1e-10):raise ValueError("degenerate limb")
    return np.rad2deg(np.arccos(np.clip(np.sum(u*v,axis=1)/den,-1.,1.)))


def summary(values):
    v=np.asarray(values,float)
    if v.ndim!=1 or not len(v) or not np.isfinite(v).all():raise ValueError("invalid samples")
    return dict(zip(("min","median","p95","p99","max"),
                    map(float,(v.min(),np.median(v),np.quantile(v,.95),np.quantile(v,.99),v.max()))))
