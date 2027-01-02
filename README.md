# FORGE

Agent-native hyperreal 3D engine + installable skill.

Tiny procedural Compact Reality Recipes (KB-scale) that any reasoning model can emit. The engine carries the expertise: watertight geometry, guaranteed-contact physics, procedural microstructure materials, style-as-recipe (including Spider-Verse-level stylised animation), progressive rendering, and a live Reality Score Protocol scored against real reference.

Target: full Blender/Houdini/Maya/Unreal parity-and-beyond at ~1% of their power, on a small laptop, in minutes. Industries depend on it completely.

See `docs/architecture.md` for the full plan.

[Persistent dissection](docs/persistent-dissection.md) binds wireframe edits to
canonical graph history and archived assets. It is not a visual or physical proof.

The [compiler/kernel challenge registry](docs/compiler-challenge-registry.md) lists
machine-readable CMP challenges, proposed gates and evidence needs. Run
`python -m forge.challenge_registry`. Registry validation is not physical proof.

## Try it (engineering lane, issue #2)

```
pip install numpy pytest
python -m forge.bench      # Reality Score for the baseline path tracer and contact solver
python -m pytest -q
```

The Reality Score harness is specified in `docs/reality-score.md`. Give the engine any scene, even a broken one, and it repairs and renders it to the perfection gate: `python -m forge.perfect examples/perfect/rubbish.json --out shot.png`. The blind-spot matrix is in `docs/blind-spots.md`.
