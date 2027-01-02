"""Export a bound, animated character as an animated GLB (glTF 2.0).

Each bone is a node; each rigidly bound part is a mesh on its bone's node, with
vertices stored in the rest pose; the animation moves the bone nodes
(translation + rotation per frame). That is plain glTF, so any viewer or
engine that plays glTF animation plays it, with the parts still separate and
named (body parts, garments), never merged into one mesh.

`round_trip()` reads the file back, rebuilds every vertex at every frame from
the stored tracks, and measures the largest difference from FORGE's own
deformation.
"""

from __future__ import annotations

import json
import struct

import numpy as np

from .motion import Motion
from .skin import BoundPart, _vertex_normals, bone_transforms, deform, facing_at, rest_joints

GLB_MAGIC, JSON_CHUNK, BIN_CHUNK = 0x46546C67, 0x4E4F534A, 0x004E4942


def _quat(R):
    """Rotation matrix -> unit quaternion (x, y, z, w)."""
    t = np.trace(R)
    if t > 0:
        s = np.sqrt(t + 1.0) * 2
        q = [(R[2, 1] - R[1, 2]) / s, (R[0, 2] - R[2, 0]) / s, (R[1, 0] - R[0, 1]) / s, 0.25 * s]
    elif R[0, 0] > R[1, 1] and R[0, 0] > R[2, 2]:
        s = np.sqrt(1.0 + R[0, 0] - R[1, 1] - R[2, 2]) * 2
        q = [0.25 * s, (R[0, 1] + R[1, 0]) / s, (R[0, 2] + R[2, 0]) / s, (R[2, 1] - R[1, 2]) / s]
    elif R[1, 1] > R[2, 2]:
        s = np.sqrt(1.0 + R[1, 1] - R[0, 0] - R[2, 2]) * 2
        q = [(R[0, 1] + R[1, 0]) / s, 0.25 * s, (R[1, 2] + R[2, 1]) / s, (R[0, 2] - R[2, 0]) / s]
    else:
        s = np.sqrt(1.0 + R[2, 2] - R[0, 0] - R[1, 1]) * 2
        q = [(R[0, 2] + R[2, 0]) / s, (R[1, 2] + R[2, 1]) / s, 0.25 * s, (R[1, 0] - R[0, 1]) / s]
    q = np.array(q)
    return q / np.linalg.norm(q)


def _rot(q):
    x, y, z, w = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def to_animated_glb(bound: list[BoundPart], motions: list[Motion], colours: dict | None = None) -> bytes:
    """One GLB with the character's parts on bone nodes and one animation per motion."""
    if any(p.blend is not None for p in bound):
        raise ValueError("blended (smooth-skinned) parts need a glTF skin; this exporter writes rigid parts only")
    b = motions[0].biped
    rest = rest_joints(b)
    bones = [(p, c) for p, c, _ in b.bones()]
    colours = colours or {}
    binbuf = bytearray()
    views, accessors = [], []

    def add(arr, comp, typ, target=None, minmax=False):
        nonlocal binbuf
        while len(binbuf) % 4:
            binbuf += b"\x00"
        data = np.ascontiguousarray(arr).tobytes()
        view = {"buffer": 0, "byteOffset": len(binbuf), "byteLength": len(data)}
        if target:
            view["target"] = target
        views.append(view)
        acc = {"bufferView": len(views) - 1, "componentType": comp, "count": len(arr), "type": typ}
        if minmax:
            a2 = np.asarray(arr).reshape(len(arr), -1)
            acc["min"] = a2.min(0).tolist(); acc["max"] = a2.max(0).tolist()
        accessors.append(acc)
        binbuf += data
        return len(accessors) - 1

    nodes = [{"name": f"bone:{p}->{c}", "children": []} for p, c in bones]
    meshes, materials = [], []
    for part in bound:
        V = part.vertices.astype(np.float32)
        N = _vertex_normals(part.vertices, part.faces).astype(np.float32)
        pos = add(V, 5126, "VEC3", 34962, minmax=True)
        nrm = add(N, 5126, "VEC3", 34962)
        idx = add(part.faces.astype(np.uint32).reshape(-1), 5125, "SCALAR", 34963)
        materials.append({"name": part.name, "doubleSided": bool(part.garment),   # an open garment shows both sides
                          "pbrMetallicRoughness": {
            "baseColorFactor": [*colours.get(part.name, (0.7, 0.62, 0.55)), 1.0],
            "metallicFactor": 0.0, "roughnessFactor": 1.0}})
        meshes.append({"name": part.name, "primitives": [{"attributes": {"POSITION": pos, "NORMAL": nrm},
                                                          "indices": idx, "material": len(materials) - 1}]})
        nodes.append({"name": part.name, "mesh": len(meshes) - 1,
                      "extras": {"forge_part": part.name, "garment": bool(part.garment)}})
        nodes[bones.index(part.bone)]["children"].append(len(nodes) - 1)
    for n in nodes[:len(bones)]:
        if not n["children"]:
            del n["children"]

    animations = []
    for m in motions:
        t = (m.t - m.t[0]).astype(np.float32)
        tin = add(t, 5126, "SCALAR", minmax=True)
        trs = [bone_transforms({k: v[f] for k, v in m.joints.items()}, rest, b, facing_at(m, f)) for f in range(len(t))]
        samplers, channels = [], []
        for bi, bn in enumerate(bones):
            Rs = [trs[f][bn][0] for f in range(len(t))]
            q = np.array([_quat(R) for R in Rs])
            for f in range(1, len(q)):       # keep the shorter way round between samples
                if q[f] @ q[f - 1] < 0:
                    q[f] = -q[f]
            tr = np.array([trs[f][bn][2] - Rs[f] @ trs[f][bn][1] for f in range(len(t))])
            samplers += [{"input": tin, "output": add(tr.astype(np.float32), 5126, "VEC3"), "interpolation": "LINEAR"},
                         {"input": tin, "output": add(q.astype(np.float32), 5126, "VEC4"), "interpolation": "LINEAR"}]
            channels += [{"sampler": len(samplers) - 2, "target": {"node": bi, "path": "translation"}},
                         {"sampler": len(samplers) - 1, "target": {"node": bi, "path": "rotation"}}]
        animations.append({"name": m.label or "motion", "samplers": samplers, "channels": channels})

    gltf = {"asset": {"version": "2.0", "generator": "FORGE forge.animate.glb"},
            "scene": 0, "scenes": [{"nodes": list(range(len(bones)))}],
            "nodes": nodes, "meshes": meshes, "materials": materials, "animations": animations,
            "accessors": accessors, "bufferViews": views, "buffers": [{"byteLength": len(binbuf)}]}
    js = json.dumps(gltf, separators=(",", ":")).encode()
    js += b" " * (-len(js) % 4)
    while len(binbuf) % 4:
        binbuf += b"\x00"
    body = struct.pack("<II", len(js), JSON_CHUNK) + js + struct.pack("<II", len(binbuf), BIN_CHUNK) + bytes(binbuf)
    return struct.pack("<III", GLB_MAGIC, 2, 12 + len(body)) + body


