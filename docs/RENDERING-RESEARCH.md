# FORGE — Hyperreal Rendering Research

Date: 2027-01-01. Lane C. Target (Daniel): 100% realism, cheap, small laptop,
minutes not days. Metric: **realism-per-second** on 4-core-class CPU / integrated
GPU at 1920×1080, scored against real-life reference (see REALITY-BENCHMARK.md).
Sources: Bob/Sculta local clones + UPSTREAM-STUDY.md (vendor claims marked),
ReSTIR (Bitterli et al. 2020; Lin et al. ReSTIR PT; NVIDIA), Intel OIDN docs
(Apache-2.0). Numbers below are engineering estimates to verify in FORGE's harness,
not measured FORGE results, unless stated.

## 0. The one-paragraph answer

Hyperrealism cheap is not one algorithm; it is a stack where each layer removes
an order of magnitude of wasted work: (1) delegate final beauty to Bob's CPU path
tracer today (BVH + denoiser + HDRI/physical sky + DOF + AgX/ACES already built,
MIT, 1.3 MB binary in `upstream/bob/dist/bob-linux-x86_64`); (2) never render
more samples than the denoiser needs (32–64 spp + OIDN-class denoise ≈ 512+ spp
look in most diffuse/glossy content); (3) make materials carry the realism
(procedural PBR micro-detail is free at render time, geometry detail is not);
(4) light with HDRI/physical sky + few motivated practicals, sampled well
(MIS + light-tree/ReSTIR-class resampling), not hundreds of naive lights;
(5) wet surfaces via a layered BRDF (darkened diffuse + smooth dielectric
film + puddle mask), which is the single highest-value shader for Daniel's
rain-drain flagship; (6) WebGPU realtime tier for direction/preview, CPU path
trace for final. Build order in §9.

## 1. Bob's renderer — specifics and delegation

From README/examples in the local clone (not run in this lane):

- CPU path tracer, BVH, built-in denoiser, all cores; HDRI + physical skies;
  point/spot/area (round/rect)/sun lights, light rows from one call; DOF, bloom,
  lens effects, AgX/ACES; motion blur; transparent-background RGBA for comp.
- `--fast` raster mode: shadows + sky reflections, for preview/direction.
- `photo()` one-line staging (room/window/lens) — a lighting-rig preset system.
- Principled BSDF: metal/glass/clearcoat/sheen/emission/SSS; procedural shaders
  (wood, marble, brick, windows-with-rooms, wear/dirt); photo textures
  (`texture=`, `rough_tex=`, `bump_tex=`); fur/grass; weather (rain/snow/fog/wind)
  rendered on CPU. **One material per part** — the key limitation (see §4).
- Examples default `spp=32–64` (mode 64; range 16–256), sizes 640×480 up to
  3840×2160, `render(size=(1920,1080), spp=64)`, frames/fps/shutter for animation.
  This is strong evidence Bob's intended operating point is low-spp + denoise.
- Optional `bob-gpu` (NVIDIA; AMD/Metal experimental) — separate download.
- Export GLB with PBR+lights+camera+clips; Blender add-on rebuilds camera/lights/sky.

**Delegation design (FORGE → Bob):** `src/adapters.js` already detects the bundled
binary (`upstream/bob/dist/bob-linux-x86_64`) and has a draft `toBobPipe()`.
To make delegation real, in order:
1. Pin translator syntax against `bob spec` output (render/sky/light/mat verbs).
2. Translate FORGE scene → Bob pipe for primitives/parts; for anything without a
   Bob primitive, export GLB from FORGE and import (Bob imports GLB/glTF).
3. One material per part ⇒ FORGE must split multi-material objects into named
   parts at export (also matches openSculpt named-parts philosophy).
4. Render contract: `bob eval --json --out scene.glb --render beauty.png scene.pipe`
   with `render(size=(1920,1080), spp=64)`; parse JSON checks; return PNG + stats.
