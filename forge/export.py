"""Export a FORGE scene to glTF 2.0 binary (.glb), and read it back to check.

    python -m forge.export SCENE.json --out scene.glb

Analytic primitives are tessellated at export time (at a density chosen so the
silhouette error stays under the same invisibility threshold the rest of FORGE
uses), because GLB has no spheres. The round-trip check rebuilds a scene from
the GLB and compares noise-free renders against the source, plus bounds and
material colours. A strict reader here enforces the GLB container rules; an
independent validator (Khronos glTF-Validator) is the next step for acceptance.
"""

from __future__ import annotations

import argparse
import json
import struct
import sys
from pathlib import Path

import numpy as np

from .render.scene import Camera, Material, Mesh, Scene

GLB_MAGIC, JSON_CHUNK, BIN_CHUNK = 0x46546C67, 0x4E4F534A, 0x004E4942



def _gltf_material(m) -> dict:
    """glTF metallic-roughness material. A Lambertian FORGE material is written as
    metallic 0, roughness 1 (what other viewers show) and marked in extras, so
    FORGE reads it back as exactly the material it was."""
    g = {"pbrMetallicRoughness": {"baseColorFactor": [*map(float, m.albedo), 1.0],
                                  "metallicFactor": float(m.metallic or 0.0),
                                  "roughnessFactor": float(1.0 if m.roughness is None else m.roughness)}}
    if not m.is_pbr:
        g["extras"] = {"forge_lambertian": True}
    return g


def material_from_gltf(g: dict):
    pmr = g.get("pbrMetallicRoughness", {})
    base = tuple(pmr.get("baseColorFactor", [1, 1, 1, 1])[:3])
    if g.get("extras", {}).get("forge_lambertian"):
        return Material(base)
    return Material(base, float(pmr.get("metallicFactor", 1.0)), float(pmr.get("roughnessFactor", 1.0)))

def _uv_sphere(c, r, nu=96, nv=48):
    th = np.linspace(0, np.pi, nv + 1)
    ph = np.linspace(0, 2 * np.pi, nu + 1)
    T, P = np.meshgrid(th, ph, indexing="ij")
    n = np.stack([np.sin(T) * np.cos(P), np.cos(T), np.sin(T) * np.sin(P)], -1).reshape(-1, 3)
    F = []
    for i in range(nv):
        for j in range(nu):
            a, b = i * (nu + 1) + j, i * (nu + 1) + j + 1
            c2, d = a + nu + 1, b + nu + 1
            if i > 0:
                F.append([a, b, c2])
            if i < nv - 1:
                F.append([b, d, c2])
    return np.asarray(c) + r * n, n, np.array(F)


def _box(c, h):
    V, N, F = [], [], []
    for axis in range(3):
        for sign in (-1.0, 1.0):
            u, v = [k for k in range(3) if k != axis]
            base = len(V)
            for du, dv in [(-1, -1), (1, -1), (1, 1), (-1, 1)]:
                p = np.array(c, dtype=float)
                p[axis] += sign * h[axis]; p[u] += du * h[u]; p[v] += dv * h[v]
                V.append(p)
                n = np.zeros(3); n[axis] = sign; N.append(n)
            q = [base, base + 1, base + 2, base + 3]
            tri = [[q[0], q[1], q[2]], [q[0], q[2], q[3]]]
            # keep outward winding
            e1, e2 = V[q[1]] - V[q[0]], V[q[2]] - V[q[0]]
            if np.cross(e1, e2)[axis] * sign < 0:
                tri = [[t[0], t[2], t[1]] for t in tri]
            F += tri
    return np.array(V), np.array(N), np.array(F)


def _ground(p, size=20.0):
    """A large square in the plane's own basis, facing along its normal."""
    n = np.asarray(p.normal, dtype=np.float64)
    n = n / np.linalg.norm(n)
    a = np.array([1.0, 0, 0]) if abs(n[0]) < 0.9 else np.array([0, 0, 1.0])
    u = np.cross(n, a); u /= np.linalg.norm(u)
    v = np.cross(n, u)
    c = np.asarray(p.point, dtype=np.float64)
    V = np.array([c + size * (su * u + sv * v) for su, sv in [(-1, -1), (1, -1), (1, 1), (-1, 1)]])
    F = np.array([[0, 1, 2], [0, 2, 3]])
    if np.dot(np.cross(V[1] - V[0], V[2] - V[0]), n) < 0:
        F = F[:, [0, 2, 1]]
    return V, np.tile(n, (4, 1)), F


