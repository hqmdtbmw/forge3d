"""Score FORGE against a real ball-drop video.

    python -m forge.capture.drop drop.mov --diameter 0.065 [--fps 240] --json out.json

From the footage alone:
1. Find the ball in every frame (difference from the median background frame,
   largest moving blob, centroid and size).
2. Set the scale from the ball's known diameter (metres per pixel) and the time
   from the video's own frame rate (or --fps for slow-motion files whose
   container reports playback speed instead of capture speed).
3. Find the floor: the lowest the ball's centre gets is one radius above it.
4. Split the track at the bounces and fit a parabola to each flight.

Then FORGE predicts, and is scored:
- Capture check: gravity measured from the first fall must come out near
  9.81 m/s^2. If it doesn't, the scale or the frame rate is wrong and the
  capture is rejected rather than scored.
- FORGE is given only the release (height, time) and the restitution measured
  at the first bounce. It predicts every later bounce with its exact contact
  solver, with g fixed at 9.81. The Reality Score compares that prediction
  with the camera's track, frame by frame, from the first bounce on.

Nothing here is tuned to the footage beyond the one restitution value.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np

G = 9.81


def probe(path: Path) -> dict:
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=width,height,r_frame_rate:stream_tags=rotate:stream_side_data=rotation",
                          "-of", "json", str(path)], capture_output=True, text=True, check=True)
    s = json.loads(out.stdout)["streams"][0]
    num, den = s["r_frame_rate"].split("/")
    rot = s.get("tags", {}).get("rotate")
    for sd in s.get("side_data_list", []):
        if "rotation" in sd:
            rot = sd["rotation"]
    w, h = int(s["width"]), int(s["height"])
    if rot is not None and int(float(rot)) % 180 != 0:   # phones store portrait video rotated; ffmpeg un-rotates it
        w, h = h, w
    return {"width": w, "height": h, "fps": float(num) / float(den), "rotation": rot}


def read_frames(path: Path, scale_to: int = 480):
    """Grey frames, downscaled so the longer side is `scale_to` pixels (the ball's
    measured size sets the scale, so downscaling loses no calibration)."""
    info = probe(path)
    w, h = info["width"], info["height"]
    k = min(1.0, scale_to / max(w, h))
    W, H = int(round(w * k / 2) * 2), int(round(h * k / 2) * 2)
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-vf", f"scale={W}:{H}", "-f", "rawvideo",
                          "-pix_fmt", "gray", "-"], capture_output=True, check=True).stdout
    frames = np.frombuffer(raw, dtype=np.uint8).reshape(-1, H, W).astype(np.float32)
    return frames, info


def _largest_blob(mask: np.ndarray):
    """Largest 4-connected component (numpy-only flood fill on the row runs)."""
    ys, xs = np.nonzero(mask)
    if len(ys) == 0:
        return None
    H, W = mask.shape
    lab = -np.ones(mask.shape, dtype=np.int64)
    best, best_n = None, 0
    for y0, x0 in zip(ys, xs):
        if lab[y0, x0] >= 0:
            continue
        stack = [(y0, x0)]
        lab[y0, x0] = y0 * W + x0
        pts = []
        while stack:
            y, x = stack.pop()
            pts.append((y, x))
            for yy, xx in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
                if 0 <= yy < H and 0 <= xx < W and mask[yy, xx] and lab[yy, xx] < 0:
                    lab[yy, xx] = y0 * W + x0
                    stack.append((yy, xx))
        if len(pts) > best_n:
            best, best_n = pts, len(pts)
    return np.array(best)


def track(frames: np.ndarray, thresh: float = 25.0, min_area: int = 12):
    """Ball centre (x, y in pixels, y down) and radius per frame; NaN where not found."""
    bg = np.median(frames, axis=0)
    out = np.full((len(frames), 3), np.nan)
    for i, f in enumerate(frames):
        mask = np.abs(f - bg) > thresh
        blob = _largest_blob(mask)
        if blob is None or len(blob) < min_area:
            continue
        ys, xs = blob[:, 0], blob[:, 1]
        out[i] = [xs.mean(), ys.mean(), 0.25 * ((xs.max() - xs.min() + 1) + (ys.max() - ys.min() + 1))]
    return out


def _segments(y_up: np.ndarray, t: np.ndarray, floor_tol: float):
    """Split a height track into flights at the bounces (local minima near the floor)."""
    near = y_up < floor_tol
    cuts = []
    i = 0
    while i < len(y_up):
        if near[i]:
            j = i
            while j + 1 < len(y_up) and near[j + 1]:
                j += 1
            cuts.append(int(i + np.argmin(y_up[i:j + 1])))
            i = j + 1
        else:
            i += 1
    return cuts


def analyse(trk: np.ndarray, fps: float, diameter: float) -> dict:
    ok = ~np.isnan(trk[:, 0])
    if ok.sum() < 20:
        raise ValueError("the ball was found in fewer than 20 frames")
    t_all = np.arange(len(trk)) / fps
    r_px = float(np.nanmedian(trk[ok, 2]))
    m_per_px = diameter / (2 * r_px)
    t, x, y = t_all[ok], trk[ok, 0], trk[ok, 1]
    y_up = (y.max() - y) * m_per_px          # height of the centre above its lowest point, metres
    # release: the last frame the ball is still at the top before it starts falling. Footage
    # usually shows it held still first, and a hold inside the fall fit would wreck gravity.
    top0 = int(np.argmax(y_up[: max(5, len(y_up) // 2)]))
    peak = y_up[top0]
    bounces = _segments(y_up[top0:], t[top0:], floor_tol=0.02 * (peak + 1e-9) + 0.5 * m_per_px)
    bounces = [top0 + b for b in bounces]
    if len(bounces) < 2:
        raise ValueError("need the ball to bounce at least twice in view")
    hold_tol = max(1.5 * m_per_px, 0.003)
    at_top = np.nonzero(y_up[top0:bounces[0]] >= peak - hold_tol)[0]
    top = top0 + int(at_top[-1])
    if bounces[0] - top < 6:
        raise ValueError("too few frames of the first fall after the release")
    # capture check: gravity from the first fall
    s = slice(top, bounces[0])
    tt, yy = t[s] - t[top], y_up[s]
    c = np.polyfit(tt, yy, 2)
    g_meas = -2 * c[0]
    # restitution from the first bounce: impact speed from the first fall's fit, rebound speed
    # from a fit of the first rebound flight
    v_in = abs(np.polyval(np.polyder(c), t[bounces[0]] - t[top]))
    s2 = slice(bounces[0], bounces[1] + 1)
    c2 = np.polyfit(t[s2] - t[bounces[0]], y_up[s2], 2)
    v_out = abs(np.polyval(np.polyder(c2), 0.0))
    e = float(np.clip(v_out / v_in, 0, 0.999))
    # FORGE predicts from the release with g = 9.81 and this e, using its exact contact solver
    from ..physics.contact import Body, simulate_event_driven
    h0 = float(np.polyval(c, 0.0))                # fitted release height above the contact height
    v0 = float(np.polyval(np.polyder(c), 0.0))
    r = diameter / 2
    dur = float(t[-1] - t[top])
    pred = simulate_event_driven([Body((0.0, r + h0, 0.0), r, (0.0, v0, 0.0), e)], dur, rate_hz=fps, g=G)
    tp = pred[:, 0]
    yp = pred[:, 2] - r
    meas_t = t[top:] - t[top]
    meas_y = y_up[top:]
    from_bounce = meas_t >= (t[bounces[0]] - t[top])
    y_pred = np.interp(meas_t, tp, yp)
    err = y_pred[from_bounce] - meas_y[from_bounce]
    # bounce times: measured vs predicted. The predicted impacts are exact events (closed form
    # for one ball on a floor), so none is lost between video samples and the k-th predicted
    # impact is always paired with the k-th measured one.
    pb = predicted_impacts(h0, v0, e, dur)
    mb = [t[b] - t[top] for b in bounces]
    n = min(len(pb), len(mb))
    return {
        "frames": int(len(trk)), "frames_with_ball": int(ok.sum()), "fps": fps,
        "ball_radius_px": round(r_px, 2), "metres_per_pixel": m_per_px,
        "release_height_m": round(h0, 4), "bounces_seen": len(bounces),
        "capture_check": {"g_measured": round(float(g_meas), 3), "g_expected": G,
                          "within_5_percent": bool(abs(g_meas / G - 1) <= 0.05)},
        "restitution_from_first_bounce": round(e, 4),
        "prediction": {"rmse_m": round(float(np.sqrt(np.mean(err ** 2))), 5),
                       "max_error_m": round(float(np.abs(err).max()), 5),
                       "bounce_time_errors_s": [round(float(a - b), 4) for a, b in zip(pb[:n], mb[:n])]},
        "measured_track": {"t": meas_t.round(5).tolist(), "y": meas_y.round(5).tolist()},
        "_pred": {"t": meas_t[from_bounce], "measured": meas_y[from_bounce], "predicted": y_pred[from_bounce]},
    }


def predicted_impacts(h0: float, v0: float, e: float, duration: float, g: float = G) -> list:
    """Impact times of one ball released at height h0 (contact point above the floor) with
    upward speed v0: the first fall, then flights of 2 e^k v / g."""
    v = np.sqrt(v0 * v0 + 2 * g * h0)
    t = (v0 + v) / g
    out = []
    while t <= duration and len(out) < 1000:
        out.append(float(t))
        v *= e
        if v < 1e-6:
            break
        t += 2 * v / g
    return out


def reality_score(rep: dict, radius: float) -> dict:
    """Reality Score trajectory axis: FORGE's prediction against the camera's track
    (both from the first bounce on), with the floor at 0. A capture that failed the
    gravity check is never scored."""
    if not rep["capture_check"]["within_5_percent"]:
        return {"score": None, "passed": False,
                "rejected": "capture check failed: gravity from the first fall is not within 5% of 9.81, "
                            "so the scale or the frame rate is wrong; nothing was scored"}
    from ..score.reality import score_trajectory
    tr = rep["_pred"]
    t, ym, yp = tr["t"], tr["measured"], tr["predicted"]
    z = np.zeros_like(t)
    meas = np.column_stack([t, z, ym + radius, z])
    pred = np.column_stack([t, z, yp + radius, z])
    ax = score_trajectory(pred, meas, [radius], radius, {"penetration_max": 1e-6}, plane_y=0.0)
    return {"score": round(100 * ax.score, 1), "metrics": {k: float(v) for k, v in ax.metrics.items()},
            "gates": ax.gates, "passed": ax.passed,
            "note": "trajectory axis only; the cost axis does not apply to footage"}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="forge.capture.drop", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video", type=Path)
    ap.add_argument("--diameter", type=float, required=True, help="ball diameter in metres")
    ap.add_argument("--fps", type=float, help="capture frame rate if the file reports playback speed")
    ap.add_argument("--json", type=Path)
    a = ap.parse_args(argv)
    if not shutil.which("ffmpeg"):
        print("ffmpeg is needed to read the video", file=sys.stderr)
        return 2
    frames, info = read_frames(a.video)
    fps = a.fps or info["fps"]
    rep = analyse(track(frames), fps, a.diameter)
    rep["reality_score"] = reality_score(rep, a.diameter / 2)
    rep["verdict"] = "scored" if rep["reality_score"]["score"] is not None else "rejected"
    rep.pop("_pred")
    rep["source"] = {"file": a.video.name, **info, "fps_used": fps}
    cc = rep["capture_check"]
    print(f"{rep['frames_with_ball']}/{rep['frames']} frames with the ball at {fps:g} fps; "
          f"scale {rep['metres_per_pixel'] * 1000:.2f} mm per pixel")
    print(f"capture check: gravity from the first fall {cc['g_measured']} m/s^2 "
          f"({'OK' if cc['within_5_percent'] else 'REJECTED: scale or frame rate is off'})")
    p = rep["prediction"]
    if cc["within_5_percent"]:
        print(f"FORGE prediction from the first bounce on (g fixed 9.81, restitution "
              f"{rep['restitution_from_first_bounce']}): RMSE {p['rmse_m'] * 100:.2f} cm, "
              f"worst {p['max_error_m'] * 100:.2f} cm, bounce-time errors {p['bounce_time_errors_s']} s")
    else:
        rep.pop("prediction")                      # a rejected capture carries no prediction result
    rs = rep["reality_score"]
    if rs["score"] is None:
        print("Reality Score: NOT SCORED (capture rejected)")
    else:
        print(f"Reality Score (trajectory): {rs['score']} {'PASS' if rs['passed'] else 'FAIL'}")
    if a.json:
        a.json.write_text(json.dumps(rep, indent=2))
    return 0 if cc["within_5_percent"] else 1


if __name__ == "__main__":
    sys.exit(main())
