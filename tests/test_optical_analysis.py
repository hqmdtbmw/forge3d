"""Optical analyzer tests use synthetic frames, never physical proof."""
import json
import shutil
import subprocess
import pytest

pytest.importorskip("PIL")
from PIL import Image
from forge.optical_analysis import analyze_frames, analyze, _rectify


def fixture():
    target=Image.new("RGB",(32,24),(70,120,190))
    config={"protocol":"forge.optical-calibration/1","screen_size":[64,40],
            "screen_corners":[[0,0],[63,0],[63,39],[0,39]],
            "scene_rect":[1,1,32,24],"settle_window_ns":100_000_000,
            "max_frame_gap_ns":11_000_000,"exposure_ns":1_000_000}
    trigger={"protocol":"forge.optical-trigger/1","run_id":"synthetic-unit-only",
             "clock_id":"unit-clock","trigger_ns":1_030_000_000,"sync_uncertainty_ns":100_000}
    times=[1_000_000_000+i*10_000_000 for i in range(21)]
    frames=[]
    for i in range(len(times)):
        im=Image.new("RGB",(64,40),(0,0,0))
        if i in (4,5,6) or i>=8:im.paste(target,(1,1))
        im.putpixel((60,1),(i,10,20))
        frames.append(im)
    return target,config,trigger,times,frames


def test_candidate_optical_timing_tracks_first_and_final_stable_window():
    target,c,t,times,frames=fixture()
    r=analyze_frames(frames,times,target,c,t,(64,40))
    assert r["first_ns"]==times[4]
    assert r["settled_ns"]==times[18]
    assert r["uncertainty_ns"]==11_100_000
    assert r["first_image"].size==(64,40)
    assert r["first_image"].getpixel((60,1))!=r["settled_image"].getpixel((60,1))


def test_reject_replay_gaps_and_upsampling():
    target,c,t,times,frames=fixture()
    frames[0]=frames[4].copy()
    with pytest.raises(ValueError,match="before the trigger"):analyze_frames(frames,times,target,c,t,(64,40))
    target,c,t,times,frames=fixture()
    times[5]+=5_000_000
    with pytest.raises(ValueError,match="continuous"):analyze_frames(frames,times,target,c,t,(64,40))
    with pytest.raises(ValueError,match="undersamples"):
        _rectify([[0,0],[30,0],[30,20],[0,20]],[64,40],(64,40))
    target,c,t,times,frames=fixture()
    with pytest.raises(ValueError,match="fewer frames"):analyze_frames(frames[:-1],times,target,c,t,(64,40))


def test_ffmpeg_local_decode_outputs_unattested_evidence(tmp_path):
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        pytest.skip("ffmpeg/ffprobe unavailable")
    target,c,t,times,frames=fixture()
    video=tmp_path/"synthetic.mkv"
    subprocess.run(["ffmpeg","-v","error","-f","rawvideo","-pix_fmt","rgb24","-s","64x40",
                    "-r","100","-i","pipe:0","-c:v","ffv1","-pix_fmt","bgr0",str(video)],
                   input=b"".join(im.tobytes() for im in frames),check=True)
    target.save(tmp_path/"target.png")
    (tmp_path/"cal.json").write_text(json.dumps(c))
    (tmp_path/"trigger.json").write_text(json.dumps(t))
    (tmp_path/"times.csv").write_text("frame_index,exposure_end_ns\n"+
        "".join(f"{i},{ts}\n" for i,ts in enumerate(times)))
    out=analyze(video,tmp_path/"times.csv",tmp_path/"cal.json",tmp_path/"trigger.json",
                tmp_path/"target.png",tmp_path/"out")
    report=json.loads((out/"analysis.json").read_text())
    assert report["physical_verified"] is False
    assert report["first_ns"]==times[4] and report["settled_ns"]==times[18]
    assert (out/"first.png").is_file() and (out/"settled.png").is_file()
    with pytest.raises(FileExistsError):
        analyze(video,tmp_path/"times.csv",tmp_path/"cal.json",tmp_path/"trigger.json",
                tmp_path/"target.png",out)
