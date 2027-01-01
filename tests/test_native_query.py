import json
import os
import shutil
from pathlib import Path

import numpy as np
import pytest

from forge.build_native import build
from forge.graph_render import GraphScene, fit_camera, preview
from forge.native_query import NativeQuery, NativeQueryError
from forge.render import render
from forge.render.camera import primary_rays
from forge.scenegraph import compile_graph

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def library(tmp_path_factory):
    compiler = os.environ.get("CXX") or ("cl" if os.name == "nt" else "c++")
    if not shutil.which(compiler):
        pytest.skip(f"C++ compiler unavailable: {compiler}")
    suffix = ".dll" if os.name == "nt" else ".dylib" if os.sys.platform == "darwin" else ".so"
    path = tmp_path_factory.mktemp("native") / ("forge_query" + suffix)
    return build(path, compiler)


def scene():
    def n(id, kind, params=None, inputs=()):
        return dict(id=id, kind=kind, params=params or {}, inputs=list(inputs))
    return compile_graph(dict(version=1, nodes=[
        n("ball", "sphere", dict(center=[.1, 0, 0], radius=.8)),
        n("box", "box", dict(center=[0, 0, 0], size=[1.4, 1.2, 1.6])),
        n("tube", "cylinder", dict(center=[0, 0, 0], radius=.35, height=2)),
        n("union", "union", inputs=["ball", "box"]),
        n("inter", "intersection", inputs=["ball", "box"]),
        n("cut", "difference", inputs=["union", "tube"]),
        n("empty", "difference", inputs=["ball", "ball"]),
        n("red", "material", dict(albedo=[.7, .2, .1])),
        n("one", "instance", dict(translation=[.2, 0, 0]), ["cut", "red"]),
        n("group", "group", inputs=["one"])], outputs=["group"]))


def test_native_matches_scalar_boundaries_and_normals(library):
    graph = scene()
    native = NativeQuery(graph, library)
    rng = np.random.default_rng(70)
    o = rng.uniform(-2, 2, (1200, 3))
    d = rng.normal(size=(1200, 3))
    o = np.vstack((o, [[0, 2, 0], [0, 0, 0], [.35, 2, 0], [2, 0, 0], [.9, 0, 0]]))
    d = np.vstack((d, [[0, -1, 0], [1, 0, 0], [0, -1, 0], [-1, 0, 0], [0, 1, 0]]))
    for key in ("ball", "box", "tube", "union", "inter", "cut", "empty"):
        for nearest in (False, True):
            t, normals = native.query(key, o, d, nearest=nearest)
            ref_t, ref_n = [], []
            for origin, direction in zip(o.tolist(), d.tolist()):
                edges = graph.nodes[key].artifact.boundaries(origin, direction)
                if nearest:
                    hit = min(edges, key=lambda e: abs(e.t), default=None)
                else:
                    hit = next((e for e in edges if e.t > 1e-6), None)
                ref_t.append(hit.t if hit else np.inf)
                ref_n.append(hit.normal if hit else (0, 0, 0))
            np.testing.assert_allclose(t, ref_t, rtol=1e-10, atol=1e-10, err_msg=key)
            np.testing.assert_allclose(normals, ref_n, rtol=1e-9, atol=1e-9, err_msg=key)


def test_native_scene_and_render_match_reference(library):
    graph = scene()
    camera = fit_camera(graph, 40, 30)
    reference = GraphScene(graph, camera)
    native = GraphScene(graph, camera, native_library=library)
    o, d = primary_rays(camera)
    a, ai = reference.intersect(o, d)
    b, bi = native.intersect(o, d)
    np.testing.assert_array_equal(ai, bi)
    np.testing.assert_allclose(a, b, rtol=1e-12, atol=1e-12)
    np.testing.assert_allclose(preview(reference), preview(native), rtol=1e-9, atol=1e-9)
    small = fit_camera(graph, 12, 9)
    np.testing.assert_allclose(render(GraphScene(graph, small), spp=2, seed=11, pixel_centres=True),
                               render(GraphScene(graph, small, native_library=library),
                                      spp=2, seed=11, pixel_centres=True), rtol=1e-8, atol=1e-8)


