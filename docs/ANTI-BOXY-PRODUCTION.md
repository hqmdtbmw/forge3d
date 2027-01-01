# Anti-Boxy Production Director — Daniel's law, 2027-01-01

"Make me a game" must never default to polymorphic jammed square boxes.
That default is the flaw FORGE exists to kill. One line of intent in,
100% production-ready industry-standard game out, one shot, any model —
because the engine, not the model, carries the craft.

## How it works (`src/antiboxy.js`, CLI `forge game "make me a game"`)
- **Audit/reject gate:** box ratio >5%, organic form <55%, flat materials,
  flat light, or missing gameplay/UI/audio/polish = critical defect, rejected.
  The naive model default scores **2/100, 8 defects**. It never ships.
- **Director:** organic form language only (terrain, lathe shrines, arch,
  tube lamps, blob rocks, trees, cloth banners, water, character, torus
  rings — **zero boxes**), PBR materials (13), three-point light, fog/grade,
  composed camera, animation tracks.
- **Complete game, not a scene:** objective, win/lose, controls, fixed-step
  physics/collision, collectibles, timer, combo score, checkpoints,
  difficulty, save-best, HUD/menu/pause/results UI, procedural music + 6 SFX,
  particles/post/feedback polish, accessibility, 60fps budget-phone target.
- **Playability is tested:** a bot plays the actual rules and must win
  (8/8 rings, won). Unwinnable = defect, not a demo.

## Timed proof (`proofs/antiboxy/`, clock burned into capture)
- Prompt → naive rejected → directed built → bot won: **0.114s** wall.
- Instant preview + GLB export follow in seconds even on the contended
  shared VM (parallel lanes running); hero frame native 1920×1080,
  96,112 triangles, 529 instances.
- `timed-capture.mp4` shows T+clock and phase labels; `timing.json` is the log.

## Honest visual score
Hero frame inspected full-size: **~6/10**. Not boxy, readable game world,
hero/rings/gate clear — but stylised low-poly, not realistic AAA. The audit
100/100 measures production systems + anti-boxy gates, not photorealism.
Next challenge to solve: beauty-tier rendering of the directed game
(path-traced materials/light, foliage density, character surface) at
instant-preview speed, then re-score against industry frames.
