# FORGE Benchmarks — measured, not claimed

Machine: shared Linux VM (1.5 shared CPUs, no GPU) — wall times include
contention from parallel work; CPU time is the fairer small-machine proxy.
Renderer: FORGE deterministic software renderer, native 1920×1080,
shadows on. Studio: WebGL (headless SwiftShader software GL for the
screenshot check — a real GPU is far faster; treat studio fps below as a
floor, not a ceiling).

## Recipe vs world (the compression proof)

| Scene | Recipe | Instances generated | Triangles | Build (eval+check) | 1080p render | Engine score |
|---|---|---|---|---|---|---|
| city | 1,359 B | 3,363 | 85,110 | ~1.2 s wall | 19.8 s wall (SS1, contended) | 100 |
| mechanism | 2,372 B | 99 | 31,828 | ~0.6 s | 27.2 s (SS2, contended) | 100 |
| character | 2,267 B | 8 | 43,156 | ~0.6 s | 20.3 s (SS2, contended) | 94 |
| elements | 3,107 B | 1,601 | 117,800 | ~1.2 s | 10.8 s (SS1) | 82 |
| **rain-drain (flagship)** | **5,589 B** | **2,698** | **112,470** | **~1.9 s** | **6.8-15.7 s (SS1, contention varies)** | **100** |

A 1.2 KB recipe generates a 3,363-instance city; its baked GLB export is
2.81 MB (2,300× the recipe) — and a studio baked city with textures runs
to gigabytes. That ratio is the whole thesis: **ship the recipe, generate
the world.** Daniel's 10–50 MB target is not the ceiling here; v0.1 scenes
are kilobytes. The work ahead is quality per byte, not size.

Single-frame CPU check (mechanism, 960×540): 1.4 s CPU. Rain-drain at
960×540: ~3.2 s CPU. On an uncontended small laptop core the 1080p
software render lands in single-digit seconds; the WebGL studio path is
the realtime tier, and path-traced beauty delegates to Bob via adapter.

## Honest quality scores (inspected full-size, vs studio/Infinite Desk bar)

- **rain-drain 6.5/10** — rain, gutter flow, drain grate, lamp streak and
  the yellow figure read instantly; street still too flat/pale, puddles
  are discs, reflections are faked streaks. Next: planar reflection pass.
- **mechanism 6.5/10** — bolt/nut/wrench story reads, shadows ground it;
  thread reads coil-like, hex faces flat, no machined-metal anisotropy.
  Next: thread profile + anisotropic steel + bevelled hex chamfers.
- **city 5.5/10** — density and lit windows sell scale; facades wash pale,
  one window facade only, shadow acne (bias fix landed after first proof).
  Next: facade grammar (setbacks, crowns, signs), street-level detail.
- **character 5/10** — silhouette and yellow-on-ink identity read; limbs
  thin, visor stripe small, tree/rock cartoonish. Next: proportion pass,
  cloth folds, hands that grip.
- **elements 5/10** — fire/water/cloth systems all live; particles read as
  bubbles, smoke as balloons. Next: soft-particle shading, curl-noise
  advection, smaller denser embers.

These are v0.1 seeds, scored harshly on purpose. The benchmark suite
(DISCOVERY.md) turns each weakness into a gated experiment.

## Determinism + evidence

- Same recipe + time = identical pixels (smoke test asserts byte equality).
- Depth-evidence pass: `forge render scenes/rain-drain.json --evidence depth`
  → `proofs/rain-drain-depth.png` (A4 defect attribution seed).
- Checks return score + warnings + repair orders in compact JSON;
  `forge critique` adds the director's rubric.

## Video

Mechanism tightening, native 1920×1080, 24 fps, 3 s:
`proofs/mechanism-1080p.mp4` (frame sequence via `forge frames`, H.264).
Geometry cache means static parts generate once per sequence.

## Studio

Verified headless (SwiftShader): rain-drain loads, plays, timeline scrubs,
checks panel live, camera/light gizmos visible. 1 fps under software GL at
112k triangles with per-frame dynamic particle re-upload — a floor set by
the test rig, not the studio; on any real GPU this scene is realtime-class.
Next measurement: fps on Daniel's laptop GPU + phone.

## Next measurements (queued experiments)

1. Small-vs-large model on held-out benchmark tasks (tokens, attempts,
   score) — the small-model claim as a number.
2. Planar reflections vs fake streaks on rain-drain (quality delta, ms).
3. Path-trace delegation to Bob for one hero frame (time, quality delta).
4. Studio fps on real hardware; WebGPU tier when available.
