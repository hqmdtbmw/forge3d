"""The capture scorer's plumbing, checked on a generated video.

This is a test of the code path only (tracking, scale, bounce split, fitting,
prediction). It is NOT evidence about FORGE and no claim is made from it: the
evidence is a real captured video run through the same command."""

import shutil
import subprocess

import numpy as np
import pytest

from forge.capture.drop import analyse, read_frames, reality_score, track
from forge.reference.drop import bouncing_sphere_height

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg not installed")


def _make_video(path, fps=240, seconds=1.6, e=0.7, h0=0.9, diameter=0.065, px_per_m=300, W=200, H=360, hold=0.0):
    t = np.arange(0, seconds, 1 / fps)
    r = diameter / 2
    y = bouncing_sphere_height(t, h0, r, e, 9.81)          # centre height above the floor
    if hold:                                               # held still at the top before release
        y = np.concatenate([np.full(int(round(hold * fps)), h0), y])
    rng = np.random.default_rng(0)
    bg = (rng.random((H, W)) * 30 + 100).astype(np.uint8)
    yy, xx = np.mgrid[0:H, 0:W]
    frames = []
    for yc in y:
        f = bg.copy()
        cy = H - 10 - yc * px_per_m
        f[(xx - W / 2) ** 2 + (yy - cy) ** 2 <= (r * px_per_m) ** 2] = 235
        frames.append(f)
    enc = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "gray", "-s", f"{W}x{H}",
                            "-r", str(fps), "-i", "-", "-c:v", "libx264", "-crf", "12", "-pix_fmt", "yuv420p",
                            str(path)], stdin=subprocess.PIPE)
    enc.stdin.write(np.array(frames).tobytes())
    enc.stdin.close()
    assert enc.wait() == 0


def test_scorer_recovers_gravity_restitution_and_predicts_the_bounces(tmp_path):
    v = tmp_path / "drop.mp4"
    _make_video(v)
    frames, info = read_frames(v, scale_to=360)
    rep = analyse(track(frames), info["fps"], 0.065)
    assert rep["capture_check"]["within_5_percent"], rep["capture_check"]
    assert abs(rep["restitution_from_first_bounce"] - 0.7) < 0.05
    assert rep["bounces_seen"] >= 2
    assert rep["prediction"]["rmse_m"] < 0.01
    rs = reality_score(rep, 0.0325)
    assert rs["score"] > 50


def test_wrong_frame_rate_is_rejected_not_scored(tmp_path):
    v = tmp_path / "drop.mp4"
    _make_video(v)
    frames, info = read_frames(v, scale_to=360)
    rep = analyse(track(frames), 30.0, 0.065)          # a slow-motion file read at playback speed
    assert not rep["capture_check"]["within_5_percent"]


def test_rejected_capture_is_not_scored(tmp_path):
    v = tmp_path / "drop.mp4"
    _make_video(v)
    frames, info = read_frames(v, scale_to=360)
    rep = analyse(track(frames), 30.0, 0.065)
    rs = reality_score(rep, 0.0325)
    assert rs["score"] is None and not rs["passed"] and "rejected" in rs


def test_cli_rejected_capture_json_has_no_score(tmp_path):
    import json
    from forge.capture.drop import main
    v = tmp_path / "drop.mp4"
    _make_video(v)
    out = tmp_path / "r.json"
    assert main([str(v), "--diameter", "0.065", "--fps", "30", "--json", str(out)]) == 1
    rep = json.loads(out.read_text())
    assert rep["verdict"] == "rejected" and rep["reality_score"]["score"] is None
    assert "prediction" not in rep


def test_a_held_ball_before_release_does_not_spoil_gravity(tmp_path):
    v = tmp_path / "drop.mp4"
    _make_video(v, hold=0.5)
    frames, info = read_frames(v, scale_to=360)
    rep = analyse(track(frames), info["fps"], 0.065)
    assert rep["capture_check"]["within_5_percent"], rep["capture_check"]
    assert abs(rep["capture_check"]["g_measured"] - 9.81) < 0.3


def test_predicted_bounces_keep_their_order_at_240_fps():
    from forge.capture.drop import predicted_impacts
    import math
    h0, e, g = 0.9 - 0.0325, 0.7, 9.81
    pb = predicted_impacts(h0, 0.0, e, 1.6)
    v = math.sqrt(2 * g * h0)
    t1 = v / g
    assert abs(pb[0] - t1) < 1e-12
    assert abs(pb[1] - (t1 + 2 * e * v / g)) < 1e-12
    assert abs(pb[2] - (t1 + 2 * e * v / g + 2 * e * e * v / g)) < 1e-12


def test_bounce_times_match_on_an_exact_trajectory(tmp_path):
    v = tmp_path / "drop.mp4"
    _make_video(v)
    frames, info = read_frames(v, scale_to=360)
    rep = analyse(track(frames), info["fps"], 0.065)
    errs = rep["prediction"]["bounce_time_errors_s"]
    assert len(errs) >= 2 and max(abs(x) for x in errs) < 0.02, errs
