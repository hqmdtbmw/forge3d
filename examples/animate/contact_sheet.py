"""Render a contact sheet of the mannequin walking and jumping (preview shading).

    python -I examples/animate/contact_sheet.py examples/animate/walk-jump.png
"""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from forge.animate.motion import jump, walk                    # noqa: E402
from forge.animate.skeleton import Biped                       # noqa: E402
from forge.animate.skin import bind, deform, mannequin         # noqa: E402
from forge.imageio import write_png                            # noqa: E402
from forge.render.preview import shade                         # noqa: E402
from forge.render.scene import Camera, Material, Mesh, Plane, Scene  # noqa: E402

COLOURS = {"shirt": (0.15, 0.35, 0.7), "body_head": (0.75, 0.55, 0.45)}


def frame(bd, joints, b, look):
    Vs = deform(bd, joints, b)
    mats = [Material((0.55, 0.55, 0.55))] + [Material(COLOURS.get(p.name, (0.7, 0.62, 0.55))) for p in bd]
    meshes = [Mesh(V, p.faces, i + 1) for i, (V, p) in enumerate(zip(Vs, bd))]
    cam = Camera(position=(look[0] + 0.6, 1.2, 3.4), look_at=(look[0], 0.9, 0.0), fov_deg=40, width=160, height=200)
    return shade(Scene(camera=cam, materials=mats, meshes=meshes, planes=[Plane(material=0)]))


def main(out):
    b = Biped()
    bd = bind(mannequin(b), b)
    tiles = []
    for m, times in ((walk(b), (0.3, 0.55, 0.8, 1.05)), (jump(b), (0.5, 0.95, 1.2, 1.6))):
        for tt in times:
            k = int(np.argmin(np.abs(m.t - tt)))
            joints = {n: v[k] for n, v in m.joints.items()}
            tiles.append(frame(bd, joints, b, joints["pelvis"]))
    write_png(out, np.concatenate(tiles, axis=1))


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else Path("walk-jump.png"))
