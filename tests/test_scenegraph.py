import copy
import json
import random
import subprocess
import sys
from pathlib import Path

import pytest

from forge.crr import compile_recipe, combine_solids
from forge.scenegraph import GroupArtifact, InstanceArtifact, compile_graph

ROOT = Path(__file__).resolve().parents[1]


def scene():
    return json.loads((ROOT / "examples/semantic-scene.json").read_text())


def edit(doc, key, field, value):
    next(n for n in doc["nodes"] if n["id"] == key)["params"][field] = value


def node(id, kind, inputs=(), **params):
    return dict(id=id, kind=kind, inputs=list(inputs), params=params)


def test_executable_graph_and_lowering():
    g = compile_graph(scene())
    group = g.nodes["assembly"].artifact
    assert isinstance(group, GroupArtifact)
    plate = g.nodes["plate.instance"].artifact
    assert isinstance(plate, InstanceArtifact)
    assert plate.hit((0, 1, 0), (0, -1, 0)) is None
    assert plate.hit((.03, 1, 0), (0, -1, 0)).t == pytest.approx(.99)
    # The graph's executable CSG and serialized CRR agree for varied rays.
    solid = compile_recipe(json.dumps(g.as_crr("plate.drilled")))
    rng = random.Random(42)
    for _ in range(100):
        o = (rng.uniform(-.1, .1), 1, rng.uniform(-.1, .1))
        d = (rng.uniform(-.1, .1), -1, rng.uniform(-.1, .1))
        assert g.nodes["plate.drilled"].artifact.boundaries(o, d) == solid.boundaries(o, d)
    ball = g.nodes["ball.instance"].artifact
    assert ball.hit((.1, 1, 0), (0, -1, 0)).t == pytest.approx(.988)
    assert ball.hit((0, 1, 0), (0, -1, 0)) is None


def test_incremental_geometry_matches_clean_rebuild():
    a = compile_graph(scene())
    doc = scene()
    edit(doc, "plate.bore", "radius", .012)
    b = compile_graph(doc, a)
    full = compile_graph(doc)
    assert b.source_hash == full.source_hash
    assert set(b.rebuilt) == {"plate.bore", "plate.drilled", "plate.instance", "assembly"}
    assert set(b.reused) == set(a.nodes) - set(b.rebuilt)
    assert b.nodes["ball"].artifact is a.nodes["ball"].artifact
    assert b.nodes["plate.drilled"].artifact is not a.nodes["plate.drilled"].artifact
    for k in b.nodes:
        assert b.nodes[k].content_hash == full.nodes[k].content_hash
    for x in (-.03, -.011, 0, .011, .03):
        ray = ((x, 1, 0), (0, -1, 0))
        assert b.nodes["plate.instance"].artifact.hit(*ray) == full.nodes["plate.instance"].artifact.hit(*ray)
    assert a.nodes["plate.instance"].artifact.hit((.011, 1, 0), (0, -1, 0)) is not None
    assert b.nodes["plate.instance"].artifact.hit((.011, 1, 0), (0, -1, 0)) is None


def test_material_only_invalidates_dependents():
    a = compile_graph(scene())
    doc = scene()
    edit(doc, "steel", "albedo", [.1, .2, .3])
    b = compile_graph(doc, a)
    assert set(b.rebuilt) == {"steel", "plate.instance", "assembly"}
    assert b.nodes["plate.drilled"].artifact is a.nodes["plate.drilled"].artifact
    assert b.nodes["plate.instance"].artifact.material.albedo == (.1, .2, .3)
    assert a.nodes["plate.instance"].artifact.material.albedo == (.4, .45, .5)


def test_reordering_and_mutation_cannot_poison_cache():
    doc = scene()
    a = compile_graph(doc)
    doc["nodes"].reverse()
    b = compile_graph(doc, a)
    assert not b.rebuilt and b.source_hash == a.source_hash
    assert b.nodes["ball"] is a.nodes["ball"]
    s = b.nodes["ball"].spec()
    s["params"]["radius"] = 999
    assert b.nodes["ball"].spec()["params"]["radius"] == .012
    doc["nodes"].clear()
    assert a.nodes["ball"].spec()["params"]["radius"] == .012
    with pytest.raises(TypeError):
        a.nodes["ball"] = a.nodes["ball"]


