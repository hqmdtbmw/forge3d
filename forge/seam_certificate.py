"""Conservative shared-edge proximity certificate for linear triangle motion.

This does not suppress contacts. It only bounds the distance of any proximity
to a verified common edge when the two moving planes cannot become coplanar.
"""
import math
import numpy as np


def certify(a_ids,b_ids,a0,a1,b0,b1,*,epsilon_m=1e-5,max_width_m=.002,join_tolerance_m=1e-6):
    def no(reason):return {"eligible":False,"reason":reason}
    ai=list(a_ids);bi=list(b_ids)
    if len(ai)!=3 or len(bi)!=3 or len(set(ai))!=3 or len(set(bi))!=3:
        return no("invalid_source_ids")
    common=sorted(set(ai)&set(bi))
    if len(common)!=2:return no("not_shared_edge")
    arrays=[np.asarray(x,float) for x in (a0,a1,b0,b1)]
    if (any(x.shape!=(3,3) or not np.isfinite(x).all() for x in arrays) or
        not all(math.isfinite(x) and x>0 for x in (epsilon_m,max_width_m,join_tolerance_m))):
        return no("invalid_geometry")
    a0,a1,b0,b1=arrays
    join=max(np.linalg.norm(a[ai.index(i)]-b[bi.index(i)])
             for a,b in ((a0,b0),(a1,b1)) for i in common)
    if join>join_tolerance_m:return no("shared_id_not_coincident")
    ia,ib=(ai.index(i) for i in common)
    ja,jb=(bi.index(i) for i in common)
    ca=next(i for i in range(3) if i not in (ia,ib))
    cb=next(i for i in range(3) if i not in (ja,jb))
    # Snap only for the mathematical bound; add the maximum mismatch to epsilon.
    e=[a0[ib]-a0[ia],a1[ib]-a1[ia]]
    u=[a0[ca]-a0[ia],a1[ca]-a1[ia]]
    v=[b0[cb]-a0[ia],b1[cb]-a1[ia]]
    de=e[1]-e[0];du=u[1]-u[0];dv=v[1]-v[0]
    c=np.zeros(4)
    for i,x in enumerate((e[0],de)):
        for j,y in enumerate((u[0],du)):
            for k,z in enumerate((v[0],dv)):
                c[i+j+k]+=float(x@np.cross(y,z))
    bern=np.array([c[0],c[0]+c[1]/3,c[0]+2*c[1]/3+c[2]/3,c.sum()])
    emax=max(map(np.linalg.norm,e));umax=max(map(np.linalg.norm,u));vmax=max(map(np.linalg.norm,v))
    scale=emax*umax*vmax
    if scale<1e-24:return no("degenerate")
    if np.all(bern>scale*1e-12):vol=float(bern.min())
    elif np.all(bern< -scale*1e-12):vol=float(-bern.max())
    else:return no("coplanarity_not_excluded")
    t=float(np.clip(-(e[0]@de)/max(float(de@de),1e-30),0,1))
    emin=float(np.linalg.norm(e[0]+t*de))
    sin_lower=emin*vol/(emax**2*umax*vmax)
    if sin_lower<=1e-12:return no("degenerate")
    sin_lower=min(1.,sin_lower)
    # Point-to-line bound plus a conservative overhang bound for the segment.
    hmin=min(vol/(vmax*emax),vol/(umax*emax))
    if hmin<=1e-15:return no("degenerate")
    overhang=max(umax,vmax)+emax
    width=(epsilon_m+join)*math.sqrt(1+(overhang/hmin)**2)/sin_lower+join
    if not math.isfinite(width) or width>max_width_m:return no("proximity_not_localised")
    return {"eligible":True,"reason":"shared_edge_non_coplanar_interval",
            "max_distance_to_shared_edge_m":float(width),"sin_dihedral_lower_bound":float(sin_lower),
            "max_join_error_m":float(join)}
