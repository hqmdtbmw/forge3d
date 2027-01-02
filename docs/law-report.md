# Benchmark law: measured against the largest AI, never against humans

Daniel's law (Jan 1 2027):

1. FORGE is benchmarked against the largest AI, not against humans.
2. Reference: a large model such as Claude Opus takes about 6–10 hours to build
   and about 5 hours to preview-render on a laptop. FORGE must do the same in
   seconds, with the smallest model getting the same or better result, instant
   preview, movie export in seconds (a 1-hour video in about 30 minutes), and
   rendering optimised while building, not as a slow afterthought.
3. Everything is semantic and separable: clothes are never baked to the body.
   Body, garments, hair, accessories, materials, rig and motion stay
   independently editable and replaceable.
4. AI cost goes down to the tiniest fraction: smallest model, least compute and
   tokens, maximum reuse, with no loss of quality.
5. An apparent downgrade must be an enhancement in context. This never lowers
   the target.

`python -m forge.law --json law.json` measures all of it. Its exit code is the
full law gate, which fails while anything is UNVERIFIED. CI runs it with
`--diagnostic`, which only checks the measured gates: that is for diagnostics,
never for release. The PR template carries the same fields.

## Measured (Intel Xeon 2.1 GHz, 4 threads, no GPU, numpy; 160×120 unless stated)

| Field | Result |
|---|---|
| Comparator | Claude Opus reference: 6–10 h build + 5 h preview (Daniel's stated figure, not measured here) |
| Build to alive (asset → distilled, arranged, framed, first frame) | 0.3–0.8 s |
| Instant preview | the first frame is the preview, the moment the build exists |
| Film render (512 spp path tracing) | ~11 s |
| Runtime bake, rendering optimised as part of the build | ~3–4 s, then 1 ray per pixel forever after |
| Typed edit → visible, physically valid | ~11–16 ms |
| GLB export | 0.03 s |
| vs comparator | **UNVERIFIED.** Build ratio ×1,300+ and preview ratio ×15,000+ compare different briefs (a full character build vs the repo's test assets), so they are not a measured frontier win; they become evidence only when the same brief runs on both |
| Movie export (`python -m forge.movie`, native C renderer on every core, raw frames piped to H.264, timed to the finished file) | **×2.3–2.8 real time at 1280×720** on 4 cores, so a 1-hour 720p video takes about 21–26 min (the Python path was ×0.46 at 720p). 640×360 is ×9, 1080p ×1.0–1.2. The first, a middle and the last frame are decoded and compared with the render: all invisible (worst ΔE 0.66 at 720p, 0.89 at 320×180; SSIM ≥ 0.995) with BT.709 colour conversion and CRF 18. A 10 s 720p clip is 1.8 MB |
| Model tier | none: the engine is deterministic and typed edits need no model |
| AI cost | 0 model calls, 0 tokens; a typed edit reuses the built scene (ms) instead of rebuilding it (hundreds of ms) |
| Separability | PASS: parts kept separate, garment not baked into a solid, clothes off with body untouched, garment swap with body untouched, one-part material edit |
| Enhancement proofs | PASS: triangles → exact primitives (quality unchanged, ×19,000 smaller); 1 ray per pixel (invisible vs film); weaker devices (only invisible options allowed) |
| Law gate | measured gates PASS (time to alive, typing latency, export, video unseen view, runtime vs film, movie encode invisible, separability, enhancement proofs, no model calls); **UNVERIFIED** (fails closed): same-brief speed vs the largest AI, rig and motion as parts, hair and accessories, weak-model driving harness, and movie export at ×2 whenever a run measures below it |

## Next challenges and what solves them

- **Movie export at full HD in ×2 real time.** 720p now reaches ×2 with a
  native C kernel (`forge/runtime_native.c`, built on first use with the
  system compiler, OpenMP across cores) that does what the Python runtime does
  per pixel; the Python runtime stays the reference it is tested against and
  the fallback when no compiler exists. At 1080p rendering takes ~27 ms a
  frame and the encoder most of the rest (×1.0–1.2 today), so what gets 1080p there: render the
  next frame while the encoder works on this one, skip pixels that didn't
  change between frames, and hardware encoders where the device has one.
- **Rig and motion as separate parts.** Rig, skin weights and motion clips as
  named parts in the recipe, with the same untouched-check as garments.
- **Weak-model driving.** A harness where the smallest model turns a brief into
  `forge.act` edits, scored by every gate here, with tokens counted.

## Lanes

Codex and ChatGPT Work mode own no rows under this law. Engineering (this lane)
owns the measurements above; Grok owns architecture and creative direction.
