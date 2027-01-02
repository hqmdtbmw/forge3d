import shutil
import time
import numpy as np
import pytest
Image=pytest.importorskip("PIL.Image")

from forge.camera_scene_renderer import CameraSceneRenderer
from forge.proof_display import Session,summarize
from test_camera_pbr import world


def test_cycles_data_reuses_scene_not_frames_and_preserves_pixels(tmp_path):
    if not shutil.which("blender"):pytest.skip("Blender required")
    graph,j=world(tmp_path)
    with CameraSceneRenderer(graph,j.blobs,width=64,height=48,samples=2,persistent_data=False) as a, \
         CameraSceneRenderer(graph,j.blobs,width=64,height=48,samples=2,persistent_data=True) as b:
        previous=None
        for i in range(3):
            cam=graph.scene_settings()["camera"];cam["position"][0]-=.5+i*.5
            x=a.render_camera(cam,tmp_path/f"a-{i}",expected_source_hash=graph.source_hash)
            y=b.render_camera(cam,tmp_path/f"b-{i}",expected_source_hash=graph.source_hash)
            assert x["worker"]["persistent_data"] is False and y["worker"]["persistent_data"] is True
            assert y["cycles_persistent_data"] and y["frame_cache"]=="none"
            assert x["plan_hash"]==y["plan_hash"]
            with Image.open(tmp_path/f"a-{i}"/"canonical.png") as p,Image.open(tmp_path/f"b-{i}"/"canonical.png") as q:
                actual=np.asarray(q).copy()
                np.testing.assert_array_equal(np.asarray(p),actual)
            if previous is not None:assert np.any(previous!=actual)
            previous=actual


def test_capture_records_cycles_mode_and_rejects_mixed_summary(tmp_path):
    if not shutil.which("blender"):pytest.skip("Blender required")
    import json
    graph,j=world(tmp_path);revision=j.create(graph);cam=graph.scene_settings()["camera"];cam["position"][0]-=1
    mat=next(n.id for n in graph.nodes.values() if n.kind=="pbr_material")
    plan={"revision":revision,"width":64,"height":48,"samples":2,"camera_b":cam,
          "edit_patches":[{"op":"set","node":mat,"path":["params","roughness"],"value":.3}]}
    s=Session(j,plan,tmp_path/"runs",process_mode="camera-scene",cycles_persistent_data=True,command=["test"])
    try:
        s.open_renderer();folder,log=s.run("view","reuse",time.perf_counter_ns(),"test")
        assert log["cycles_persistent_data"] and summarize(tmp_path/"runs",plan)["cycles_persistent_data"]
        _,second=s.run("view","reuse",time.perf_counter_ns(),"test")
        path=folder/"run.json";data=json.loads(path.read_bytes());data["cycles_persistent_data"]=False
        path.write_text(json.dumps(data))
        with pytest.raises(ValueError,match="mixed renderer"):summarize(tmp_path/"runs",plan)
    finally:s.close()


def test_cycles_mode_requires_camera_scene(tmp_path):
    with pytest.raises(ValueError,match="requires camera-scene"):
        Session(None,{"revision":"0"*64,"width":32,"height":32,"samples":1,
            "view_a":[1,2,3],"view_b":[3,2,1],"edit_patches":[{}]},tmp_path/"unused",
            process_mode="fresh",cycles_persistent_data=True)


def test_repeat_summary_rejects_duplicate_and_keeps_failed_tail():
    import json
    from pathlib import Path
    from forge.summarize_cycles_data import summarize
    root=Path(__file__).resolve().parents[1]/"benchmarks/results/cycles-data"
    a=root/"scifi-helmet.json";b=root/"scifi-helmet-repeat.json"
    result=summarize([a,b])
    assert result==json.loads((root/"repeat-summary.json").read_bytes())
    assert result["runs_per_cohort"]==40 and not result["prepared_host_1s_gate"]
    with pytest.raises(ValueError,match="duplicate"):summarize([a,a])
