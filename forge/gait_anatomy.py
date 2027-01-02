"""Conservative skeletal gait diagnostics, not anatomical ground truth."""
import math
import numpy as np

def segment_distance(p1,q1,p2,q2):
    """Closest distance between two finite segments, including degenerate ones."""
    p1,q1,p2,q2=(np.asarray(v,dtype=float) for v in (p1,q1,p2,q2))
    if any(v.shape!=(3,) or not np.isfinite(v).all() for v in (p1,q1,p2,q2)):
        raise ValueError("finite 3D endpoints required")
    d1=q1-p1;d2=q2-p2;r=p1-p2
    a=float(d1@d1);e=float(d2@d2);f=float(d2@r);eps=1e-12
    clip=lambda x:max(0.,min(1.,x))
    if a<=eps and e<=eps:return float(np.linalg.norm(r))
    if a<=eps:s=0.;t=clip(f/e)
    else:
        c=float(d1@r)
        if e<=eps:t=0.;s=clip(-c/a)
        else:
            b=float(d1@d2);den=a*e-b*b
            s=clip((b*f-c*e)/den) if den>eps else 0.
            t=(b*s+f)/e
            if t<0:t=0.;s=clip(-c/a)
            elif t>1:t=1.;s=clip((b-c)/a)
    return float(np.linalg.norm(r+s*d1-t*d2))

def trimmed(a,b,fraction=.12):
    if not 0<=fraction<.5:raise ValueError("invalid trim")
    a=np.asarray(a,float);b=np.asarray(b,float)
    return a+(b-a)*fraction,b+(a-b)*fraction

def angle_deg(a,b):
    a=np.asarray(a,float);b=np.asarray(b,float);den=np.linalg.norm(a)*np.linalg.norm(b)
    if not math.isfinite(float(den)) or den<1e-12:raise ValueError("degenerate axis")
    return math.degrees(math.acos(float(np.clip((a@b)/den,-1,1))))

def sample(legs):
    """legs maps L/R to hip,knee,ankle,toe in metres."""
    if set(legs)!={"L","R"}:raise ValueError("two legs required")
    l=np.asarray(legs["L"],float);r=np.asarray(legs["R"],float)
    if l.shape!=(4,3) or r.shape!=(4,3) or not np.isfinite([l,r]).all():
        raise ValueError("finite hip/knee/ankle/toe required")
    axis=r[0]-l[0];length=np.linalg.norm(axis)
    if length<1e-8:raise ValueError("coincident hips")
    axis/=length
    radii=(.065,.045,.035)
    capsules={side:[(*trimmed(p[i],p[i+1]),radii[i]) for i in range(3)]
              for side,p in (("L",l),("R",r))}
    pairs=[]
    for i,(a,b,ra) in enumerate(capsules["L"]):
        for j,(c,d,rb) in enumerate(capsules["R"]):
            distance=segment_distance(a,b,c,d)
            pairs.append({"left":i,"right":j,"clearance_m":distance-ra-rb})
    return {"knee_lateral_m":float((r[1]-l[1])@axis),
            "ankle_lateral_m":float((r[2]-l[2])@axis),
            "knee_flexion_deg":{side:angle_deg(p[1]-p[0],p[2]-p[1])
                                for side,p in (("L",l),("R",r))},
            "minimum_capsule_clearance_m":min(x["clearance_m"] for x in pairs),
            "pairs":pairs}
