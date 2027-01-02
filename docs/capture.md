# Capture first: scoring FORGE against real footage

From Daniel's call on Jan 1 (23:20 WAT): claims about the real world are
measured against footage of the real world first. Synthetic scenes, closed-form
references and CPU timings are not proof.

**Status: no real capture has been scored yet.** Everything in this repo up to
now is not FORGE-proven.

## Ball drop (`python -m forge.capture.drop`)

```
python -m forge.capture.drop drop.mov --diameter 0.065 --json drop.json
```

What it does with the footage alone:

1. Finds the ball in every frame (difference from the median background frame,
   largest moving blob).
2. Sets the scale from the ball's known diameter and the time from the video's
   own frame rate. Use `--fps 240` when a slow-motion file reports its
   playback speed instead of its capture speed.
3. **Capture check:** gravity measured from the first fall must come out within
   5% of 9.81 m/s². If it doesn't, the scale or frame rate is wrong, and the
   capture is rejected instead of scored.
4. FORGE gets only the release and the restitution measured at the first
   bounce. With g fixed at 9.81, its exact contact solver predicts every later
   bounce, and the Reality Score (trajectory axis) compares that prediction with
   the camera's track frame by frame, from the first bounce on.

The tests run the scorer on a generated video to check the code works. That
is not evidence and no claim is made from it.

## How to film it (about 15 minutes, a phone is enough)

- **Ball drop:** phone held steady (a shelf or tripod), side-on to the drop,
  in slow motion (240 fps if the phone has it). Use a plain wall behind, a
  tape measure hanging vertically in the shot, and good even light. Drop the
  ball from about 1 m, let it bounce until it stops, and keep the whole drop
  in frame. Film two balls, one bouncy and one dead, and note each ball's
  diameter.
- **Still photos (next scorer):** the same balls on the floor outdoors under an
  overcast sky (which matches FORGE's uniform-sky light), with a white sheet of
  paper in the shot for colour, from 2–3 angles, tape measure for scale.
- Send the original files (not through a messaging app that recompresses
  them), and say whether they can be published in this public repo.
