"""Non-destructive semantic partitioning of a pinned, coloured OBJ scan.

This classifies the *observed surface*, not the hidden body beneath clothes.
Every source face belongs to exactly one part. Source indices and UV corners
are preserved for reversible edits. This is not a claim of perfect anatomy.
"""
from collections import Counter, defaultdict
from dataclasses import dataclass
import math

PARTS = ("body", "jacket", "trousers", "shoes", "headwear", "scan_artifact")


@dataclass(frozen=True)
class ScanMesh:
    vertices: tuple
    colours: tuple
    uvs: tuple
    faces: tuple  # each corner is (source_vertex_index, source_uv_index)


def read_obj(lines):
    """Read geometry only. Ignore material-library references, never load them."""
    vertices, colours, uvs, faces = [], [], [], []
    for line in lines:
        fields = line.split()
        if not fields or fields[0].startswith("#"):
            continue
        kind = fields[0]
        if kind == "v":
            if len(fields) < 7:
                raise ValueError("coloured OBJ vertices required")
            values = tuple(map(float, fields[1:7]))
            if not all(math.isfinite(x) for x in values) or not all(0 <= x <= 1 for x in values[3:]):
                raise ValueError("invalid vertex")
            vertices.append(values[:3]); colours.append(values[3:])
        elif kind == "vt":
            values = tuple(map(float, fields[1:3]))
            if len(values) != 2 or not all(math.isfinite(x) for x in values):
                raise ValueError("invalid UV")
            uvs.append(values)
        elif kind == "f":
            corners = []
            for token in fields[1:]:
                ix = token.split("/")
                if len(ix) < 2 or not ix[0] or not ix[1]:
                    raise ValueError("face needs vertex and UV indices")
                v, t = int(ix[0]), int(ix[1])
                # Relative OBJ indices are relative to the arrays at this line.
                v = v-1 if v > 0 else len(vertices)+v if v < 0 else -1
                t = t-1 if t > 0 else len(uvs)+t if t < 0 else -1
                if not 0 <= v < len(vertices) or not 0 <= t < len(uvs):
                    raise ValueError("face index out of range")
                corners.append((v, t))
            if len(corners) < 3 or len({v for v, _ in corners}) != len(corners):
                raise ValueError("degenerate face")
            faces.append(tuple(corners))
    if not vertices or not faces:
        raise ValueError("empty scan")
    return ScanMesh(tuple(vertices), tuple(colours), tuple(uvs), tuple(faces))


def hand_region(x, y, z):
    """Source-specific spatial envelope for the exposed hands in pose 011."""
    return .70 < z < .945 and ((x < -.055 and y > .075) or (x > .31 and y < -.025))


def cuff_region(x, y, z):
    return .875 < z < 1.065 and ((x < -.065 and y > .035) or (x > .32 and y < .015))


def classify_face(mesh, face):
    """Conservative, dataset-specific colour/height seeds, not universal labels."""
    indices = [v for v, _ in face]
    z = sum(mesh.vertices[i][2] for i in indices) / len(indices)
    r, g, b = (sum(mesh.colours[i][c] for i in indices) / len(indices) for c in range(3))
    x = sum(mesh.vertices[i][0] for i in indices) / len(indices)
    y = sum(mesh.vertices[i][1] for i in indices) / len(indices)
    green = g > r * 1.20 and g > b * 1.07 and g > .075
    skin = r > g * 1.14 and r > b * 1.23 and r > .19
    if z < .115:
        return "shoes", .95
    if hand_region(x,y,z) and (z < .875 or skin):
        return "body", .83
    if cuff_region(x,y,z):
        return "jacket", .79
    if z > 1.73:
        return "headwear", .94
    if green and .91 < z < 1.64:
        return "jacket", .97
    if skin and (z > 1.56 or z < 1.02):
        return "body", .94
    if 1.61 < z <= 1.73 and abs(x - .065) < .14:
        return "body", .80  # eyes, brows and hairline stay with the face
    if z < .18:
        return "shoes", .55
    if z < .96:
        return "trousers", .82
    if z > 1.04:
        return "jacket", .72  # logos, cuffs and zip
    return "trousers", .51


