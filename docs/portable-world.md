# Portable world experiment

Run from a source checkout with Python 3.10+. The compiler and game have no
package dependencies. Use a new output directory. Build writes world.json
and play.html, replacing those files if present.

```sh
python -m unittest discover -s tests -p test_world.py
python -m forge.world course.obj output --fixture
python -m forge.world your-course.obj imported
```

Open play.html in a browser. Arrow keys or touch controls move through the
slalom to the amber goal. The player includes the world and runs offline.
The goal is the last reachable cell in breadth-first order from the first
open cell. The game rules, colors and lighting are generated defaults.

The input contract is intentionally strict. Each consecutive six OBJ quads
must enclose one outward-facing axis-aligned unit cube resting at Y=0, with
positive vertex indices and integer nonnegative coordinates. Group labels
are ignored. A single connected walkable area must have a closed perimeter.
Unsupported materials, UVs and non-box faces are rejected. The importer
recovers solid occupancy, discarding vertex numbering and internal faces.
It cannot recover arbitrary game behavior, animation or textures.
This is a candidate world representation separate from #4's solid grammar.

The grid compiler interns identical rows. Collision and first-person rays
use the same cells. Traversal skips empty space. Precomputed row colors
and sequential pixel writes preserve the fixed 480×270 game resolution.
No downloaded assets, remote rendering or GPU API are required.

## Reproduce the measurements

Install Playwright for Python and make Chromium available on PATH. The
measurement command returns nonzero if either local gate fails. It writes
the fixture, player, two parallel eye images 64 mm apart at one metre per
cell, and 48 frames at 960×540 into a new directory. Stereo image export
does not exercise a headset, tracking, comfort or motion-to-photon latency.

```sh
python -m forge.measure_world --export trial
ffmpeg -framerate 24 -i trial/frame%03d.png -c:v libx264rgb -crf 0 trial/film.mkv
```

The reference casts rays directly against vertical OBJ faces using a separate
reader. Both paths use the same shading. The comparison checks intersections
as seen in five views. It cannot detect shared shading errors, prove realism
or establish equivalence for every possible camera. The stress replay also
compares five PNGs at normal and throttled speeds.

The local gate requires a player ≤5,000,000 bytes, zero changed pixels,
≥30 average FPS and p95 ≤33.33 ms over 180 animation intervals with forward
motion and turning. The stress gate adds a 4× Chromium CPU throttle and
unchanged replay images. Browser callbacks measure scheduling and draw work.
Display scanout, sustained thermals, power and device latency remain untested.

## Recorded results

AMD EPYC 9V74 cloud host, x86-64, four CPU quota, Chromium 156.0.8078.79
headless with GPU disabled. Synthetic 256×256 slalom, 3,331,869 OBJ bytes,
810,642 gzip bytes, 1,614 native JSON bytes, 5,449 bytes including player.
Compilation took 0.953 s. All 648,000 pixels matched. Replay PNGs were
identical under throttling.

| Run | FPS | p95 ms | Result |
|---|---:|---:|---|
| Normal | 58.33 | 23.3 | Pass |
| 4× CPU throttle | 54.05 | 34.4 | Fail |
| Earlier 4× trial without PNG replay check | 55.32 | 31.0 | Timing passed |

Additional packed-color and scanline trials preserved all 50 exported PNGs
but measured worse throttled p95 (38.3 and 51.9 ms). Retained the smaller
original player. Scheduling varies. The throttled gate is unresolved.
No physical low-end device has been measured.

This fixture favors repetition. Its 611× source-to-player reduction cannot
be extrapolated to 10 GB. A decimal 10 GB input needs 2,000–5,000× to reach
2–5 MB. Unique high-entropy content cannot always be losslessly compressed
into a fixed smaller budget. Test rights-cleared textured scenes, animation,
gameplay traces and deliberately non-repeating controls next. Include every
external dependency in size accounting and keep held-out fidelity separate
from the compiler's fixture tests.
