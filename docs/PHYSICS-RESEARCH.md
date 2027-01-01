# FORGE — Physics Engine Research

Date: 2027-01-01. Lane B research for Daniel's requirement: the engine must
recognise everything physics-related — edges, bodies sinking into each other,
games. Target: dependency-light JS core, same code in Node and browser,
deterministic, fast on a small laptop, and legible to a small agent model
(every physical defect reported as a compact, repairable fact).

## 0. Where we start

**Bob** (MIT, cloned): the proof of scope. `drop()` rigid bodies (≤1,000
parts, fall/hit/bounce/stack/roll), `hinge()`/`slider()` with limits, motors
and springs, `push()` kinematic drivers, `rope()`, `cloth()`, `soft()`,
`fluid()` particle water/honey (~8k drops), and — the part FORGE must copy —
a text outcome line per joint saying what it hit and where it stopped. Physics
as scene verbs with agent-readable results. Its systems are separate silos
(fluid ignores cloth, per UPSTREAM-STUDY gap 5); that is FORGE's opening.

**Sculta** (MIT, cloned): no physics in core. What it contributes is the
*static* half of physical truth: watertight solids, clearance/section queries,
near-touch warnings, `assert` contracts (clearance/connected/grounded/
swing_clear in Bob's dialect). FORGE physics checks should speak that same
contract language. (`crates/sculta-fem` exists in its workspace; scope
unverified — FEM is a later, engineering-grade lane, not the realtime core.)

**FORGE v0.2 `src/physics.js`** (already in tree, 873 lines): deterministic,
zero-dep, box/sphere/vertical-capsule bodies, AABB+sphere approximation,
fixed box orientation (no tumbling), `analyze()`/`autoRepair()` for
sinking/floating/interpenetration. Correct instinct, deliberately narrow.
This document is the map from that seed to a full engine: what to keep
(determinism, repair reporting, grounding), what to replace (AABB-only
collision, no rotation), and in what order.

## 1. The one big decision: XPBD as the unified substrate

Use **Extended Position-Based Dynamics (XPBD, Macklin et al. 2016)** with
**small steps** (Macklin et al. 2019: many substeps, one solver iteration
each) as the single solver for rigid bodies, joints, rope, cloth, soft
bodies and particle fluid.

Why this wins for FORGE specifically:

- **One substrate, everything couples.** Cloth on a rigid body, rope holding
  a soft body, fluid pushing a crate — all are constraints over particles/
  bodies in the same loop. Bob's silos are exactly what Daniel will hit first
  ("the body sinks into another stuff"). XPBD removes the silo boundary.
- **Unconditionally stable at large timesteps.** No explosion when a small
  model authors a stiff spring or a heavy stack — the failure mode that makes
  impulse engines (and Blender rigid bodies) hostile to agents. Stiffness is
  a physical compliance parameter (m/N), not an iteration-count accident, so
  a recipe means the same thing on every machine.
- **Deterministic and cheap.** Fixed dt, seeded, typed-array state, no
  allocations in the hot loop. Same script + seed → same result in Node and
  browser, which the benchmark/repair loop depends on.
- **Contact = constraint.** Interpenetration depth, contact normal, friction
  and restitution all fall out of the same projection step, so the agent
  report (§9) is nearly free.

The alternative — sequential-impulse rigid bodies (Erin Catto / Box2D /
Rapier style) plus separate cloth/fluid solvers — gives crisper stacks and
better restitution, at the cost of three engines that don't talk to each
other and tuning that punishes small models. Rapier (Rust/WASM) and Jolt
(C++) are the quality references to benchmark against, not dependencies to
take: FORGE core stays dependency-light JS, with WASM adapters allowed later
behind the same interface if a profile ever proves JS is the bottleneck.

Hybrid note: keep a **speculative-contact / CCD layer** (§4) on top of XPBD
for fast movers; XPBD alone tunnels at high speed like everything else.

## 2. Rigid bodies: shapes, broad phase, narrow phase

### Shapes (in build order)
1. Sphere, capsule, box (OBB, full rotation — replaces v0.2 fixed boxes).
2. Convex hull (from recipe parts; hull points + faces, support function).
3. Heightfield (terrain, streets, the rain-drain road crown and gutter).
4. Triangle mesh (static only: buildings, drain grate, set geometry) via BVH.
5. Rounded box / rounded hull via **collision margin** (Minkowski radius):
   every shape carries a small radius (1–5 mm at scene scale). This is the
   "edges" answer — real objects have bevels; a margin makes stacking stable,
   edge-edge contacts well-defined, and matches the renderer's auto-bevel so
   what you see is what collides.

Compound shapes (a wrench = 3 capsules + box) as child shapes with local
transforms; mass/inertia summed from children.

### Broad phase
- **Sweep-and-prune (SAP)** on one axis with insertion sort: near-O(n) frame
  to frame for mostly-static scenes, trivially deterministic. Best default
  under ~2,000 bodies.
- **Uniform spatial hash grid** for particle systems (fluid/cloth/soft share
  the same grid, cell = interaction radius). One grid implementation serves
  every particle solver.
- **Static BVH** (top-down median split, typed arrays) for mesh/heightfield
  queries: raycast, capsule sweep, fluid boundary, character ground probe.
- Pair management: persistent pair cache keyed by sorted body ids, sleeping
  islands (§5) skip broad phase entirely.

### Narrow phase
- **SAT** for box-box / box-capsule (fast, gives penetration axis directly).
- **GJK + EPA** for convex hull pairs (support-function based; EPA gives
  penetration depth/normal when GJK says "inside"). Implement carefully —
  degenerate cases are where engines lie. Fallback: MPR (Minkowski Portal
  Refinement) is shorter to code and robust enough for games; choose MPR if
  EPA proves flaky in tests, keep the interface identical.
- **Analytic** sphere/capsule/heightfield cases — never route simple shapes
  through GJK.
- **Contact manifold**: clip the incident face against the reference face
  (Sutherland–Hodgman) to get up to 4 contact points with persistent ids
  (feature-pair hashing) so stacks don't jitter. One point per pair is the
  classic cause of "crate slowly rotates and sinks" — manifold + warm
  starting (XPBD: carry Lagrange multipliers across substeps) is the fix.
- **Edges explicitly**: edge-edge closest-point for hull pairs, and contact
  normal smoothing across the collision margin so a box sliding over a curb
  doesn't snag on the edge. Curb/gutter/drain-grate geometry is all edges;
  this is where the rain-drain scene will pass or fail.

## 3. Contact resolution, friction, restitution, stacking

XPBD contact constraint per manifold point: project out penetration along the
normal with compliance ≈ 0 (hard), positional correction split by inverse
mass/inertia (angular part via generalised inverse mass at the contact
point). Then:

- **Friction**: tangential constraint, Coulomb clamp |λ_t| ≤ μ·λ_n, static/
  dynamic split via velocity threshold. Combine material μ by geometric mean.
- **Restitution**: velocity-level, only above an impact-speed threshold
  (e.g. 1 m/s) so resting contacts don't bounce; combine by max or average,
  pick one and document it in the recipe spec.
- **Sleeping**: islands (union-find over contact/joint graph); island sleeps
  when max linear/angular speed stays under threshold for ~0.5 s. Sleeping
  is the single biggest small-machine win — a settled city block costs ~0.
  Wake on new contact, joint motor, script impulse, or support removal
  (the classic "remove bottom crate, stack floats" bug: wake islands whose
  support contact disappeared).
- **Stacking quality targets** (acceptance tests, §11): 10-box tower stable
  60 s with < 1 mm drift; wall of bricks (Bob's `drop` demo) settles without
  creep; domino run completes; no visible sinking at rest (penetration
  ≤ margin, reported numerically).

## 4. Fast movers: CCD and speculative contacts

- **Speculative contacts**: generate contacts for pairs within
  `margin + relativeSpeed·dt`, constrain approach velocity so they cannot
  cross in one step. Cheap, handles bullets-vs-walls adequately, slight
  "ghost collision" risk at grazing angles — acceptable, document it.
- **Swept capsule/sphere TOI** (analytic vs planes/boxes/BVH triangles) for
  the character controller and projectiles where correctness matters.
- Cap authored speeds in the recipe validator: warn when a body's per-step
  travel exceeds its smallest dimension ("this will tunnel; substep or slow
  it") — an agent-repair message, not a silent failure.

## 5. Joints and constraints

All as XPBD constraints with compliance, limits and motors — Bob's verb set,
one solver:

- **Distance** (rope segments, springs with damping), **ball-and-socket**,
  **hinge** (axis alignment + angle limits + motor torque/speed),
  **slider/prismatic** (axis + travel limits; `hollow` drawer behaviour =
  carried bodies get the drawer's velocity while contained — implement as
  containment test + velocity inheritance, it's a gameplay feature not a
  constraint), **fixed/weld**, **spring** (stiffness in N/m via compliance
  α = 1/(k·dt²) in XPBD form), **motor** (target angular/linear velocity
  with max force).
- **Rope/chain**: particle chain, distance constraints, bending stiffness
  (long-range attachment à la PBD rope papers to stop stretch under load),
  collision vs world via particle radius + grid/BVH. Chain look = render
  instanced links along the curve; physics stays particles.
- **Outcome reporting** (copy Bob): each joint emits
  `{joint, hit: bodyId|null, stoppedAt: angle|distance, limitReached: bool}`
  so the agent verifies a door swing without pixels. `assert swing_clear`
  becomes a swept-volume query against the BVH.

## 6. Cloth (verlet particles, same substrate)

- Particles + distance constraints (structural/shear/bend), XPBD compliance
  per constraint class; **small-steps** makes cloth stiffness honest.
- Self-collision via spatial hash (thickness radius); world collision vs
  shapes/BVH with margin; friction so cloth grips shoulders instead of
  sliding off; **pressure constraint** for inflatables/cushions.
- Aerodynamic drag/lift per triangle (cheap, sells flags/curtains in wind —
  Bob's `cloth()` + weather verbs).
- Budgets: 32×32 grid (1k particles, ~6k constraints) trivial; 128×128
  (16k particles) is the small-laptop ceiling at 60 Hz with 10 substeps —
  measure, don't guess (§10).
- Tearing (optional, later): remove constraints past strain threshold,
  report torn edge count to the agent.

## 7. Particle fluids: PBF to the drain

**Position-Based Fluids (Macklin & Müller 2013)** — density constraint
solved in the same XPBD loop, so fluid pushes rigid bodies and cloth for
free (two-way coupling via particle-body contact constraints).

- SPH kernels (poly6/spiky gradient), density constraint with CFM relaxation,
  **XSPH viscosity**, vorticity confinement for splash detail, surface
  tension approximation for droplet cohesion at small scale.
- Boundaries: BVH triangle distance field or signed-distance grid baked from
  static geometry (street, gutter, drain). The drain is a **sink**: particles
  entering the grate volume are removed with a flow-rate report
  (litres/sec through the drain — a number Daniel can sanity-check against
  reality, and the reality benchmark can score).
- Rain: separate cheap system — instanced streaks + splash particles on
  impact, feeding the gutter flow field; only pooled/flowing water is PBF.
  Full PBF rain is how you melt a laptop for no visual gain.
- Rendering interface: particles out as typed arrays; renderer does
  screen-space fluid (depth smoothing) or metaball SDF — physics must not
  care. Export particle cache for deterministic replay.
- Budgets: 8k particles (Bob's class) comfortable; 20–30k at 60 Hz is the
  JS small-machine ceiling with grid neighbours; beyond that, GPU/WebGPU
  compute path behind the same interface. Honey/viscous = viscosity +
  stronger XSPH, same code.
- Alternatives noted and rejected for core: classic SPH (timestep too small),
  FLIP/APIC+MPM (superb for snow/destruction — MPM is the Phase-5 candidate
  if fracture/snow become flagship), heightfield shallow-water (great cheap
  gutter/puddle layer — actually adopt as the *puddle* tier under PBF flow).

## 8. Soft bodies and character grounding

**Soft bodies**: tetrahedral XPBD (distance + volume constraints, compliance
= jelly vs rubber vs cushion), or shape-matching clusters for cheap squash.
Skinning weights from rest pose; volume preservation is the visual tell.
Fracture later: pre-fractured chunks + breakable constraints with impulse
thresholds, debris as rigid bodies (sleeping keeps cost sane).

**Character controller** (games + Daniel's character work): kinematic capsule,
not a dynamic ragdoll:
- Capsule sweep (TOI) vs BVH/shapes, slide along surfaces, **step offset**
  (climb curbs/stairs ≤ 0.35 m without jumping), **slope limit** (slide past
  ~50°), ground snap when walking downhill, ceiling/head bump.
- **Foot contact**: raycast/BVH probe per foot → ground height, normal,
  material; IK targets + foot-lock during stance so feet plant instead of
  skating; contact events (heel strike/toe off) drive sound and dust.
- Pushing dynamic bodies: apply impulse proportional to penetration when the
  capsule overlaps a dynamic body (character shoves crates, crates don't
  shove character unless scripted).
- Ragdoll: hinge/ball joints with limits over capsule limbs, blend from
  animation on death/impact; get-up via pose matching (later phase).

## 9. Interpenetration detection + agent repair reporting

This is FORGE's differentiator; no upstream does it as a first-class loop.
Two modes, same code:

**Audit mode** (static, no stepping): given an authored scene, report every
physical defect before a single frame renders:
```json
{"code":"INTERPENETRATION","a":"crate_3","b":"floor","depth_mm":42,
 "normal":[0,1,0],"repair":"lift crate_3 by 0.042m or set grounded=true"}
{"code":"FLOATING","a":"lamp","gap_mm":180,"below":"table_top",
 "repair":"drop lamp or add support"}
{"code":"UNSUPPORTED","a":"shelf_board","support_ratio":0.31,
 "repair":"centre of mass outside support polygon; move or bracket"}
{"code":"EDGE_SNAG","a":"wheel","b":"curb","edge":"curb.top_front",
 "repair":"bevel 12mm or raise axle"}
{"code":"TUNNEL_RISK","a":"ball","speed_m_s":38,"step_travel_mm":630,
 "repair":"enable ccd or cap speed"}
```
Checks: pairwise penetration (broad+narrow phase, depth in mm), floating
(gap to support below via BVH probe), support-polygon stability (COM
projection), near-touch (Sculta-style clearance), joint limit violations,
cloth-through-body, fluid source/sink balance. Codes are stable strings the
skill teaches; numbers in SI units; every defect carries a machine-applicable
repair. **Auto-repair** applies the minimal fix (separate along normal,
ground to support, wake/settle with a short sim) and re-audits — converge or
report residual defects, never silently ship sinking geometry.

**Runtime mode**: per-step contact events + max penetration depth + island
sleep state, summarised per second, so a video export can assert "no frame
exceeded 2 mm penetration" as a quality gate.

## 10. Data structures + performance budgets (small machine)

- **SoA typed arrays** for bodies/particles/constraints (positions,
  velocities, inverse masses as `Float32Array`/`Float64Array` where precision
  matters — positions Float64 for large worlds, or origin rebasing);
  free-list pools; zero allocation in step loop; deterministic iteration
  order (sorted ids) so Node and browser agree bit-for-bit where feasible.
- **Fixed timestep** 1/60 with accumulator + render interpolation; XPBD
  substeps 4–20 depending on system (rigid 4–8, cloth/fluid 10–20);
  expose substeps in recipe with cost estimate.
- **Worker**: physics in a Web Worker (browser) / worker_thread (Node),
  state snapshots via transferable buffers; studio UI never blocks.
- Budgets to verify by benchmark, not assertion (target: 4-core laptop,
  integrated GPU, physics ≤ 4 ms/frame at 60 Hz):
  | System | Budget scene | Target |
  |---|---|---|
  | Rigid | 500 awake bodies, stacks | ≤ 2 ms |
  | Rigid | 2,000 bodies, 90% asleep | ≤ 1 ms |
  | Cloth | 4k particles, self-collision | ≤ 2 ms |
  | Fluid PBF | 10k particles + boundaries | ≤ 4 ms (30 Hz acceptable) |
  | Rope/soft | 1k particles | ≤ 0.5 ms |
  | Audit | 1,000-part scene | ≤ 100 ms one-shot |
- Determinism caveat: transcendental functions and FMA differences can drift
  cross-engine; lock by using only +−×÷√ in the solver hot path and fixed
  iteration counts. Document the guarantee level honestly in the spec.

## 11. Build order (each phase gated by a reality test)

1. **Audit + repair on v0.2 shapes** — interpenetration/floating/support
   reporting (§9) over current box/sphere/capsule. Immediate value: no scene
   Daniel sees ever sinks again. Test: seeded-defect scenes, 100% detection.
2. **XPBD rigid core** — OBB/capsule/sphere/hull, SAP broad phase, SAT+GJK/MPR
   narrow phase, manifolds, friction/restitution, sleeping islands.
   Tests: 10-box tower, brick wall `drop`, dominoes, hinge door + slider
   drawer with outcome lines (Bob parity, then exceed).
3. **Joints + rope + character controller** — hinge/slider/spring/motor,
   particle rope, capsule controller with step/slope/foot probes.
   Tests: swing, drawer with contents, character climbs curb + stairs,
   feet plant with zero skate measured in mm.
4. **Cloth + soft** — verlet cloth with self-collision/friction/wind,
   tetrahedral soft bodies. Tests: tablecloth drape (no body pass-through),
   flag in wind, jelly drop volume error < 5%.
5. **PBF fluid + drain** — density solver, BVH/SDF boundaries, sink with
   flow-rate report, rain streak/splash layer, shallow-water puddles.
   Test: rain-drain flagship — gutter flow reaches drain, litres/sec
   reported, no particle escapes the street, cost measured at 1080p scene.
6. **Coupling + scale** — fluid↔rigid↔cloth two-way, fracture, MPM study,
   WebGPU compute path, WASM adapter evaluation (Rapier/Jolt) behind the
   same interface if JS budgets miss.

Every phase lands with: deterministic tests in CI, a benchmark row in
BENCHMARKS.md (scene, bodies/particles, ms/step, machine), skill text
teaching the new verbs + defect codes, and one reality-benchmark scene
scored against reference. Physics that isn't measured doesn't ship.

## References (algorithms, not dependencies)
Müller et al., Position Based Dynamics (2007); Macklin et al., XPBD (2016),
Small Steps in Physics Simulation (2019), Position Based Fluids (2013);
Erin Catto, sequential impulses / Box2D contact manifolds; GJK (Gilbert–
Johnson–Keerthi) + EPA; MPR (Snethen); Bridson, Fluid Simulation for
Computer Graphics (SPH/FLIP); Jiang et al., MPM/APIC (2015). Quality bars:
Rapier, Jolt, Bullet — benchmark against, don't embed.
