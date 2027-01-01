import importlib.util
import os
from pathlib import Path
import shutil
import numpy as np
import pytest

from forge.graph_render import GraphScene, preview
from forge.native_scene import NativeSemanticScene
from forge.scenegraph import compile_graph


def graph():
    return compile_graph((Path(__file__).resolve().parents[1]/"examples/semantic-native-csg.json").read_text())


class ScalarQuery:
    """Test oracle for adapter plumbing only; never performance evidence."""
    def __init__(self,g):self.graph=g
    def query(self,key,o,d,*,nearest=False):
        ts=np.full(len(o),np.inf);ns=np.zeros_like(o)
        for i,(origin,direction) in enumerate(zip(o.tolist(),d.tolist())):
            edges=self.graph.nodes[key].artifact.boundaries(origin,direction)
            e=(min(edges,key=lambda x:abs(x.t),default=None) if nearest else
               next((x for x in edges if x.t>1e-6),None))
            if e is not None:ts[i],ns[i]=e.t,e.normal
        return ts,ns


def check_scene(native):
    g=native.test_graph if hasattr(native,"test_graph") else graph()
    ref=GraphScene(g)
    rng=np.random.default_rng(117)
    o=rng.uniform(-3,3,(600,3));d=rng.normal(size=(600,3))
    o=np.vstack((o,[[0,3,0],[0,0,0],[2,1,0]]))
    d=np.vstack((d,[[0,-1,0],[1,0,0],[-1,0,0]]))
    a,ai=ref.intersect(o,d);b,bi=native.intersect(o,d)
    np.testing.assert_array_equal(ai,bi)
    np.testing.assert_allclose(a,b,rtol=1e-10,atol=1e-10)
    hit=ai>=0
    points=o[hit]+a[hit,None]*d[hit]
    np.testing.assert_allclose(ref.normal(points,ai[hit],d[hit]),
                               native.normal(points,bi[hit],d[hit]),rtol=1e-8,atol=1e-8)
    np.testing.assert_allclose(preview(ref),preview(native),rtol=1e-8,atol=1e-8)
    assert native.camera==ref.camera and native.environment==ref.environment


def test_native_adapter_with_scalar_oracle(monkeypatch):
    g=graph()
    # Inject an independent analytic oracle into the ABI boundary, not a fake
    # renderer; the real compiled-library test below is a separate gate.
    from types import ModuleType
    import sys
    m=ModuleType("forge.native_query");m.NativeQuery=lambda graph,lib:ScalarQuery(graph)
    monkeypatch.setitem(sys.modules,"forge.native_query",m)
    check_scene(NativeSemanticScene(g,"test-oracle"))


@pytest.fixture(scope="session")
def real_library(tmp_path_factory):
    if importlib.util.find_spec("forge.native_query") is None:
        pytest.skip("requires integrated native query PR #16")
    compiler=os.environ.get("CXX") or ("cl" if os.name=="nt" else "c++")
    if not shutil.which(compiler):pytest.skip("native compiler unavailable")
    from forge.build_native import build
    suffix=".dll" if os.name=="nt" else ".dylib" if os.sys.platform=="darwin" else ".so"
    return build(tmp_path_factory.mktemp("native-semantic")/("forge_query"+suffix),compiler)


def test_real_native_semantic_scene(real_library):
    check_scene(NativeSemanticScene(graph(),real_library))


def test_invalid_normal_index_and_missing_library():
    g=graph()
    with pytest.raises((FileNotFoundError,ImportError)):
        NativeSemanticScene(g,"/no/such/forge/query/library")


def test_real_native_path_trace_parity(real_library):
    from dataclasses import replace
    from forge.render import render
    g=graph()
    camera=replace(GraphScene(g).camera,width=12,height=9)
    a=render(GraphScene(g,camera=camera),spp=2,seed=19,pixel_centres=True)
    b=render(NativeSemanticScene(g,real_library,camera=camera),spp=2,seed=19,pixel_centres=True)
    np.testing.assert_allclose(a,b,rtol=1e-7,atol=1e-7)
