"""Conservative, reversible garment occlusion policy for an inferred underbody.

This controls *visibility*, not collision. A hidden surface is still part of
the body, rig and physics audit. Unknown boundaries are never masked.
"""
import math

PARTS=("jacket","trousers","shoes")

def allowed(bone,z):
    if not math.isfinite(z):return ()
    if bone.startswith(("hand","head","neck")):return ()
    if bone.startswith(("clavicle","upper_arm","forearm")):
        return ("jacket",) if .86<z<1.66 else ()
    if bone.startswith(("thigh","shin")):
        return ("trousers",) if .10<z<1.07 else ()
    if bone.startswith("foot"):
        return ("shoes","trousers") if z<.28 else ("trousers",)
    if bone in ("pelvis","spine","chest"):
        return tuple(x for x,ok in (("jacket",.91<z<1.65),("trousers",.75<z<1.08)) if ok)
    return ()

def choose(hits,permitted,max_distance=.12,boundary_margin=.025,max_outside=.08):
    """A hit is (part, distance, distance_to_open_boundary, signed_offset).

    Positive signed offset denotes protrusion past the cloth. A generous but
    bounded offset handles fitted-body errors; it never certifies a collision.
    """
    if not 0<boundary_margin<max_distance or not 0<max_outside<=max_distance:
        raise ValueError("invalid coverage policy")
    valid=[]
    for part,d,edge,side in hits:
        if part not in permitted or not all(math.isfinite(x) for x in (d,edge,side)):continue
        if 0<=d<=max_distance and edge>=boundary_margin and -max_distance<=side<=max_outside:
            valid.append((d,part))
    return min(valid)[1] if valid else None

def erode_labels(faces,labels,rings=1):
    """Only mask vertices whose neighbours have the same confident label."""
    if type(rings) is not int or not 0<=rings<=4:raise ValueError("invalid erosion")
    adj=[set() for _ in labels]
    for face in faces:
        if len(face)<3:raise ValueError("invalid face")
        for a,b in zip(face,face[1:]+face[:1]):
            if not 0<=a<len(labels) or not 0<=b<len(labels):raise ValueError("invalid vertex")
            adj[a].add(b);adj[b].add(a)
    out=list(labels)
    for _ in range(rings):
        out=[v if v in PARTS and adj[i] and all(out[j]==v for j in adj[i]) else None
             for i,v in enumerate(out)]
    return out