def test_invalid_native_input_fails_without_silent_fallback(library):
    q = NativeQuery(scene(), library)
    with pytest.raises(NativeQueryError):
        q.query("red", [[0, 0, 0]], [[1, 0, 0]])
    with pytest.raises(NativeQueryError):
        q.query("ball", [[0, 0, 0]], [[0, 0, 0]])
    with pytest.raises(NativeQueryError):
        q.query("ball", [[0, 0, 0]], [[float("nan"), 0, 0]])
    with pytest.raises(NativeQueryError):
        q.query("ball", [[1e60, 0, 0]], [[1, 0, 0]])


def test_build_refuses_to_overwrite_without_force(library, tmp_path):
    dest = tmp_path / library.name
    dest.write_bytes(b"existing")
    with pytest.raises(FileExistsError):
        build(dest)
    assert dest.read_bytes() == b"existing"


@pytest.mark.parametrize("scale", [1e-6, 1., 1e6])
def test_native_multiscale_csg(library, scale):
    def n(id, kind, params=None, inputs=()):
        return dict(id=id, kind=kind, params=params or {}, inputs=list(inputs))
    graph = compile_graph(dict(version=1, nodes=[
        n("s", "sphere", dict(center=[0, 0, 0], radius=scale)),
        n("b", "box", dict(center=[0, 0, 0], size=[1.6 * scale] * 3)),
        n("c", "cylinder", dict(center=[0, 0, 0], radius=.4 * scale, height=3 * scale)),
        n("u", "union", inputs=["s", "b"]),
        n("d", "difference", inputs=["u", "c"]),
        n("i", "intersection", inputs=["s", "b"])], outputs=["d", "i"]))
    query = NativeQuery(graph, library)
    rng = np.random.default_rng(31)
    o = rng.uniform(-2, 2, (500, 3)) * scale
    d = rng.normal(size=(500, 3))
    for key in ("s", "b", "c", "u", "d", "i"):
        t, normal = query.query(key, o, d)
        ref = [graph.nodes[key].artifact.hit(x, y) for x, y in zip(o.tolist(), d.tolist())]
        expected = np.asarray([e.t if e else np.inf for e in ref])
        expected_n = np.asarray([e.normal if e else (0, 0, 0) for e in ref])
        np.testing.assert_allclose(t, expected, rtol=1e-10, atol=scale * 1e-10)
        np.testing.assert_allclose(normal, expected_n, rtol=1e-9, atol=1e-9)


def test_native_benchmark_gate(library):
    from forge.measure_native import measure
    report = measure((ROOT / "examples/semantic-scene.json").read_text(), library, 24, 18, 1)
    assert report["passed"] and report["hit_id_mismatches"] == 0
    assert report["max_linear_preview_error"] < 1e-8


def test_empty_scene_cannot_win_by_matching_empty_pixels(library):
    from forge.measure_native import measure
    doc = {"version": 1, "nodes": [
        {"id": "s", "kind": "sphere", "params": {"center": [0, 0, 0], "radius": 1}, "inputs": []},
        {"id": "empty", "kind": "difference", "params": {}, "inputs": ["s", "s"]},
        {"id": "mat", "kind": "material", "params": {"albedo": [.5, .5, .5]}, "inputs": []},
        {"id": "instance", "kind": "instance", "params": {"translation": [0, 0, 0]},
         "inputs": ["empty", "mat"]}], "outputs": ["instance"]}
    report = measure(json.dumps(doc), library, 20, 16, 1)
    assert report["visible_pixels"] == 0
    assert not report["passed"] and not report["gates"]["has_visible_geometry"]
