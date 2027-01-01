# Animation with zero defects (v0)

`python -m forge.animate` builds a walk and a jump and checks them with eight
reference-free defect detectors. It also builds the mistakes a typical
keyframe pipeline makes and proves each detector catches its mistake. It exits
0 only if the walk and jump have zero defects **and** every baseline is caught.

## The detectors (`forge/animate/defects.py`)

They work on any sampled skeleton motion (joint positions over time), so an
imported animation can be checked the same way.

| defect | rule |
|---|---|
| foot slide | a foot joint touching the ground moves sideways faster than 1 cm/s |
| ground penetration | any joint goes below the floor by more than 0.1 mm |
| bone stretch | a bone's length changes by more than 0.1% |
| backward knee | a knee bends backward relative to the facing direction |
| floating | nothing touches the ground, yet the body doesn't fall at g (±0.5 m/s²) |
| ground pulls | while standing, the body accelerates down faster than g (the ground can only push) |
| pop | a joint moves faster than 12 m/s (a teleport, not motion) |
| jitter | a nearly still joint keeps reversing (3+ reversals in 0.1 s, each over 0.1 mm) |

Floating and ground-pulls judge the body from the pelvis, as a centre-of-mass
stand-in in this v0. They skip the two frames on each side of a take-off or
landing, because a finite-difference acceleration would straddle the change.

## The motion (`forge/animate/motion.py`)

- **Walk:** each foot is planted at a fixed point for its whole stance. It
  lifts first, travels on a smooth arc, then sets down vertically, so it never
  slides while touching. The pelvis moves at constant speed with a small bob,
  and its height is chosen so every planted foot stays within 98.5% of leg
  reach. Knees come from analytic two-bone IK, so bones keep their length
  exactly.
- **Jump:** stand, crouch, push, then exact free fall (the pelvis follows
  y = y0 + v0 t − g t²/2), land, absorb, stand. In the air the legs tuck and
  extend again so the feet leave and meet the ground exactly. On the ground
  the pelvis only accelerates in ways the ground can cause.
- **Biped:** standard proportions of standing height (leg 0.53 H, foot
  0.15 H), so any height works.

## Results

| motion | defects |
|---|---|
| walk, 1.75 m, 1.3 m/s, 4 s at 120 fps | **0** |
| jump, 35 cm, 3 s at 120 fps | **0** |
| walk 1.2 m child, jump 2.0 m adult 50 cm, 30 and 60 fps | **0** |

| baseline (a typical pipeline's mistake) | caught as |
|---|---|
| feet interpolated between keys with no hold | foot slide, 1,144 frames |
| pelvis moving at constant speed in the air | floating, 60 frames |
| pelvis too high, knee on the hip-ankle line | bone stretch, 932 frames |
| IK pole pointing backward | backward knee, 482 frames |
| one frame teleports 25 cm | pop |
| character 3 cm into the floor | ground penetration |
| ±0.6 mm wobble while standing | jitter |

The walk and jump together generate in ~2 ms, and checking both takes ~14 ms.

## Not yet (UNVERIFIED)

- **Binding a character's own mesh to the rig (skinning).** Until then the gate
  runs on the engine's biped, and the one-shot report keeps
  `character_rig_binding` UNVERIFIED.
- Surface-level checks once a mesh is bound: self-intersection of skin and
  clothes, and cloth passing through the body.
- A true centre of mass from the bound mesh's parts instead of the pelvis.
- Turns, stairs and uneven ground.
- Camera checks (clipping into the character) for animated shots.
- GLB export of the skeleton and its animation.