5. Cache by recipe hash: identical scene+seed+settings never re-renders.
6. Fallback ladder: bob-gpu if present → bob CPU → FORGE software renderer
   (preview only, never labelled hyperreal).

Risk: Bob binary is Linux x86-64 AVX2 proved build; Daniel's laptop OS/CPU
unknown — verify early, keep GLB+Blender-Cycles as second adapter.

## 2. CPU path tracing acceleration, ranked

| # | Technique | Realism/sec gain | Cost to implement | Notes |
|---|---|---|---|---|
| 1 | Denoising (OIDN-class) at 32–64 spp | 4–16× fewer samples | Low (library/adapter) | §3 |
| 2 | BVH (SAH, instancing, refit) | 10–100× vs naive intersection | Medium | Bob already has it |
| 3 | MIS (BRDF + light sampling) + Russian roulette | 2–5× variance cut | Low–med | Baseline correctness |
| 4 | Adaptive sampling (variance-guided spp per pixel/tile) | 1.5–3× | Low | Spend samples on drain/water, not sky |
| 5 | Light tree / ReSTIR DI for many lights | 6–60× equal-error (paper, GPU) | High | §6; city windows/practicals |
| 6 | ReSTIR GI/PT (temporal+spatial reuse) | 10–100× effective samples (GPU) | Very high | Video tier, later |
| 7 | Path guiding (learned/voxel radiance cache) | 2–10× in indirect-heavy interiors | High | After ReSTIR DI |
| 8 | SIMD packet tracing (AVX2, 4/8-wide) | 2–4× CPU throughput | High | Only if writing own tracer |
| 9 | Tile rendering + early termination + firefly clamp | 1.2–2× | Low | Clamp biases highlights; use carefully |
| 10 | Resolution/fidelity tiers (preview 540p fast → final 1080p) | Perceived 10× | Low | Direction loop, not final |

Key point: items 1–4 + Bob give most of the win this month. Items 5–8 are the
discovery frontier for FORGE's own tracer/WebGPU tier.

**BVH specifics:** two-level BVH (top-level instances, bottom-level per mesh) so
a 3,363-instance city shares geometry; SAH-binned build, refit for animation,
rebuild only changed subtrees (incremental, matches semantic-compiler thesis).
Ray sorting/coherence on CPU is secondary; packet tracing only pays with SIMD.

**Adaptive sampling specifics:** render in passes (e.g. 8 spp), estimate per-tile
variance of luminance, allocate next pass proportional to sqrt(variance), stop
tile at noise threshold (e.g. relative error <1–2% after denoise prediction).
Sky/flat walls converge at 8–16 spp; water/metal/glass get 128+. Report spp map
as evidence in the agent feedback loop.

## 3. Denoising — OIDN-class

Intel Open Image Denoise (Apache-2.0, CPU SSE4.1+/ARM64, AVX2/AVX-512/AMX,
also GPU backends): deep-learning filters trained 1 spp → converged; optional
albedo+normal auxiliary buffers preserve detail; claims sample reduction "by
even multiple orders of magnitude" depending on closeness to ground truth;
Academy Technical Achievement Award 2025; runs laptops→HPC, interactive-capable.

FORGE plan:
- Always render auxiliary AOVs (albedo, normal, depth, object ID) — they are
  nearly free (first-hit) and double as agent evidence buffers.
- Operating points to benchmark: 16/32/64/128 spp + OIDN vs 1024 spp reference,
  scored FLIP/SSIM + human defect list on reality-benchmark scenes.
- Temporal denoising for video: OIDN per-frame flickers; add temporal
  accumulation with motion vectors + disocclusion rejection, or SVGF-class
  filter in WebGPU tier. Budget: denoise 1080p CPU ≈ sub-second to few seconds.
- Bob's built-in denoiser may suffice for delegation path; OIDN is for FORGE's
  own tracer and as quality reference. Compare both on same scene/spp.
