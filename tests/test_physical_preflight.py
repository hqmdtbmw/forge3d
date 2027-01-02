import importlib.util
from pathlib import Path
spec=importlib.util.spec_from_file_location("physical_preflight",Path(__file__).resolve().parents[1]/"tools/scan-physical-preflight.py")
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)

def test_no_hardware_fails_closed():
    p=m.inspect({},[],lambda _:None)
    assert p["physical_verified"] is False and p["timed_instant"]=="FAIL"
    assert "no V4L2 camera device detected" in p["blockers"]

def test_device_presence_is_not_a_pass():
    p=m.inspect({"DISPLAY":":0"},["/dev/video0"],lambda n:"/bin/"+n)
    assert p["display_session_detected"] and p["v4l2_candidates"]
    assert p["physical_verified"] is False and p["timed_instant"]=="FAIL"
