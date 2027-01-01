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


def _make_video(path, fps=240, seconds=1.6, e=0.7, h0=0.9, diameter=0.065, px_per_m=300, W=200, H=360):
    t = np.arange(0, seconds, 1 / fps)
    r = diameter / 2
    y = bouncing_sphere_height(t, h0, r, e, 9.81)          # centre height above the floor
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