def floor_artifact_faces(mesh):
    """Flag flat floor fragments outside the raised shoe footprint.

    This is a reversible, source-specific visibility mask, not deletion.
    A conservative 8 mm margin protects the scan's actual sole silhouette.
    """
    def cross(o,a,b):
        return (a[0]-o[0])*(b[1]-o[1])-(a[1]-o[1])*(b[0]-o[0])
    def hull(points):
        points=sorted(set(points))
        if len(points)<3:return []
        lo=[];hi=[]
        for p in points:
            while len(lo)>=2 and cross(lo[-2],lo[-1],p)<=0:lo.pop()
            lo.append(p)
        for p in reversed(points):
            while len(hi)>=2 and cross(hi[-2],hi[-1],p)<=0:hi.pop()
            hi.append(p)
        return lo[:-1]+hi[:-1]
    footprints=[hull([(x,y) for x,y,z in mesh.vertices
                       if (x<.06 if side==0 else x>=.06) and .015<z<.09])
                for side in (0,1)]
    if any(len(h)<3 for h in footprints):return set()
    def inside(p,poly):
        return all(cross(a,b,p)>=-.008*math.hypot(b[0]-a[0],b[1]-a[1])
                   for a,b in zip(poly,poly[1:]+poly[:1]))
    flagged=set()
    for i,f in enumerate(mesh.faces):
        v=[mesh.vertices[j] for j,_ in f]
        if max(p[2] for p in v)>.008:continue
        a,b,c=v[:3];u=[b[j]-a[j] for j in range(3)];w=[c[j]-a[j] for j in range(3)]
        normal=(u[1]*w[2]-u[2]*w[1],u[2]*w[0]-u[0]*w[2],u[0]*w[1]-u[1]*w[0])
        length=math.hypot(*normal)
        if not length or abs(normal[2])/length<.85:continue
        center=tuple(sum(p[j] for p in v)/len(v) for j in range(2))
        if not inside(center,footprints[int(center[0]>=.06)]):flagged.add(i)
    return flagged


def partition(mesh, iterations=2):
    """Smooth only uncertain boundary labels over edge-adjacent faces."""
    artifacts=floor_artifact_faces(mesh)
    seed = [("scan_artifact",1.) if i in artifacts else classify_face(mesh,f)
            for i,f in enumerate(mesh.faces)]
    labels = [s[0] for s in seed]
    edge_faces = defaultdict(list)
    for fi, f in enumerate(mesh.faces):
        ids = [v for v, _ in f]
        for a, b in zip(ids, ids[1:] + ids[:1]):
            edge_faces[tuple(sorted((a, b)))].append(fi)
    neighbours = [set() for _ in labels]
    for sharing in edge_faces.values():
        if len(sharing) == 2:
            a, b = sharing
            neighbours[a].add(b); neighbours[b].add(a)
    for _ in range(iterations):
        previous = labels[:]
        for i, (_, confidence) in enumerate(seed):
            if confidence >= .85 or not neighbours[i]:
                continue
            votes = Counter(previous[j] for j in neighbours[i])
            winner, count = votes.most_common(1)[0]
            if count == len(neighbours[i]) and count >= 2:
                labels[i] = winner
    groups = {part: [] for part in PARTS}
    for i, part in enumerate(labels):
        groups[part].append(i)
    return groups, tuple(c for _, c in seed)


def split_part(mesh, face_ids):
    """Return local topology and source mappings without welding UV seams."""
    remap, source_vertices, local_faces, uv_faces = {}, [], [], []
    for fi in face_ids:
        local, tex = [], []
        for vi, ti in mesh.faces[fi]:
            if vi not in remap:
                remap[vi] = len(source_vertices)
                source_vertices.append(vi)
            local.append(remap[vi]); tex.append(mesh.uvs[ti])
        local_faces.append(tuple(local)); uv_faces.append(tuple(tex))
    return tuple(source_vertices), tuple(local_faces), tuple(uv_faces)
