# One-shot gate: reference in, alive and exactly right, first time (v0)

The law: someone gives an agent the repo, the skill and a character reference
(MASKD is the example) and says "make it 3D, alive, exactly perfect". It is
right in one shot, in under a second, with no high-end PC, driven by any model,
even a weak or blind one, because the engine has the vision and knows the
physics. Adjustments typed in plain words appear instantly, export to GLB or any
format is faithful, and walk/jump animation has no anatomy, camera or dynamics
mistakes.

```
python -m forge.oneshot build/assets/props.obj --json oneshot.json   # exit 0 only if every gate passes; --diagnostic: measured gates only
```

The runner measures what exists and reports the rest as **UNVERIFIED, which
counts as a fail**, so the one-shot gate can't pass on assumptions.

| Gate | Definition | Limit | Status today (props.obj, 160×120) |
|---|---|---|---|
| time to alive | asset file → distilled, arranged, framed, first frame | < 1 s | **PASS, 331 ms** |
| typing latency | typed adjustment → valid scene → visible frame (p95 over 8 edits) | < 100 ms | **PASS, 10 ms** |
| export fidelity | GLB round trip vs source | SSIM ≥ 0.98, ΔE ≤ 1, colours exact | **PASS, SSIM 0.993, ΔE 0.72** |
| identity vs reference | built character vs the reference, scored by an independent identity model and silhouette/colour match from the reference's own view | to be set with the reference | UNVERIFIED: needs the reference |
| animation defects | walk and jump: foot sliding, ground penetration, bone stretch, backward knees, floating (not falling at g in the air), ground pulling down, pops, jitter | 0 defects, and every typical-pipeline mistake caught | **PASS on the engine's procedural biped** (`forge.animate`): walk 0, jump 0, all 7 baselines caught, generated in ~2 ms. See `docs/animation.md` |
| character rig binding | this character's own mesh skinned to the rig, so the walk and jump move its body and clothes | bound, with the same 0-defect gate on its surface | UNVERIFIED: next |
| weak-model one shot | a small model drives `forge.act` from the brief, no retries, scored by all gates above | 100% on a brief set | UNVERIFIED: needs the model harness |

**Next challenge.** On a scanned-looking mesh (rock.obj) time to alive is
about 3 s and typing fails: ray tests against raw triangles are slow in numpy,
and v0's action compiler can only target recognised primitives. What solves
it: a bounding-volume hierarchy for meshes, distilling organic shapes into
recipes (see `docs/compile-and-distill.md`), and part names in the action
vocabulary. The first frame only counts as alive if the subject is visible
and well framed, so speed alone can't pass the gate.

## The action compiler (seed of the small-model action compiler)

`forge.act` turns plain typed adjustments into validated edits: "make the big
ball red", "move the small ball left 0.3", "ball 2 bigger", "add a blue ball",
"remove the red ball", "brighter". It resolves which object is meant, applies
the edit and re-runs the physics repair, so the result is always valid: an
enlarged ball is lifted out of the floor, a moved ball lands where gravity puts
it. Ambiguous or unknown requests are refused with the reason, never guessed.
This is what lets a weak model work: it only has to say what it wants.

## Lanes

- Engineering (this lane, #2): the gates above, runtime, export, action compiler,
  animation defect detectors.
- Human surface and rig: engineering lane (geometry, skin and rig).
- Identity scoring from the reference, and reading the reference image
  ("the engine has vision"): proposed shared with Grok's creative-director lane.

## What only Daniel can do

- Provide the character reference (MASKD) as image files, with permission to
  use it for the benchmark, so the identity gate can be defined and run.
