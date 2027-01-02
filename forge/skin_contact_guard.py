"""Conservative rollback for newly intersecting sampled garment triangles.

The caller supplies a real geometry collision oracle. Reverting only affected
vertices can introduce new neighbouring intersections, so the oracle is rerun.
If the bounded repair does not converge, the original part is returned. This
is not a proof of continuous collision freedom.
"""
import numpy as np


def guard(weights,original,faces,new_faces,*,rounds=8):
    w=np.asarray(weights,float).copy();base=np.asarray(original,float)
    f=[np.asarray(face,int) for face in faces]
    if (w.shape!=base.shape or w.ndim!=2 or not np.isfinite(w).all() or
        not np.isfinite(base).all() or type(rounds) is not int or not 1<=rounds<=32 or
        any(x.ndim!=1 or len(x)<3 or np.any(x<0) or np.any(x>=len(w)) for x in f)):
        raise ValueError("invalid contact guard inputs")
    changed=np.zeros(len(w),bool);history=[]
    for _ in range(rounds):
        bad=set(map(int,new_faces(w)))
        if any(i<0 or i>=len(f) for i in bad):raise ValueError("invalid collision face")
        history.append(len(bad))
        if not bad:break
        vertices=np.unique(np.concatenate([f[i] for i in sorted(bad)]))
        changed[vertices]=True;w[vertices]=base[vertices]
    remaining=set(map(int,new_faces(w)))
    reverted_all=bool(remaining)
    if remaining:
        w=base.copy();changed[:]=True
        remaining=set(map(int,new_faces(w)))
        if remaining:raise ValueError("collision oracle rejects original weights")
    return w,{"round_face_counts":history,"reverted_vertices":int(changed.sum()),
              "reverted_entire_part":reverted_all,"remaining_new_faces":len(remaining)}


def positions(points,ids,weights,rotations,translations):
    """Fast DQ position-only evaluation after validated skin inputs."""
    from .pose_skin_fit import multiply,conjugate
    p=np.asarray(points,float);ids=np.asarray(ids,int);w=np.asarray(weights,float)
    q=np.asarray(rotations,float)[:,ids,:]
    q=q*np.where(q[...,0:1]<0,-1.,1.)
    t=np.asarray(translations,float)[:,ids,:]
    tq=np.concatenate((np.zeros(t.shape[:-1]+(1,)),t),axis=-1)
    dual=.5*multiply(tq,q)
    real=np.sum(w[None,...,None]*q,axis=2)
    imag=np.sum(w[None,...,None]*dual,axis=2)
    pq=np.concatenate((np.zeros((len(p),1)),p),axis=-1)[None,...]
    rr=np.sum(real*real,axis=-1)
    if np.any(rr<1e-12):raise ValueError("degenerate blended rotation")
    return (multiply(multiply(real,pq),conjugate(real))+2*multiply(imag,conjugate(real)))[...,1:]/rr[...,None]
