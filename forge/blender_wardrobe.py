"""Blender adapter for a reversible dressed-body visibility policy.

This is not a cloth collision solve. It only hides confidently covered
underbody vertices away from open garment boundaries. The separate physical
audit must disable these visibility masks before checking collisions.
"""
from collections import Counter
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree
from .wardrobe_coverage import PARTS,allowed,choose,erode_labels

def follow_visibility(mod,garment):
    """Mirror explicit garment visibility without changing the body source."""
    for prop,source in (("show_render","hide_render"),("show_viewport","hide_viewport")):
        f=mod.driver_add(prop);d=f.driver;d.type="SCRIPTED";d.expression="1-hidden"
        var=d.variables.new();var.name="hidden";var.type="SINGLE_PROP"
        var.targets[0].id=garment;var.targets[0].data_path=source

def bind_shod_feet(body,shoe):
    mod=body.modifiers.get("Occluded feet while shoes are present")
    if mod is None or mod.type!="MASK":raise ValueError("missing shod-feet mask")
    mod.name="Wardrobe occlusion shod feet"
    follow_visibility(mod,shoe)

def bind(body,objects):
    if body.type!="MESH" or set(objects)!=set(PARTS):raise ValueError("body and all garments required")
    if any(m.name.startswith("Wardrobe occlusion ") for m in body.modifiers):
        raise ValueError("wardrobe already bound")
    accel={}
    for part,ob in objects.items():
        verts=[ob.matrix_world@v.co for v in ob.data.vertices]
        faces=[tuple(p.vertices) for p in ob.data.polygons]
        edges=Counter(tuple(sorted((a,b))) for f in faces for a,b in zip(f,f[1:]+f[:1]))
        boundary=sorted({v for e,n in edges.items() if n!=2 for v in e})
        if not boundary:raise ValueError("open boundary required for "+part)
        kd=KDTree(len(boundary))
        for i,v in enumerate(boundary):kd.insert(verts[v],i)
        kd.balance()
        accel[part]=(BVHTree.FromPolygons(verts,faces),kd)
    verts=body.data.vertices;groups={g.index:g.name for g in body.vertex_groups}
    visible=body.vertex_groups.get("Under-clothing visibility")
    if visible is None:raise ValueError("missing body visibility group")
    labels=[]
    for v in verts:
        weights=[(g.weight,groups[g.group]) for g in v.groups
                 if g.group in groups and groups[g.group] not in ("Under-clothing visibility","Visible without shod feet")]
        vis=any(g.group==visible.index and g.weight>.5 for g in v.groups)
        p=body.matrix_world@v.co
        permitted=allowed(max(weights)[1],p.z) if vis and weights else ()
        hits=[]
        for part in permitted:
            tree,kd=accel[part];q,n,_,d=tree.find_nearest(p,.12)
            if q is None or n.length<1e-8:continue
            _,_,edge=kd.find(q)
            hits.append((part,float(d),float(edge),float((p-q).dot(n.normalized()))))
        labels.append(choose(hits,permitted))
    faces=[tuple(p.vertices) for p in body.data.polygons]
    labels=erode_labels(faces,labels,1)
    counts=Counter(x for x in labels if x)
    for part,ob in objects.items():
        group=body.vertex_groups.new(name="Covered by "+part)
        ids=[i for i,x in enumerate(labels) if x==part]
        if ids:group.add(ids,1.,"REPLACE")
        m=body.modifiers.new("Wardrobe occlusion "+part,"MASK")
        m.vertex_group=group.name;m.invert_vertex_group=True
        # The visibility mask follows the garment's explicit render/viewport
        # visibility. Removing or replacing the garment must disable its mask.
        follow_visibility(m,ob)
    bind_shod_feet(body,objects["shoes"])
    body["wardrobe_policy"]="forge.wardrobe-visibility/1"
    return {"protocol":"forge.wardrobe-visibility/1","masked_vertices":dict(counts),
      "unclassified_vertices":len(labels)-sum(counts.values()),"boundary_margin_m":.025,
      "maximum_distance_m":.12,"erosion_rings":1,
      "collision_certified":False,"note":"Visibility only; audit the unmasked body independently."}