- Neural alternatives small enough: OIDN (ship this), NVIDIA NRD/DLSS-RR
  (GPU/vendor-locked, adapter only), lightweight U-Nets via ONNX/WebGPU
  (research; training data is the blocker, not inference).

Failure modes to test: thin rain streaks, sparkle/glints on wet asphalt,
text/signage, hair/fur, caustics — denoisers erase exactly the micro-detail
that sells hyperrealism. Mitigation: keep a high-spp "detail layer" composite
for hero regions, or raise spp adaptively where AOV variance is high.

## 4. GGX/PBR procedural micro-detail

Realism lives in roughness/normal variation, not polygon count. FORGE material
system (recipe-seeded, zero texture files, identical CPU/GPU):

- **BSDF:** GGX microfacet (D=GGX, G=Smith height-correlated, F=Schlick),
  metalness workflow, clearcoat lobe, sheen for cloth, SSS approximation
  (wrap + thickness) for skin/wax, transmission for glass/water with IOR 1.33/1.5.
- **Procedural maps from seed:** value/simplex noise, voronoi (cracks, cells),
  fBm, domain warping; generate albedo/roughness/normal/height in shader or
  bake per-part 512–1024px tiles at build time (cache by hash).
- **Wear model:** curvature/edge mask (from geometry or baked AO/curvature) →
  edge highlights (roughness↓, albedo↑ on metal), dirt in crevices (AO↓ albedo,
  roughness↑), scratches (anisotropic streak noise), rust/dust gradients by
  world-Y and normal-Y. This is what stops CG looking CG.
- **Anisotropy:** brushed/machined metal (bolt threads, wrench) — anisotropic
  GGX with tangent flow along machining direction; thread profile geometry +
  anisotropic highlight = Infinite-Desk-class steel.
- **Library first:** wet asphalt, cast iron + rust, machined steel, concrete,
  brick, glass, painted metal, rubber, skin, cloth, wood. Each validated under
  3 lighting rigs (overcast HDRI, sunset physical sky, interior practicals).
- Bob mapping: procedural shaders exist (wood/marble/brick/wear-dirt) but one
  material per part; FORGE splits parts and/or bakes maps to `rough_tex=`/
  `bump_tex=` photo-texture slots. Long-term FORGE tracer removes the limit.

## 5. Wet-surface reflection model (rain-drain flagship)

Physics of wet look, cheapest-first:
1. **Darkening:** water fills pores → diffuse albedo ×0.3–0.6, saturation↑.
2. **Smooth film:** thin dielectric layer (IOR 1.33) over rough base = clearcoat
   lobe with roughness 0.05–0.25 driven by wetness mask; Fresnel does the
   grazing-angle mirror effect for free in a path tracer.
3. **Puddle mask:** height/noise threshold → puddle areas roughness→0.02–0.08,
   near-mirror reflections of lights/signs; edges feathered by mask blur;
   ripple normal perturbation (animated voronoi rings + rain impact points).
4. **Flow:** gutter stream = animated normal flow map + foam mask at edges/
   obstacles; drain grate = cast iron, wet film, water sheeting into slots
   (dark interior + specular streaks), splash particles with motion blur.
5. **Rain:** instanced streaks (thin cylinders/ribbons, additive-ish specular),
   DOF + shutter motion blur; splashes = small crown/ring sprites or particles.
   Rain must catch practical light or it reads as white scratches (v0.1 failure).
6. **Reflections budget:** path-traced glossy reflection is the honest route;
   realtime tier uses planar reflection for ground plane + SSR for the rest +
   reflection probes for sky/buildings. Never flat blue discs.

## 6. Lighting: HDRI, physical sky, many-light sampling

- **HDRI:** image-based lighting gives realistic ambient+reflections for ~free;
  importance-sample the HDRI (CDF) or bright sun discs firefly. Ship small
  procedural HDRIs (generated sky+city glow) to keep recipe tiny; allow user HDRI.
