# One-shot robot experiment

Install Node 20+, Python with Playwright, Pillow and NumPy, plus Chromium
on PATH or the Playwright Chromium build. From the checkout run

```sh
npm ci --prefix studio --ignore-scripts
python studio/alive.py input.png output.glb
```

For interactive use, serve with
`python -m http.server 3000 --bind 127.0.0.1 --directory studio`.
Try the included sample or upload a transparent front-facing PNG, then
type `turn 30`, `jump`, `walk` or `rest`. Export includes walk and jump.
Processing stays in the browser. The CLI drives the same page locally.

The input contract is six separate, predominantly solid-color rectangular
parts ordered as head, two arms flanking the torso and two level feet.
Use at most 4 megapixels. Tiny islands are ignored. The engine infers
bounds and dominant colors, assumes depth and 1.6 m height, and builds
rounded rigid solids. Each distinct accent color can form one solid rectangular inset of at least four pixels on the flat front. Curves and repeated colors can still lose detail. There is no inference
of hidden detail, organic anatomy, cloth, facial identity or realistic skin.
Walk is an in-place robot cycle. Jump uses a sampled ballistic trajectory.
The output is a GLB for reuse across targets. Integration into #8's
occupancy player and other export formats remains open.

## Reproduction and limits

```sh
node --test studio/character.test.mjs
python studio/measure.py
```

On cloud Chromium 156.0.8078.79, the latest 256×256 synthetic robot run
measured 342.8 ms from file change to two animation callbacks following ready
and 24.6, 39.6, 28.4 and 31.9 ms after final command keystrokes. Changed
frames are checked separately. Limits are 1000 and 100 ms respectively.
These are browser scheduling proxies, excluding page startup, physical
display latency and file transfer. A separate cold CLI invocation including
browser startup and export took 4.89 s. No low-end device was tested.

Foreground overlap after tight crop and resize measured 98.93% against
the PNG (fixture gate 95%). This public silhouette regression is not an
independent identity score. GLB size was 187336 bytes. Khronos validation
reported zero errors and warnings. Reload checks cover visor attachment and color, base colors, width,
height, positive depth, clip names, floor clearance, foot separation,
camera bounds and jump height at 120 samples per second per clip.
They do not certify continuous collision freedom, anatomy or physical
correctness. Weak-model success, held-out identity, photorealism and
cross-device equivalence remain unverified. Keep production acceptance open.
