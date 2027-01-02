# FORGE — I am building the engine every AI creates with

I kept hitting the same wall: I ask a model for studio-quality 3D and it
hands me a toy. Not because the intelligence is not there — because nobody
gave it the right engine, the right language, and the right feedback loop.
So I am building it.

FORGE is a **semantic world compiler** and an **agent-native creation
engine**: one typed scene graph — stable IDs, real units, provenance,
constraints — compiled to render meshes, collision, navigation, BIM,
simulation domains, game assets, XR scenes and digital twins. A scene is a
tiny procedural **recipe** (kilobytes), not gigabytes of baked data. Even
the smallest language model writes the recipe, the engine builds the world,
checks it, and hands back compact evidence so the model repairs its own
mistakes. The system also **directs**: shot design, camera, lighting mood,
composition, pacing, critique, revision. I give an idea — "generate a video
of my destiny" — and I get directed studio work, not raw modelling labour.

My examples are the floor, never the ceiling: a city in megabytes instead
of ~13 GB, days-long renders in minutes, reference in = exact scene out,
water/fire/cloth/rig/animation all in, studio quality fast on a small
machine (my rain-drain proving ground), from the smallest model. Beyond
that: film, games, architecture, product design, science visualisation,
XR, robotics simulation, procedural worlds, characters with performance,
physics/chemistry/fluids/hair, sound-aware motion, multi-agent studio
collaboration, a self-improving skill, an open scene format and protocol
other tools adopt, a public benchmark suite, a recipe ecosystem, realtime
everywhere — browser, phone, Vercel, offline small models — and
reference-to-world from image, video, text, sketch or voice.

Full vision: [`docs/VISION.md`](docs/VISION.md) ·
Architecture: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) ·
Discovery programme: [`docs/DISCOVERY.md`](docs/DISCOVERY.md) ·
Studio pipeline: [`docs/PIPELINE.md`](docs/PIPELINE.md) ·
Upstream study: [`docs/UPSTREAM-STUDY.md`](docs/UPSTREAM-STUDY.md) ·
Licences: [`docs/LICENCES.md`](docs/LICENCES.md) ·
Benchmarks: [`docs/BENCHMARKS.md`](docs/BENCHMARKS.md)

## What v0.1 already does (verified by running it)

- **Recipe language** a small model can hold: `node src/cli.js spec`
  (~2.6 KB of spec). 30 node types — primitives, bolt/nut/wrench/gear,
  lathe/extrude/tube, terrain, procedural **city**, building, tree,
  parametric **character** with pose, **particles** (fire, smoke, water,
  gutter flow, sparks, rain, snow), cloth, water surface, scatter, stairs,
  arch — hierarchy, repeat/instancing, materials, three-point lighting,
  animation tracks with studio easing, animated camera.
- **Checks with repair orders**: score, errors, warnings with fixes,
  frame-fill measurement. `node src/cli.js check scenes/rain-drain.json`
- **Creative Director**: `node src/cli.js direct "my destiny"`,
  `forge critique`, mood presets (`noirRain`, `studioHero`, `goldenCity`,
  `nightElements`).
- **Render**: deterministic software renderer (shadows, fog, ACES,
  transparency, supersampling, depth-evidence pass) → PNG at native 1080;
  frame sequences → video. Same recipe + time = same pixels.
- **Export**: GLB (binary glTF, PBR) and OBJ.
- **Studio**: `npm run studio` → live WebGL viewport, camera/light rig
  gizmos, timeline playback, orbit/dolly, prompt box with bring-your-own
  Gemini key (client-side only), checks panel, PNG/OBJ/recipe export.
  Static files — deploys to Vercel as-is (`vercel.json` included).
- **Skill**: [`skill/SKILL.md`](skill/SKILL.md) teaches any agent the
  studio pipeline and the director loop; also installed at
  `~/workspace/custom-skills/forge3d/`.
