# FORGE v0.4 — MPFB2 CC0 human seed + instant gates

Two lanes, both measured, neither oversold. Human was ~4.5/10 in v0.3
(lofted tubes + sculpted head, `docs/V03-HUMAN.md`). Instant preview/
edit/export for mechanism and rain failed their gates under contention
in the frontier benchmark (`docs/FRONTIER-BENCHMARK.md`).

## 1. MPFB2 CC0 seed — fetched pinned, never vendored, integrated

`src/mpfb-seed.js` is the whole slice. Licence architecture, verified
against the pinned files themselves:

- **Assets CC0 1.0 Universal** (`LICENSE.md` §C): base mesh, rigs,
  weights. **Code GPLv3** (§B): FORGE never fetches, vendors or runs
  MPFB2/MakeHuman code; parsers/skinning/zoning are clean-room.
  **Output carries no claim** by the MakeHuman team (§D).
- Pinned commit `3527e72fdb70c4f2669ba8456e906bcc01eea982`
  (makehumancommunity/mpfb2 master, 2027-01-01). Fetch downloads only
  missing/mismatched files into `~/.cache/forge3d/mpfb2-<commit>/`
  (outside the repo; `cacheDir()` throws if pointed inside it) and
  verifies sha256 before parsing. The generated Bob scene embeds mesh
  data, so it also lives only in the cache — nothing CC0 is committed.

| File | Bytes | sha256 (first 16) | Licence |
|---|---:|---|---|
| `src/mpfb/data/3dobjs/base.obj` | 1,749,303 | `8e761e6624b8f545` | CC0 |
| `src/mpfb/data/rigs/standard/rig.game_engine.json` | 40,936 | `b324ddb4b707721c` | CC0 |
| `src/mpfb/data/rigs/standard/weights.game_engine.json` | 3,026,778 | `9f4a773e74ce5ba0` | CC0 |
| `LICENSE.md` | 3,188 | `5cefb60680cb9efd` | licence text |
| `LICENSE.ASSETS.md` | 6,962 | `f6089cba01cb570a` | CC0 legal text |

Full hashes/URLs/stats: `proofs/v04/human.json`.

Integration slice (all clean-room, zero deps, deterministic):

- OBJ parse; **helper shell stripped**: 138 helper/joint groups out,
  body kept at **13,380 verts / 13,378 quads** with real topology
  loops at eyes/mouth/joints/fingers — the thing lofts could not fake.
- Helper `joint-*` cubes parsed as exact bind-pose pivots (the rig
  JSON's default positions are for a macro-modified shape, not the raw
  base; the cubes are exact for this mesh).
- Game-engine weights: 53 bones, 24,726 body entries, **all 13,380
  verts covered**, max weight-sum error 0.0001 before normalisation.
- Linear-blend skinning into a relaxed pose (arms adducted from the
  bind A-pose, elbows softened, stance narrowed, head turned);
  max vertex move 1.93 dm, 0 unweighted verts.
- Garment zoning by dominant bone (separable-reality law): jacket /
  jeans / shoe / sole zones offset along smooth normals over the one
  body mesh; skin/lips/brows/hair-cap zones; eyeballs + irises placed
  at the posed helper eye pivots. FORGE skin optics/hair materials
  from v0.3 on top.
- Render: `proofs/v04/human-final.png`, 1920×1080, Bob path trace
  spp 8 + denoise, bright studio (drafts `human-draft{,2,3}.png`
  inspected and fixed: lip-zone mask, jagged tee panel removed,
  iris scale-about-origin bug, shoe/hair blowout, framing).

### Honest score

**~5.0/10, up from v0.3's ~4.5.** What is genuinely better: real
proportions, face structure (nose/ears/jaw/eye sockets), hands with
fingers, feet, joint deformation from real weights — the mannequin
tells of v0.3 are gone from the body itself. What still caps it, named:
clothing is painted zones on the body, skin-tight with jagged zone
seams, not cloth shells; hair is an offset cap + short fur with grey
sheen, not a groom; eyes read as small bright dots at full-body
distance; skin has no pore/wrinkle relief or texture variation; pose
is stiff standing, arms still A-ish; the base shape is the unmodified
androgynous/female-leaning seed — no macro identity targets applied
yet, so it is nobody in particular. No category is near the 8/10
reality gate. The jump is real but it is a foundation, not a human.

Next slices in order: (1) macro targets distilled to FORGE identity
params (age/sex/build) from a pinned subset, never the 110 MB set;
(2) XPBD cloth shells over the zones so garments drape and separate;
(3) face correctives + FACS on seed topology, eyeball cornea/tear
meniscus, gaze/blink; (4) procedural skin maps baked to seed UVs;
(5) strand/card hair groom killing the cap sheen; (6) dual-quaternion
skinning + bulge/slide correctives from `src/human-surface.js`
measured at elbow/knee/shoulder.

## 2. Instant gates — mechanism + rain

Optimisations (`src/instant.js`, `src/forge.js`):

- **Semantic LOD reaches inside composite generators**: new `node.lod`
  scales bolt-thread steps/segments (thread tube now samples its own
  points instead of 8× subdivision), nut/wrench/character tessellation
  and particle sphere segments. `previewScene` sets `seg` explicitly
  for water/cloth/terrain/sphere/torus/tube nodes that previously fell
  through to generator defaults, and particle counts scale to 8%.
  Preview triangles: mechanism 26,928 → 1,544, rain 34,462 → 6,354.
  Authored recipe and GLB export keep full detail (tested).
- **Allocation-free raster**: no per-triangle arrays/maps, only
  vertices referenced by drawn (strided) triangles are projected,
  sky filled by row copy, frame hash is FNV-1a instead of sha256
  over the frame. Triangle budget 4,500 → 2,000 at 320×180, stride
  and drawn count still reported per preview.
- **Material-only edits patch cached evaluations** instead of
  re-evaluating the world: typing a colour is not a rebuild.
- **Particle stamping**: one template geometry stamped per particle
  instead of a fresh Geo + matrix per particle per frame (the
  dynamic-field export tax).

Measured medians (7 fresh-pipeline repeats after 1 warmup cycle,
320×180, edit = material typing path, export = 1 s @ 12 fps; full
runs + loadavg in `proofs/v04/instant.json`), under heavy
parallel-lane load (loadavg ~33 on a 1.5-CPU quota):

| Task | Preview ms | Edit ms | Export ms | × realtime | Gates |
|---|---:|---:|---:|---:|---|
| mechanism | 7.1 | 12.5 | 273.6 | 3.66 | all pass |
| rain | 11.7 | 2.3 | 424.6 | 2.36 | all pass |

Both tasks pass preview/edit ≤100 ms and export ≥2× realtime on
medians despite the contention. Cold first cycles are reported in
the JSON alongside, not hidden.

## Tests

`tests/v04.test.js` (no network/cache dependency): pin/hash/licence
constants, cache-outside-repo guard, clean-room OBJ/weights parsing,
pivot-exact skinning, preview-LOD triangle collapse + authored-recipe
non-mutation, raster determinism/budget, material-edit sensitivity,
export frame advance. `tests/frontier.test.js` updated for the new
LOD factor. Timing gates are measured in `proofs/v04/instant.json`,
not asserted absolute in tests under contention.
