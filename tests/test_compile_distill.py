import json
import runpy
from pathlib import Path

import numpy as np
import pytest

from forge import distill
from forge.compile import compile_scene
from forge.render import render
from forge.render.meshcodec import decode, encode
from forge.render.scene import Box, Camera, Material, Mesh, Plane, Scene, Sphere
from forge.runtime import BakeUnsupported, bake, render_baked
from forge.score import delta_e2000, ssim

ROOT = Path(__file__).resolve().parent.parent
ASSETS = runpy.run_path(str(ROOT / "examples/distill/make_assets.py"))


def test_mesh_sphere_renders_like_the_analytic_sphere():
    V, F = ASSETS["uv_sphere"]((0, 0.5, 0), 0.5, 48, 24)
    cam = Camera(position=(0, 0.8, 3), look_at=(0, 0.5, 0), width=40, height=30)
    m = [Material((0.6, 0.5, 0.4))]
    from forge.render.preview import shade
    a = shade(Scene(camera=cam, materials=m, meshes=[Mesh(V, F)]))
    b = shade(Scene(camera=cam, materials=m, spheres=[Sphere((0, 0.5, 0), 0.5)]))
    assert ssim(a, b) > 0.97 and delta_e2000(a, b) < 1.0


def test_box_intersection_and_normals():
    sc = Scene(camera=Camera(position=(0, 0, 3), look_at=(0, 0, 0), width=8, height=6),
               boxes=[Box((0, 0, 0), (0.5, 0.5, 0.5))])
    o = np.array([[0.0, 0.0, 3.0], [0.2, 0.1, 3.0]])
    d = np.array([[0.0, 0.0, -1.0], [0.0, 0.0, -1.0]])
    t, idx = sc.intersect(o, d)
    assert np.allclose(t, 2.5) and (idx == 0).all()
    assert np.allclose(sc.normal(o + t[:, None] * d, idx, d), [[0, 0, 1], [0, 0, 1]])


def test_mesh_codec_round_trip_is_within_quantisation():
    V, F = ASSETS["uv_sphere"]((0, 0.5, 0), 0.5, 32, 16, noise=0.03)
    V2, F2 = decode(json.loads(json.dumps(encode(V, F))))
    assert (F2 == F).all()
    assert np.abs(V2 - V).max() <= (V.max(0) - V.min(0)).max() / 65535


def test_distill_rebuilds_primitives_and_passes_quality_gate(tmp_path):
    ASSETS["write_obj"](tmp_path / "props.obj", [
        ("ball", *ASSETS["uv_sphere"]((0, 0.5, 0), 0.5, 192, 96)),
        ("crate", *ASSETS["grid_box"]((1.2, 0.35, 0.2), (0.35, 0.35, 0.35), 20)),
    ])
    rep = distill.measure(tmp_path / "props.obj", tmp_path / "out.json", width=64, height=48)
    assert [p["as"] for p in rep["parts"]] == ["sphere", "box"]
    assert rep["passed"], rep["quality"]
    assert rep["ratio"] > 100
    # the distilled file loads as a normal FORGE scene
    assert len(Scene.from_dict(json.loads((tmp_path / "out.json").read_text())).spheres) == 1


def test_distill_falls_back_honestly_on_a_scanned_looking_rock(tmp_path):
    ASSETS["write_obj"](tmp_path / "rock.obj", [("rock", *ASSETS["uv_sphere"]((0, 0.5, 0), 0.5, 48, 24, noise=0.03))])
    rep = distill.measure(tmp_path / "rock.obj", tmp_path / "out.json", width=48, height=36)
    assert rep["parts"][0]["as"].startswith("mesh")
    assert rep["passed"]              # quality kept ...
    assert rep["ratio"] < 20          # ... but v0 cannot make it small: this is where it breaks


def test_obj_seams_are_welded():
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "b.obj"
        ASSETS["write_obj"](p, [("crate", *ASSETS["grid_box"]((0, 0, 0), (1, 1, 1), 2))])
        assert len(distill.load_obj(p)) == 1


