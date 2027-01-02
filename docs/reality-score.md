# Reality Score Protocol: v0 spec

Part of the engineering lane (issue #2) under epic #1. This is the first
implementation of invention 5 in `docs/architecture.md`, the Live Reality Score
Protocol: "the production gate and the optimisation objective".

## What it does

Every benchmark scene is a JSON manifest in `forge/scenes/` (shipped inside the package). The harness
builds the scene's reference, runs (or loads) a candidate, scores each axis, and
combines them into one **Reality Score from 0 to 100**. Any hard gate failing
makes the score 0: a render that looks good but broke a physical law is not real.

```
python -m forge.bench                 # score the built-in baselines on every scene
python -m forge.bench list            # list scenes
python -m forge.bench score --scene sphere-drop --candidate out.csv --run "my_solver out.csv"
python -m forge.bench --json report.json
```

Candidates are plain files, so any renderer or solver, in any language, can be
scored: renders as `.npy` arrays `(H, W, 3)` of linear radiance, trajectories as
`.csv` with columns `t, x1, y1, z1, x2, y2, z2, ...` (y up, metres, seconds).

## Axes (v0)

| Axis | Metrics | Sub-score (0..1) | Gates |
|---|---|---|---|
| image | PSNR (linear), SSIM (sRGB luma), mean CIEDE2000 (sRGB) | mean of PSNR 20→50 dB, SSIM 0.5→1, ΔE 10→0 | `psnr_min`, `delta_e_max` |
| physics | trajectory RMSE, rest-position error, max penetration (plane and sphere pairs) | ½·exp(−RMSE/L) + ½·exp(−rest/L), L = scene length scale | `no_interpenetration` (always on, default 1 µm), `rmse_max` |
| cost | wall-clock seconds, measured by the harness with `--run` (or self-reported with `--seconds`) | 1 within budget, budget/seconds over it | `timing_verified` (unmeasured time fails), `within_budget` |

Axes combine by **weighted geometric mean** ×100, so one bad axis can't be
hidden by excellent others. The curves are fixed constants in
`forge/score/reality.py`; changing them is a versioned protocol change.

## Reference scenes (v0: analytic, exact)

Real photo and high-speed-video captures are the goal. Analytic scenes come
first because their ground truth is exact, which proves the harness itself is
right before we trust it on captures.

- `furnace-white-interreflect`: albedo-1 spheres on an albedo-1 plane in uniform
  radiance 1. Correct answer is 1.0 at every pixel for any geometry. Catches
  energy loss or gain in light transport (e.g. truncated paths score < 0.9 mean).
- `furnace-grey-sphere`: one albedo-0.5 sphere; exact 0.5 on the sphere. Checks
  BRDF normalisation and the sampling pdf.
- `furnace-white-pbr`: a mirror, a rough metal and a glossy dielectric sphere on
  a fully rough metal ground, all base colour 1 (metallic-roughness materials).
  Energy-conserving PBR reflects everything at every angle, so the answer is
  still 1.0 everywhere. Single-scattering GGX alone loses up to ~40% on rough
  metal and fails this scene; `forge.render.pbr` adds the multiple-scattering
  lobe that restores it (`docs/pbr.md`).
- `sphere-drop`: 10 cm sphere from 1 m, restitution 0.7, 240 fps. Closed-form
  parabolas plus the summed infinite bounce series to rest.
- `sphere-drop-trio`: three spheres with different size, height and restitution.
- `sphere-collide-midair`: two spheres of different size thrown at each other,
  meeting off-centre in the air. Shared gravity makes their relative motion a
  straight line, so the time of impact is the root of a quadratic and the
  momentum exchange is closed form (`forge/reference/collide.py`, written
  separately from the solver).
- `newton-cradle`: four equal balls on a frictionless floor, the first rolling
  into the rest with restitution 1. Each collision hands on the whole velocity,
  so every ball's motion is piecewise linear and exact.

## Baselines and current results

| Scene | Solver | Score | Result |
|---|---|---|---|
| furnace-grey-sphere | path tracer, 8 spp | 100.0 | pass, exact |
| furnace-white-interreflect | path tracer, 64 spp | ~95 | pass, PSNR ≈ 41.6 dB, mean radiance 1.000 |
| furnace-white-pbr | path tracer, 512 spp at 48×36 | ~92 | pass, PSNR ≈ 36.5–37 dB, mean radiance 0.997–1.001 per object |
| sphere-drop | event-driven contact | 100.0 | pass, RMSE ≈ 1e-15 m, zero penetration |
| sphere-drop | naive Euler (typical game loop) | 0.0 | **fails** no_interpenetration: sinks 12.7 cm and falls through |
| sphere-collide-midair | event-driven contact | 100.0 | pass, RMSE ≈ 5e-15 m, zero overlap |
| sphere-collide-midair | naive Euler | 0.0 | **fails**: the spheres pass through each other (19 cm overlap) |
| newton-cradle | event-driven contact | 100.0 | pass, RMSE ≈ 1e-16 m, zero overlap |
| newton-cradle | naive Euler | 0.0 | **fails**: the first ball rolls through the others |

The naive baseline is deliberate: it is what most engines do, and the benchmark
must reject it. FORGE's "no sinking" promise is a gate, not a hope.

## Roadmap (issue #2)

1. Real reference captures: photo (with colour chart, known lights) and 240+ fps
   video of drops, stacks and slides, registered to scene manifests.
2. Guaranteed-contact rigid kernel: ~~sphere-sphere~~ (done: exact time of
   impact between two spheres on any mix of parabolas and ground slides).
   Next: friction and rolling, then resting sphere-on-sphere contact (today
   refused with `UnsupportedContact` rather than faked), boxes, continuous
   collision for general SDF shapes.
3. PBR: ~~GGX microfacet with multiple-scattering energy compensation; furnace
   gates extend to rough metals~~ (done, `docs/pbr.md`). Next: area lights,
   measured-material references, view-dependent reflections in the runtime.
4. Small-model action compiler: intent → validated CRR edit ops, scored by the
   same harness, so a 7B and a 1T model are compared on identical numbers.
5. Blender parity matrix: one row per Blender feature, each with a scored scene.

## Perfection gate (v0.1)

`python -m forge.perfect SCENE.json --out shot.png` takes any scene, however
broken, and repairs it until nothing the protocol can see is wrong: it adds a
ground if there is none, drops every object to where gravity would rest it (no
floating, sinking, overlap or impossible balance), clamps materials to physically
possible albedos, searches three-quarter views until every object is visible and
well framed, sets exposure to photographic mid-grey without blown highlights, and
renders until noise is under 2%. It then re-runs every detector on the finished
shot. The shot scores 100 only when every check passes, and the report lists every
defect found and every repair made. See `docs/blind-spots.md` for what the
protocol does not measure yet.