def to_glb(scene: Scene, sphere_segments: int = 96) -> bytes:
    prims = []   # (V, N, F, material)
    for s in scene.spheres:
        prims.append((*_uv_sphere(s.center, s.radius, sphere_segments, sphere_segments // 2), s.material))
    for b in scene.boxes:
        prims.append((*_box(b.center, b.half), b.material))
    for p in scene.planes:
        prims.append((*_ground(p), p.material))
    for m in scene.meshes:
        prims.append((m.vertices, m.vertex_normals, m.faces, m.material))

    binbuf = bytearray()
    views, accessors, meshes, nodes = [], [], [], []

    def add(arr, comp, typ, target):
        nonlocal binbuf
        while len(binbuf) % 4:
            binbuf += b"\x00"
        data = arr.tobytes()
        views.append({"buffer": 0, "byteOffset": len(binbuf), "byteLength": len(data), "target": target})
        acc = {"bufferView": len(views) - 1, "componentType": comp, "count": len(arr), "type": typ}
        if typ == "VEC3" and comp == 5126:
            acc["min"] = arr.min(0).tolist(); acc["max"] = arr.max(0).tolist()
        accessors.append(acc)
        binbuf += data
        return len(accessors) - 1

    for V, N, F, mat in prims:
        pos = add(np.asarray(V, dtype=np.float32), 5126, "VEC3", 34962)
        nrm = add(np.asarray(N, dtype=np.float32), 5126, "VEC3", 34962)
        idx = add(np.asarray(F, dtype=np.uint32).reshape(-1), 5125, "SCALAR", 34963)
        meshes.append({"primitives": [{"attributes": {"POSITION": pos, "NORMAL": nrm}, "indices": idx,
                                       "material": int(mat)}]})
        nodes.append({"mesh": len(meshes) - 1})
    gltf = {
        "asset": {"version": "2.0", "generator": "FORGE forge.export"},
        "scene": 0, "scenes": [{"nodes": list(range(len(nodes)))}], "nodes": nodes, "meshes": meshes,
        "materials": [_gltf_material(m) for m in scene.materials],
        "accessors": accessors, "bufferViews": views, "buffers": [{"byteLength": len(binbuf)}],
    }
    js = json.dumps(gltf, separators=(",", ":")).encode()
    js += b" " * (-len(js) % 4)
    while len(binbuf) % 4:
        binbuf += b"\x00"
    body = struct.pack("<II", len(js), JSON_CHUNK) + js + struct.pack("<II", len(binbuf), BIN_CHUNK) + bytes(binbuf)
    return struct.pack("<III", GLB_MAGIC, 2, 12 + len(body)) + body


def read_glb(data: bytes) -> tuple[dict, list]:
    """Strict GLB reader: returns (gltf json, [(V, F, material_index)])."""
    magic, version, length = struct.unpack_from("<III", data, 0)
    if magic != GLB_MAGIC or version != 2 or length != len(data):
        raise ValueError("not a valid GLB 2.0 container")
    jl, jt = struct.unpack_from("<II", data, 12)
    if jt != JSON_CHUNK or jl % 4:
        raise ValueError("first chunk must be 4-byte aligned JSON")
    gltf = json.loads(data[20:20 + jl])
    bl, bt = struct.unpack_from("<II", data, 20 + jl)
    if bt != BIN_CHUNK:
        raise ValueError("second chunk must be BIN")
    binbuf = data[28 + jl:28 + jl + bl]
    types = {5126: np.float32, 5125: np.uint32}
    width = {"VEC3": 3, "SCALAR": 1}

    def acc(i):
        a = gltf["accessors"][i]
        v = gltf["bufferViews"][a["bufferView"]]
        arr = np.frombuffer(binbuf, dtype=types[a["componentType"]], count=a["count"] * width[a["type"]],
                            offset=v["byteOffset"])
        return arr.reshape(a["count"], width[a["type"]]) if a["type"] == "VEC3" else arr
    out = []
    for node in gltf["scenes"][gltf["scene"]]["nodes"]:
        for prim in gltf["meshes"][gltf["nodes"][node]["mesh"]]["primitives"]:
            V = acc(prim["attributes"]["POSITION"]).astype(np.float64)
            F = acc(prim["indices"]).astype(np.int64).reshape(-1, 3)
            if F.max() >= len(V):
                raise ValueError("index out of range")
            out.append((V, F, prim.get("material", 0)))
    return gltf, out


def round_trip(scene: Scene, glb: bytes, width=96, height=72) -> dict:
    """Rebuild the scene from the GLB and compare against the source."""
    from .render.preview import shade
    from .score import delta_e2000, psnr, ssim
    gltf, prims = read_glb(glb)
    mats = [material_from_gltf(m) for m in gltf["materials"]]
    back = Scene(materials=mats, meshes=[Mesh(V, F, mi) for V, F, mi in prims])
    cam = scene.camera
    cam2 = Camera(cam.position, cam.look_at, cam.up, cam.fov_deg, width, height)
    src = Scene(camera=cam2, materials=scene.materials, spheres=scene.spheres, planes=scene.planes,
                boxes=scene.boxes, meshes=scene.meshes)
    dst = Scene(camera=cam2, materials=back.materials, meshes=back.meshes)
    a, b = shade(src), shade(dst)
    colour_err = max(float(np.abs(np.array(m1.albedo) - np.array(m2.albedo)).max())
                     for m1, m2 in zip(scene.materials, mats)) if mats else 0.0
    q = {"psnr_db": psnr(b, a), "ssim": ssim(b, a), "delta_e2000": delta_e2000(b, a),
         "material_colour_error": colour_err, "bytes": len(glb)}
    q["passed"] = q["ssim"] >= 0.98 and q["delta_e2000"] <= 1.0 and colour_err < 1e-6
    return q


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="forge.export", description="Export a FORGE scene to GLB and verify the round trip.")
    ap.add_argument("scene", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    sc = Scene.from_dict(json.loads(a.scene.read_text()))
    glb = to_glb(sc)
    a.out.write_bytes(glb)
    q = round_trip(sc, glb)
    print(f"{'PASS' if q['passed'] else 'FAIL'}  {a.out.name}: {q['bytes']:,} bytes; round trip SSIM {q['ssim']:.4f}, "
          f"Delta E {q['delta_e2000']:.3f}, colour error {q['material_colour_error']:.1e}")
    return 0 if q["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