def small_scene():
    return Scene(camera=Camera(position=(1.6, 0.9, 2.6), look_at=(0, 0.4, 0), width=48, height=36),
                 materials=[Material((0.7, 0.3, 0.2)), Material((0.5, 0.5, 0.5))],
                 spheres=[Sphere((0, 0.5, 0), 0.5, 0), Sphere((0.8, 0.2, 0.3), 0.2, 0)],
                 planes=[Plane(material=1)], environment=(0.4, 0.4, 0.4))


def test_baked_runtime_matches_path_tracing_from_a_new_viewpoint():
    sc = small_scene()
    b = bake(sc, samples=96)
    cam = Camera(position=(-2.0, 1.2, 1.5), look_at=(0, 0.4, 0), width=48, height=36)
    from forge.compile import _with_camera
    ref = render(_with_camera(sc, cam), spp=384, seed=3, pixel_centres=True)
    img = render_baked(sc, b, camera=cam)
    assert delta_e2000(img, ref) < 1.0 and ssim(img, ref) > 0.95


def test_bake_refuses_what_it_cannot_do_yet():
    with pytest.raises(BakeUnsupported):
        bake(Scene(boxes=[Box((0, 0, 0), (1, 1, 1))]))


def test_compile_reports_size_quality_fps_and_only_invisible_degradation(tmp_path):
    rep = compile_scene(small_scene(), tmp_path, targets=("film", "runtime"), film_spp=256, bake_samples=64)
    rt = rep["targets"]["runtime"]
    assert rt["supported"] and rt["package_bytes"] < 200_000
    assert rt["quality_vs_film"]["fps"] > 0
    fi = rt["fastest_invisible"]
    assert fi is None or fi["invisible"]
    assert (tmp_path / "film.png").exists() and (tmp_path / "runtime.png").exists()


def test_runtime_package_loads_and_renders_identically(tmp_path):
    from forge.runtime import load_package, save_package
    sc = small_scene()
    b = bake(sc, samples=32)
    n = save_package(tmp_path / "pkg", sc, b)
    assert n > 0 and {p.name for p in (tmp_path / "pkg").iterdir()} == {"scene.json", "meta.json", "bake.npz"}
    sc2, b2 = load_package(tmp_path / "pkg")
    assert np.allclose(render_baked(sc2, b2), render_baked(sc, b))


def test_obj_negative_indices_are_relative_to_their_declaration(tmp_path):
    p = tmp_path / "neg.obj"
    p.write_text("o a\nv 0 0 0\nv 1 0 0\nv 0 1 0\nf -3 -2 -1\no b\nv 5 0 0\nv 6 0 0\nv 5 1 0\nf -3 -2 -1\n")
    parts = distill.load_obj(p)
    assert sorted(float(V[:, 0].min()) for _, V, _ in parts) == [0.0, 5.0]


def test_box_and_mesh_only_assets_get_a_framed_first_frame(tmp_path):
    from forge.oneshot import build_alive
    from forge.perfect.defects import detect_camera, subject_mask
    ASSETS["write_obj"](tmp_path / "far.obj", [("crate", *ASSETS["grid_box"]((30, 12, -40), (0.5, 0.5, 0.5), 4))])
    sc, frame, *_ = build_alive(tmp_path / "far.obj", 48, 36)
    assert subject_mask(sc).any() and detect_camera(sc) == []
    assert sc.boxes[0].center[1] == pytest.approx(D_ground(sc) + 0.5)


def D_ground(sc):
    from forge.perfect.defects import ground_y
    return ground_y(sc)


def test_glb_keeps_plane_orientation():
    from forge.export import read_glb, to_glb
    sc = Scene(planes=[Plane((5, 0, 0), (1, 0, 0))])
    _, prims = read_glb(to_glb(sc))
    V = prims[0][0]
    assert np.allclose(V[:, 0], 5.0)