- **Upstream adapters**: Bob (MIT) and Sculta (MIT) ideas absorbed into a
  clean-room core; openSculpt (GPL-3.0-or-later) behind a separate-process
  adapter only. `node src/cli.js adapters`

## Quickstart

```bash
node src/cli.js spec                                  # the language, one screen
node src/cli.js check    scenes/rain-drain.json       # score + repair orders
node src/cli.js critique scenes/rain-drain.json       # director's verdict
node src/cli.js render   scenes/rain-drain.json --out rain.png --width 1920 --height 1080 --time 2.5
node src/cli.js export   scenes/city.json --format glb --out city.glb
node src/cli.js frames   scenes/mechanism.json --dir frames --fps 24 --duration 3
npm run studio                                        # http://localhost:4173
npm test                                              # smoke tests, all scenes
```

Zero dependencies. Node ≥ 18 for the CLI; the studio is static HTML/JS.

## Proof scenes

| Scene | What it proves | Recipe |
|---|---|---|
| `scenes/rain-drain.json` | flagship: rain, wet street, gutter flow, drain grate, reflections, directed shot | ~5.6 KB |
| `scenes/city.json` | procedural city, thousands of instances from one node | ~1.2 KB |
| `scenes/mechanism.json` | bolt/nut/wrench tightening, animated, sparks | ~2.2 KB |
| `scenes/character.json` | parametric visor engineer, pose, giant mechanism | ~2.3 KB |
| `scenes/elements.json` | fire, smoke, fountain water, cloth flag, night | ~3.1 KB |

Measured numbers (recipe vs triangles/instances, build/render times,
honest quality scores): [`docs/BENCHMARKS.md`](docs/BENCHMARKS.md).
Stills in `proofs/`.

## Where this goes

Year 1: trustworthy workbench + schema/protocol + benchmarks.
Year 5: interoperable production platform + recipe registry.
Year 20: world-model interchange layer. Ten inventions (A1–A10) in
[`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md). Every challenge gets a
technology attempt and a measurement — never a boundary statement.

— Daniel Innocent (MDTBMW), HeyTek Global Limited

## Python engine on main (engineering lane, issue #2)

Agent-native hyperreal 3D engine + installable skill.

Tiny procedural Compact Reality Recipes (KB-scale) that any reasoning model can emit. The engine carries the expertise: watertight geometry, guaranteed-contact physics, procedural microstructure materials, style-as-recipe (including Spider-Verse-level stylised animation), progressive rendering, and a live Reality Score Protocol scored against real reference.

Target: full Blender/Houdini/Maya/Unreal parity-and-beyond at ~1% of their power, on a small laptop, in minutes. Industries depend on it completely.

See `docs/architecture.md` for the full plan.

Capture first: FORGE is scored against real captured footage, `docs/capture.md`. Animated GLB export: `docs/animation.md`.

## Try it (engineering lane, issue #2)

```
pip install numpy pytest
python -m forge.bench      # Reality Score for the baseline path tracer and contact solver
python -m pytest -q
```

The Reality Score harness is specified in `docs/reality-score.md`. Give the engine any scene, even a broken one, and it repairs and renders it to the perfection gate: `python -m forge.perfect examples/perfect/rubbish.json --out shot.png`. The blind-spot matrix is in `docs/blind-spots.md`. Compile one source to film, video, a cheap-device runtime and GLB, and distill foreign assets: `docs/compile-and-distill.md`. The one-shot gate: `docs/one-shot.md`. Physically based materials (metal, roughness, energy-conserving): `docs/pbr.md`. Walk and jump with zero animation defects: `python -m forge.animate` (`docs/animation.md`). Measured against the largest AI, never humans: `python -m forge.law` (`docs/law-report.md`). A living world (alive, instant camera, infinite zoom, one source of truth): `python -m forge.live` (`docs/live.md`). Movie export at twice real time at 720p (native renderer, Python fallback): `python -m forge.movie`.

The engineering challenge registry (114 ENG- challenges, each with a measurable gate and the evidence it needs): `challenges/ENG.json`, checked by `python -m forge.challenges`.