def _read(data: bytes):
    magic, ver, length = struct.unpack_from("<III", data, 0)
    if magic != GLB_MAGIC or ver != 2 or length != len(data):
        raise ValueError("not a GLB 2.0 file")
    jl, jt = struct.unpack_from("<II", data, 12)
    gltf = json.loads(data[20:20 + jl])
    bl, bt = struct.unpack_from("<II", data, 20 + jl)
    if jt != JSON_CHUNK or bt != BIN_CHUNK:
        raise ValueError("bad chunk layout")
    binary = data[28 + jl:28 + jl + bl]

    def acc(i):
        a = gltf["accessors"][i]
        v = gltf["bufferViews"][a["bufferView"]]
        dt = {5126: np.float32, 5125: np.uint32}[a["componentType"]]
        k = {"SCALAR": 1, "VEC3": 3, "VEC4": 4}[a["type"]]
        arr = np.frombuffer(binary, dtype=dt, count=a["count"] * k, offset=v["byteOffset"])
        return arr.reshape(a["count"], k) if k > 1 else arr
    return gltf, acc


def round_trip(glb: bytes, bound: list[BoundPart], motions: list[Motion]) -> dict:
    """Rebuild every vertex at every sample from the file; compare with FORGE's deformation."""
    gltf, acc = _read(glb)
    b = motions[0].biped
    parent = {}
    for i, n in enumerate(gltf["nodes"]):
        for c in n.get("children", []):
            parent[c] = i
    part_nodes = {n["name"]: i for i, n in enumerate(gltf["nodes"]) if "mesh" in n}
    worst = 0.0
    for a, m in zip(gltf["animations"], motions):
        tracks = {}
        for ch in a["channels"]:
            s = a["samplers"][ch["sampler"]]
            tracks[(ch["target"]["node"], ch["target"]["path"])] = acc(s["output"])
        for f in range(len(m.t)):
            ref = deform(bound, {k: v[f] for k, v in m.joints.items()}, b)
            for part, V_ref in zip(bound, ref):
                ni = part_nodes[part.name]
                bn = parent[ni]
                R = _rot(tracks[(bn, "rotation")][f].astype(np.float64))
                T = tracks[(bn, "translation")][f].astype(np.float64)
                mesh = gltf["meshes"][gltf["nodes"][ni]["mesh"]]
                V = acc(mesh["primitives"][0]["attributes"]["POSITION"]).astype(np.float64)
                worst = max(worst, float(np.abs(V @ R.T + T - V_ref).max()))
    names = [n["name"] for n in gltf["nodes"] if "mesh" in n]
    return {"bytes": len(glb), "animations": [a["name"] for a in gltf["animations"]], "parts": names,
            "max_vertex_error_m": worst, "passed": worst < 1e-4 and len(names) == len(bound)}
