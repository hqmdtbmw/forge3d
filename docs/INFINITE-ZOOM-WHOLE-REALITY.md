# Infinite Zoom — Whole Reality, Instant (Daniel, 1 Jan 2027)

Daniel's addition, expanded never narrowed:

- Not a back-view shot. Pan/orbit around the living real thing.
- Zoom into the tiniest detail — tree, flower, petal — sharp and real,
  down to atomic/molecular level, of anything at all.
- FORGE understands the **whole**. Not Blender front/back/side modelling:
  the occluded side, interior and underside are known because the thing
  is semantic, not a camera-facing shell.
- Same speed, even faster. Photo/render is **instant**: the moment the
  model is created, the rendering is already created. Nobody waits.
- Changes animate live in realtime. Camera anywhere: pan, top, zoom
  out/in, rotate, screenshot from any position at any scale.

## Mechanism (`src/zoom.js`)

**Semantic scale LOD.** One entity tree: valley → tree → flower → petal
surface → petal cell → anthocyanin pigment molecule → carbon atom.
Detail is generated from meaning at each scale, not magnified pixels, so
there is no texture blur cliff: features-per-frame stays high at every
rung and the gate rejects `BLUR_CLIFF`, `DEAD_AT_SCALE`, `ONE_SIDED`,
`BROKEN_LADDER`. Every rung is alive-by-default (breathing/sway/flow/
vibration follow material truth at that scale too).

**Whole-object audit.** Every entity declares front/back/left/right/top/
underside + interior + occluded-side-known, `modelledPerView:false`.

**LiveSession — model created = render created.** Construction builds
the scene *and* its first frame in the same act. `camera({angleDeg,
elevationDeg, distanceScale, pan})`, `top()`, `zoomOut()`, `zoomTo(scale)`,
`edit(fn)`, `animate(seconds,fps)`, `screenshot()` each return a new
frame immediately (semantic-LOD instant tier; beauty/path-traced frame
is a refinement of the same recipe, never a wait).

CLI: `node src/cli.js zoom` (ladder audit + live proof, exit 2 on fail).

## Measured proof (`proofs/zoom/`, clock burned into frames)

- Ladder compile (7 scales + orbit set): **0.63–1.60 s** across proof runs (contended shared VM).
- Total magnification valley→atom: **1.15×10¹¹ (11.1 orders)**,
  every rung sharp + alive ≥90, gate PASS.
- Live: create-to-first-frame **0.48–1.10 s** across runs (contended shared VM); orbit/top/zoom-out/edit/zoom-to-scale each ~100–700 ms;
  11/11 animation frame hashes unique (it actually moves);
  screenshot from arbitrary camera returns PNG immediately.
- Frames: `zoom-{valley,tree,flower,petal,cell,molecule,atomic}.png`,
  `orbit-flower-{0,90,180,270}.png`, `live-screenshot.png`,
  `timing.json` (startedAt, compileMs, live history, per-frame renderMs).

## Honest visual score

Inspected full-size: flower ~6/10 (clean petals/heart/stamens/dew,
stylised), molecule ~6.5/10 (rings/bonds/oxygen read clearly), valley
preview ~4/10 (blob trees — beauty lane's gate, not this lane's claim),
cell/atomic readable diagrams ~5.5–6/10, live screenshot solid low-poly
instant tier. This lane proves **whole/orbit/zoom/alive/instant**, not
hyperreal beauty. Nobody should call these frames photoreal.

## Next challenges to solve

1. Sub-100 ms create/camera/edit on contended hardware (GPU/WebGPU tier,
   cached evaluations, incremental LOD) — gate moves down, never up.
2. Beauty-tier frames at every rung (path-traced petal/cell/molecule),
   instant preview predicting beauty instead of stylised tier.
3. Continuous zoom flight (no rung cuts): scale interpolation with
   cross-faded semantic detail, one unbroken dive valley→atom.
4. True interior navigation: camera inside cell/molecule, clipping-free.
5. Molecular truth: real anthocyanin structure/bond orders/charge,
   orbital probability clouds instead of shell rings.
