"""Generate test assets in the shape other engines export: dense triangle OBJs.

    python examples/distill/make_assets.py OUTDIR

props.obj : a high-poly sphere, a finely subdivided box and a second sphere
            (~10 MB, ~300k triangles): the case distillation should crush.
rock.obj  : a sphere with random, scanned-looking displacement: not a primitive,
            so v0 must fall back to a compact mesh. This is where v0 breaks on
            size, and it is kept on purpose.
"""

import sys
from pathlib import Path

import numpy as np


def uv_sphere(c, r, nu, nv, noise=0.0, seed=0):
    th = np.linspace(0, np.pi, nv + 1)[1:-1]
    ph = np.linspace(0, 2 * np.pi, nu, endpoint=False)
    T, P = np.meshgrid(th, ph, indexing="ij")
    dirs = np.stack([np.sin(T) * np.cos(P), np.cos(T), np.sin(T) * np.sin(P)], -1).reshape(-1, 3)
    dirs = np.vstack([[0, 1, 0], dirs, [0, -1, 0]])
    rr = r * (1 + noise * np.random.default_rng(seed).standard_normal(len(dirs))) if noise else r
    V = dirs * np.atleast_1d(rr)[:, None] + c
    F = []
    ring = lambda i, j: 1 + i * nu + (j % nu)
    for j in range(nu):
        F.append([0, ring(0, j + 1), ring(0, j)])
    for i in range(nv - 3):
        for j in range(nu):
            a, b, cc, d = ring(i, j), ring(i, j + 1), ring(i + 1, j), ring(i + 1, j + 1)
            F += [[a, b, cc], [b, d, cc]]
    last = len(V) - 1
    for j in range(nu):
        F.append([last, ring(nv - 3, j), ring(nv - 3, j + 1)])
    return V, np.array(F)


def grid_box(c, h, n):
    V, F = [], []
    for axis in range(3):
        for sign in (-1, 1):
            u, v = [k for k in range(3) if k != axis]
            base = len(V)
            for i in range(n + 1):
                for j in range(n + 1):
                    p = np.array(c, dtype=float)
                    p[axis] += sign * h[axis]
                    p[u] += (2 * i / n - 1) * h[u]
                    p[v] += (2 * j / n - 1) * h[v]
                    V.append(p)
            for i in range(n):
                for j in range(n):
                    a = base + i * (n + 1) + j
                    F += [[a, a + 1, a + n + 1], [a + 1, a + n + 2, a + n + 1]]
    return np.array(V), np.array(F)


def band(c, r, nu, nv, lat_lo, lat_hi):
    """An open band of a sphere between two latitudes (radians from the top):
    the shape of a simple garment around a torso. Not closed, on purpose."""
    th = np.linspace(lat_lo, lat_hi, nv + 1)
    ph = np.linspace(0, 2 * np.pi, nu, endpoint=False)
    T, P = np.meshgrid(th, ph, indexing="ij")
    V = np.stack([np.sin(T) * np.cos(P), np.cos(T), np.sin(T) * np.sin(P)], -1).reshape(-1, 3) * r + c
    F = []
    for i in range(nv):
        for j in range(nu):
            a, b = i * nu + j, i * nu + (j + 1) % nu
            F += [[a, b, a + nu], [b, b + nu, a + nu]]
    return V, np.array(F)


def character_parts(garment="shirt"):
    """A minimal layered character: body parts and a separate garment shell.
    Used for the clothes-off-body test: the garment must stay a separate part
    that can be removed or swapped without touching the body."""
    torso = ("body_torso", *uv_sphere((0, 0.55, 0), 0.35, 96, 48))
    head = ("body_head", *uv_sphere((0, 1.08, 0), 0.18, 64, 32))
    r = {"shirt": 0.37, "jacket": 0.40}[garment]
    cloth = (garment, *band((0, 0.55, 0), r, 96, 24, 0.7, 2.2))
    return [torso, head, cloth]


def write_obj(path, parts, materials=None):
    """materials: optional {part name: (r, g, b)}; writes a sibling .mtl."""
    lines, off = [], 0
    if materials:
        mtl = Path(path).with_suffix(".mtl")
        mtl.write_text("".join(f"newmtl {n}\nKd {r} {g} {b}\n" for n, (r, g, b) in materials.items()))
        lines.append(f"mtllib {mtl.name}")
    for name, V, F in parts:
        lines.append(f"o {name}")
        if materials and name in materials:
            lines.append(f"usemtl {name}")
        lines += [f"v {x:.6f} {y:.6f} {z:.6f}" for x, y, z in V]
        lines += [f"f {a + 1 + off} {b + 1 + off} {c + 1 + off}" for a, b, c in F]
        off += len(V)
    Path(path).write_text("\n".join(lines) + "\n")


def main(out: Path, scale: int = 1):
    out.mkdir(parents=True, exist_ok=True)
    write_obj(out / "props.obj", [
        ("ball", *uv_sphere((0, 0.5, 0), 0.5, 256 * scale, 128 * scale)),
        ("crate", *grid_box((1.2, 0.35, 0.2), (0.35, 0.35, 0.35), 90 * scale)),
        ("marble", *uv_sphere((-0.8, 0.2, 0.5), 0.2, 128 * scale, 64 * scale)),
    ])
    write_obj(out / "rock.obj", [("rock", *uv_sphere((0, 0.5, 0), 0.5, 96, 48, noise=0.03))])
    colours = {"body_torso": (0.62, 0.45, 0.36), "body_head": (0.62, 0.45, 0.36),
               "shirt": (0.15, 0.3, 0.7), "jacket": (0.55, 0.12, 0.1)}
    write_obj(out / "character_shirt.obj", character_parts("shirt"), colours)
    write_obj(out / "character_jacket.obj", character_parts("jacket"), colours)


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else "build/assets"))