def _two_material_obj(d, kd_red="0.8 0.1 0.1", with_uv=False):
    (d / "m.mtl").write_text(f"newmtl red\nKd {kd_red}\nnewmtl blue\nKd 0.1 0.2 0.8\n")
    V1, F1 = ASSETS["uv_sphere"]((0, 0.5, 0), 0.5, 96, 48)
    V2, F2 = ASSETS["uv_sphere"]((1.2, 0.3, 0), 0.3, 64, 32)
    lines = ["mtllib m.mtl", "o ball", "usemtl red"]
    lines += [f"v {x} {y} {z}" for x, y, z in V1]
    if with_uv:
        lines += ["vt 0 0", "vt 1 0", "vt 0 1"]
    lines += [f"f {a+1} {b+1} {c+1}" for a, b, c in F1]
    lines += ["o marble", "usemtl blue"]
    lines += [f"v {x} {y} {z}" for x, y, z in V2]
    off = len(V1)
    lines += [f"f {a+1+off} {b+1+off} {c+1+off}" for a, b, c in F2]
    (d / "two.obj").write_text("\n".join(lines) + "\n")
    return d / "two.obj"


def test_source_materials_are_carried_and_fingerprinted(tmp_path):
    a = tmp_path / "a"; a.mkdir()
    b = tmp_path / "b"; b.mkdir()
    ra = distill.measure(_two_material_obj(a), tmp_path / "a.json", width=48, height=36)
    rb = distill.measure(_two_material_obj(b, kd_red="0.1 0.8 0.1"), tmp_path / "b.json", width=48, height=36)
    # only the material changed: the fingerprint and the distilled colour must both change
    assert ra["source_fingerprint"] != rb["source_fingerprint"]
    assert ra["parts"][0]["albedo"] == pytest.approx([0.8, 0.1, 0.1])
    assert rb["parts"][0]["albedo"] == pytest.approx([0.1, 0.8, 0.1])
    assert ra["inventory"]["materials_used"] == ["blue", "red"]
    assert ra["passed"] and ra["full_asset_fidelity"]["status"] == "PASS"


def test_features_not_imported_block_full_asset_fidelity(tmp_path):
    rep = distill.measure(_two_material_obj(tmp_path, with_uv=True), tmp_path / "o.json", width=48, height=36)
    assert rep["geometry_fidelity"]["passed"]
    assert not rep["full_asset_fidelity"]["passed"]
    assert rep["full_asset_fidelity"]["status"].startswith("UNVERIFIED")
    assert any("texture coordinates" in u for u in rep["full_asset_fidelity"]["unsupported"])
    assert rep["passed"] is False      # geometry alone never certifies the whole asset


def test_open_shells_never_become_solids(tmp_path):
    # a garment band lies exactly on a sphere but is open: it must stay a separate surface
    ASSETS["write_obj"](tmp_path / "c.obj", ASSETS["character_parts"]("shirt"))
    rep = distill.measure(tmp_path / "c.obj", tmp_path / "c.json", width=48, height=36)
    kinds = {p["part"]: p["as"] for p in rep["parts"]}
    assert kinds["body_torso"] == "sphere" and kinds["body_head"] == "sphere"
    assert kinds["shirt"].startswith("open surface")
    # a box with one side missing is not a box
    V, F = ASSETS["grid_box"]((0, 0, 0), (1, 1, 1), 2)
    ASSETS["write_obj"](tmp_path / "open.obj", [("crate", V, F[:-8])])
    parts = distill.load_obj(tmp_path / "open.obj")
    assert not distill.is_closed(distill._weld_faces(parts[0][1], parts[0][2]))


def test_clothes_off_body_and_garment_swap_leave_the_body_untouched(tmp_path):
    from forge.law import separability
    ASSETS["main"](tmp_path)
    sep = separability(tmp_path)
    assert sep["passed"], sep["checks"]
    assert sep["unverified"]          # rig and motion aren't claimed yet


def test_adding_a_part_keeps_implicit_default_materials():
    from forge.parts import add_part, untouched
    recipe = {"spheres": [{"name": "a", "center": [0, 0.5, 0], "radius": 0.5}]}
    out = add_part(recipe, "spheres", {"name": "b", "center": [2, 0.3, 0], "radius": 0.3}, (0.9, 0.1, 0.1))
    sc = Scene.from_dict(out)
    assert sc.materials[sc.spheres[0].material].albedo == tuple(Scene().materials[0].albedo) or \
        list(sc.materials[sc.spheres[0].material].albedo) == [0.8, 0.8, 0.8]
    assert list(sc.materials[sc.spheres[1].material].albedo) == [0.9, 0.1, 0.1]
