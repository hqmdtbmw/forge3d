"""Aligned-image metric and real Blender loop regression, not realism proof."""
import json
from pathlib import Path

import numpy as np
import pytest

Image=pytest.importorskip("PIL.Image")

from forge.blender_adapter import apply_actions
from forge.reference_verifier import compare, repair_loop, thresholds
from forge.scenegraph import compile_graph

ROOT=Path(__file__).resolve().parents[1]


def test_metrics_reject_mismatch_and_missing_mask(tmp_path):
    a=np.zeros((16,16,4),dtype=np.uint8);a[3:13,3:13]=[200,80,20,255]
    b=a.copy();b[3:13,3:13]=[20,80,200,255]
    Image.fromarray(a).save(tmp_path/"a.png");Image.fromarray(b).save(tmp_path/"b.png")
    same=compare(tmp_path/"a.png",tmp_path/"a.png",limits={"min_iou":1})
    assert same["passed"] and same["metrics"]["linear_rmse"]==0
    bad=compare(tmp_path/"b.png",tmp_path/"a.png")
    assert not bad["passed"] and bad["metrics"]["alpha_iou"]==1
    Image.fromarray(a[:12]).save(tmp_path/"small.png")
    with pytest.raises(ValueError,match="resolution"):
        compare(tmp_path/"small.png",tmp_path/"a.png")
    Image.fromarray(a[:,:,:3]).save(tmp_path/"opaque.png")
    assert not compare(tmp_path/"opaque.png",tmp_path/"opaque.png",limits={"min_iou":.9})["passed"]
    with pytest.raises(ValueError):thresholds({"min_iou":float("nan")})


def test_real_render_reference_repair_loop(actual_blender,tmp_path):
    from forge.blender_adapter import execute
    blender=actual_blender
    g=compile_graph((ROOT/"examples/semantic-scene.json").read_text())
    execute(g,tmp_path/"reference",blender=blender,width=64,height=48,samples=4,artifacts=("png",))
    changed=apply_actions(g,{"protocol":"forge.blender-edit/1","source_hash":g.source_hash,
        "actions":[{"op":"solid.set","id":"ball","params":{"radius":.03}}]}).graph
    patches=[{"op":"set","node":"ball","path":["params","radius"],"value":.012}]
    result=repair_loop(changed,tmp_path/"reference/render.png",tmp_path/"loop",blender=blender,
        samples=4,candidates=[{"source_hash":changed.source_hash,"patches":patches}],
        limits={"max_rmse":0,"min_ssim":1,"max_delta_e":0})
    assert len(result["runs"])==2 and not result["runs"][0]["passed"]
    assert result["runs"][1]["passed"] and result["selected"]==1
    assert result["physical_proof"] is False


@pytest.fixture
def actual_blender():
    import shutil
    exe=shutil.which("blender")
    if not exe:pytest.skip("Blender executable not installed")
    return exe
