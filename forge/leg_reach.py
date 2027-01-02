"""Two-bone reach bounds that avoid the straight-knee IK singularity."""
import math


def maximum_reach(thigh_m,shin_m,minimum_flex_deg=0.):
    vals=(thigh_m,shin_m,minimum_flex_deg)
    if not all(math.isfinite(v) for v in vals) or min(thigh_m,shin_m)<=0 or not 0<=minimum_flex_deg<=45:
        raise ValueError("positive limb lengths and 0–45 degree minimum flex required")
    a,b=thigh_m,shin_m
    return math.sqrt(max(0.,a*a+b*b+2*a*b*math.cos(math.radians(minimum_flex_deg))))


def ramp_swing_lifts(lifts,support,frames):
    """Ease swing height from/to support on the sampled source grid."""
    z=list(lifts);stance=list(support)
    if (len(z)!=len(stance) or not z or any(not math.isfinite(v) or v<0 for v in z) or
        type(frames) is not int or not 0<=frames<=32 or any(type(v) is not bool for v in stance)):
        raise ValueError("invalid swing trajectory")
    if not frames or not any(stance):return z
    out=[]
    for i,h in enumerate(z):
        if stance[i]:out.append(0.);continue
        distance=min(abs(i-j) for j,yes in enumerate(stance) if yes)
        t=min(1.,distance/frames);out.append(h*t*t*(3.-2.*t))
    return out


def support_weight(distance,ramp_frames):
    """Hold the foot anchor while eased swing is still in the contact band."""
    if not math.isfinite(distance) or distance<0 or type(ramp_frames) is not int or not 0<=ramp_frames<=32:
        raise ValueError("invalid support transition")
    hold=min(10,math.ceil(.75*ramp_frames))
    release=32 if ramp_frames else 20
    t=min(1.,max(0.,(distance-hold)/(release-hold)))
    return 1.-t*t*(3.-2.*t)
