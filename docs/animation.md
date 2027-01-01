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

## Binding a character's mesh (`forge/animate/skin.py`)

FORGE keeps a character as separate named parts, so binding is per part. Each
part follows the bone nearest its centre in the rest pose, and a garment
follows the same bone as the body it covers. Rigid per-part binding keeps
every length, angle and volume exactly. Smooth blended skinning is supported
(`BoundPart.blend`) and held to the same gate.

![walk and jump](../examples/animate/walk-jump.png)

The engine's mannequin (torso, head, thighs, shins, feet and a separate shirt)
walking and jumping, drawn with preview shading by
`python -I examples/animate/contact_sheet.py`.

Surface defects checked every frame:

| defect | rule | mannequin, walk / jump |
|---|---|---|
| ground penetration | any vertex below the floor | 0 / 0 |
| cloth through body | a garment vertex goes inside the body part it sits on (judged by geometry, not by which bone it was bound to) | 0 / 0 |
| volume change | a part's volume changes by more than 0.1% | 0 / 0 |
| torn joint | two parts that meet at a joint pull apart there by more than 2 mm | 0 / 0 |

| mistake | caught as |
|---|---|
| shirt bound to a thigh bone | cloth through body, 473 of 481 frames |
| foot bound to the shin (no ankle) | ground penetration, every frame |
| foot bound to the other leg | torn joint, every frame |
| blended weights smeared along the thigh | volume change |

## Animated GLB (`forge/animate/glb.py`)

`python -m forge.animate --glb character.glb` writes the mannequin walking and
jumping as one glTF 2.0 file with two animations. Each bone is a node, each
part is its own named mesh on its bone's node (the shirt stays a separate
garment), and the animation moves the bone nodes. That is plain glTF that any
viewer or engine can play.

| check | result |
|---|---|
| every vertex of every part rebuilt from the file at every frame, against FORGE's own deformation | largest error 3.1e-7 m (float32 rounding) |
| Khronos glTF validator (the official one) | 0 errors, 0 warnings, 0 infos; 2 animations |
| size | 489 KB for 9 parts, walk (4 s) + jump (3 s) at 120 fps |
| export time | 0.45 s |

Parts with blended (smooth) weights need a glTF skin, so the exporter refuses
them rather than flattening them.

## Not yet (UNVERIFIED)

- **The reference character's own mesh.** Binding works on any separate-part
  character in the rest pose, and it is measured on the mannequin. The
  one-shot gate `character_rig_binding` stays UNVERIFIED until the real
  character runs through it.
- Fitting a character that isn't standing in the rest pose, and single-surface
  meshes that need smooth weights computed automatically.
- The walk keeps the feet flat, so the knees stay bent. Heel-strike and toe-off
  foot roll would straighten the legs.
- A true centre of mass from the bound mesh's parts instead of the pelvis.
- Turns, stairs and uneven ground.
- Camera checks (clipping into the character) for animated shots.