- **Physical sky:** Hosek-Wilkie/Preetham-class analytic sky + sun disc; Bob has
  it. Pair with exposure/white-balance controls in director presets; AgX/ACES.
- **Practicals:** few motivated lights (street lamp, window, sign) with area
  shapes for soft shadows/highlight shape; emissive meshes need light sampling
  or they only appear via lucky BRDF rays.
- **Many lights (city windows, signs):** naive per-light sampling collapses.
  Light tree (hierarchical importance) first; ReSTIR DI when lights number in
  thousands — reservoir resampling reuses candidates across pixels/frames,
  6–60× equal-error vs prior state of art (Bitterli 2020, GPU), ≤8 rays/px in
  paper scenes up to 3.4M emissive triangles <50 ms/frame on high-end GPU.
  CPU/small-GPU port is a FORGE discovery item, not a v0.2 dependency.
- **ReSTIR GI/PT:** reuse indirect paths spatiotemporally; tens–hundreds×
  effective samples; glossy reflection/refraction quality gains reported.
  Complexity + correlation artefacts make it phase-3 (video/WebGPU tier).

## 7. WebGPU realtime tier

Purpose: direction/preview/studio at interactive rates on integrated GPU;
final beauty stays path-traced until WebGPU tier proves parity on benchmark.

- Compute-shader path tracer (BVH in storage buffers, WGSL) OR hybrid:
  raster G-buffer + ray-traced reflections/shadows/GI probes (cheaper, robust).
- Temporal accumulation + SVGF/OIDN-style denoise; TAA; upscaling from 720p.
- ReSTIR DI in compute is the known-good recipe for many-light realtime;
  reservoir buffers per pixel, spatial+temporal reuse passes.
- Shared scene/material contract with CPU tier (same recipe, same BSDF params)
  so preview predicts final; fidelity differences explicit in UI.
- Fallbacks: WebGL2 raster (current studio), CPU `--fast`-class preview.
  SwiftShader numbers are floor only; measure on Daniel's laptop/phone.

## 8. Camera & finishing (cheap realism)

DOF (thin-lens, aperture from director preset), motion blur (shutter 0.5),
bloom (threshold, subtle), vignette/grain (very subtle), AgX/ACES, exposure
anchored to physical light units where possible. Chromatic aberration/lens
distortion: optional, default off — easy to overdo into fake.

## 9. Build order (realism-per-second)

1. **Delegate to Bob** (§1): translator pinned to `bob spec`, part-splitting,
   hash cache, spp=64 default. Immediate hyperreal baseline + benchmark numbers.
2. **Reality benchmark harness:** reference scenes, spp ladder, FLIP/SSIM +
   defect scoring, cost table (bytes/seconds/machine). No claim without it.
3. **PBR material library** (§4) + wet-surface model (§5) as FORGE recipes
   mapping to Bob shaders/texture slots; validate under 3 rigs.
4. **Lighting presets:** procedural HDRI + physical sky + practicals (§6),
   director moods; `photo()`-class one-line staging in FORGE skill.
5. **OIDN integration** for FORGE renders + AOV evidence buffers; compare vs
   Bob denoiser; set spp operating points per scene class.
6. **Adaptive sampling** in FORGE tracer/preview; spp-map evidence.
7. **WebGPU hybrid preview** (§7) with temporal denoise; measure on real laptop.
8. **Light tree → ReSTIR DI** (city/practicals), then ReSTIR GI for video.
9. **Own CPU tracer** only if Bob delegation blocks a benchmark target
   (multi-material, physics coupling, determinism) — BVH+MIS+GGX+OIDN stack.

## 10. Open questions for Daniel / next lane

- Laptop OS/CPU/GPU (Bob AVX2 Linux binary fit; WebGPU support).
- Acceptable final-render budget per still / per second of video.
- Reference set for reality benchmark (photos he approves as ground truth).