def test_removed_and_atomic_failure():
    a = compile_graph(scene())
    doc = scene()
    doc["nodes"] = [n for n in doc["nodes"] if n["id"] != "ball.instance"]
    next(n for n in doc["nodes"] if n["id"] == "assembly")["inputs"] = ["plate.instance"]
    b = compile_graph(doc, a)
    assert b.removed == ("ball.instance",)
    assert set(b.rebuilt) == {"assembly"}
    bad = copy.deepcopy(doc)
    next(n for n in bad["nodes"] if n["id"] == "assembly")["inputs"] = ["absent"]
    with pytest.raises(ValueError, match="missing input"):
        compile_graph(bad, a)
    assert a.nodes["assembly"].artifact.children[1].id == "ball.instance"


def test_cycles_types_and_duplicate_ids():
    with pytest.raises(ValueError, match="cycle"):
        compile_graph(dict(version=1, nodes=[node("a", "group", ["b"]),
                                              node("b", "group", ["a"])], outputs=["a"]))
    doc = scene()
    doc["nodes"].append(doc["nodes"][0])
    with pytest.raises(ValueError, match="duplicate semantic id"):
        compile_graph(doc)
    doc = scene()
    next(n for n in doc["nodes"] if n["id"] == "plate.instance")["inputs"].reverse()
    with pytest.raises(ValueError, match="geometry, material"):
        compile_graph(doc)
    with pytest.raises(ValueError, match="duplicate JSON field"):
        compile_graph('{"version":1,"version":1,"nodes":[],"outputs":[]}')


@pytest.mark.parametrize("value", [True, float("nan"), float("inf"), -1, 1.1])
def test_invalid_material(value):
    doc = scene()
    edit(doc, "steel", "albedo", [value, 0, 0])
    with pytest.raises(ValueError):
        compile_graph(json.dumps(doc))


def test_expansion_budget_and_backend_contract():
    nodes = [node("a", "sphere", center=[0, 0, 0], radius=1)]
    for i in range(20):
        last = nodes[-1]["id"]
        nodes.append(node(f"u{i}", "union", [last, last]))
    with pytest.raises(ValueError, match="expanded CSG"):
        compile_graph(dict(version=1, nodes=nodes, outputs=[nodes[-1]["id"]]))
    g = compile_graph(scene())
    with pytest.raises(ValueError, match="expansion"):
        g.as_crr("plate.drilled", max_expanded_nodes=2)
    with pytest.raises(ValueError):
        g.as_crr("assembly")
    ball = g.nodes["ball"].artifact
    assert combine_solids("union", ball, ball).boundaries((0, 1, 0), (0, -1, 0)) == ball.boundaries((0, 1, 0), (0, -1, 0))
    with pytest.raises(ValueError):
        combine_solids("xor", ball, ball)


def test_cli_and_multiple_incremental_edits():
    doc = scene()
    old = compile_graph(doc)
    rng = random.Random(27)
    for _ in range(20):
        edit(doc, "plate.bore", "radius", rng.uniform(.003, .014))
        edit(doc, "steel", "albedo", [rng.random() for _ in range(3)])
        new = compile_graph(doc, old)
        full = compile_graph(doc)
        assert new.source_hash == full.source_hash
        assert {k: v.content_hash for k, v in new.nodes.items()} == {k: v.content_hash for k, v in full.nodes.items()}
        old = new
    out = subprocess.check_output([sys.executable, "-m", "forge.scenegraph",
                                   "examples/semantic-scene-edit.json", "--previous",
                                   "examples/semantic-scene.json"], cwd=ROOT, text=True)
    report = json.loads(out)
    assert set(report["rebuilt"]) == {"plate.bore", "plate.drilled", "plate.instance", "assembly"}
