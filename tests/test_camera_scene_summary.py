import json
from pathlib import Path
import pytest

from forge.summarize_camera_scene import summarize


def test_committed_repeat_summary_preserves_both_runs():
    root=Path(__file__).resolve().parents[1]/"benchmarks/results/camera-scene"
    result=summarize([root/"scifi-helmet.json",root/"scifi-helmet-repeat.json"])
    expected=json.loads((root/"repeat-summary.json").read_bytes())
    assert result==expected and result["runs_per_cohort"]==40
    assert not result["prepared_host_1s_gate"]
    with pytest.raises(ValueError,match="duplicate"):
        summarize([root/"scifi-helmet.json",root/"scifi-helmet.json"])
