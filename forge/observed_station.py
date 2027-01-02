"""Source-specific, reversible surface labels for the HSR0015 station study.

These are heuristic labels, not anatomical or garment ground truth. No face is
deleted. Keep source IDs and UV corners when creating independently editable
objects; a label is never evidence of hidden anatomy.
"""
from .human_scan import split_part

PARTS = ("boots", "denim", "outerwear", "head_hair", "knit_hat", "exposed_skin", "handheld", "uncertain")


def label_face(mesh, face):
    ids = [i for i, _ in face]
    x, y, z = (sum(mesh.vertices[i][k] for i in ids)/len(ids) for k in range(3))
    r, g, b = (sum(mesh.colours[i][k] for i in ids)/len(ids) for k in range(3))
    skin = r > .20 and r > 1.13*g and r > 1.17*b
    if z < .18:
        return "boots", .80
    if z < .86:
        return "denim", .83
    if z > 1.575:
        return "knit_hat", .85
    # This subject's phone sits in front of the torso. The gold case and
    # exposed fingers are adjacent; ambiguous faces stay explicitly uncertain.
    if 1.10 < z < 1.34 and y > .115 and -.19 < x < .055:
        if r > .18 and r > g*1.04 and not skin:
            return "handheld", .60
        if skin:
            return "exposed_skin", .72
    if skin and (z > 1.36 or y > .05):
        return "exposed_skin", .78
    if z > 1.42:
        return "head_hair", .73
    if .89 <= z <= 1.42:
        return "outerwear", .73
    return "uncertain", .35


def partition(mesh):
    groups = {part: [] for part in PARTS}
    confidence = []
    for i, face in enumerate(mesh.faces):
        part, conf = label_face(mesh, face)
        groups[part].append(i)
        confidence.append(conf)
    return groups, confidence


def split_all(mesh):
    groups, confidence = partition(mesh)
    return {name: split_part(mesh, faces) for name, faces in groups.items() if faces}, groups, confidence


def breath_delta(co):
    """Small continuous source-space field; identical at duplicated seams."""
    x, y, z = co
    def smooth(t):
        t = max(0., min(1., t))
        return t*t*(3.-2.*t)
    chest = smooth((z-.82)/.28) * (1.-smooth((z-1.39)/.22))
    sway = smooth((z-.60)/.90)
    return (0.0015*sway + 0.006*x*chest,
            0.0012*sway + 0.018*y*chest, 0.0004*chest)


def nod_delta(co, angle=-.045):
    """A smooth neck-weighted source-space nod; no motion capture claim."""
    import math
    x,y,z=co
    t=max(0.,min(1.,(z-1.34)/.19))
    w=t*t*(3.-2.*t)
    # Rotate about a common neck pivot, preserving coincident boundaries.
    dy=y-.01;dz=z-1.40
    c,s=math.cos(angle*w),math.sin(angle*w)
    return (0.,c*dy-s*dz-dy,s*dy+c*dz-dz)
