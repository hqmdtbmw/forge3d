# FORGE cloth + fluid (2027-01-01)
Clean-room from YT AZ39ELgQkec evaluation + forge-cloth-fluid skill. No GPL/AGPL code.
`src/cloth-fluid.js`: XPBD small-steps (4 substeps, stretch/shear/bend, per-fabric
compliance nylon/satin/denim/silk), strain-threshold tearing (nylon 0.34) with
damage-lowered threshold = propagation along weave, snagged thread residue curves
spawned per torn edge, anisotropic capillary wicking (along 0.42 vs across 0.16,
torn fibre ends wick faster), separate skin-beading vs nylon-soak/darken/cling
wetness fields, viscous stain (slow diffusion, transfers, stretches with cloth),
soft-tissue compression to 3mm measured + pressure redness.
Interactive: `studio/cloth-fluid.html` grab/pull/tear/soak/stain live.
Proof: `proofs/cloth-fluid/` timed-macro.mp4 (clock+audit burned in), frame-14/29.
Measured: tear first at frame 74 of pull test, 42 torn/84 threads; proof run
63 torn/126 threads/553 wet cells/83 bead cells/3mm compression. Wicking along
0.027 vs across 0.010 at equal distance. Gentle denim pull: 0 torn. Deterministic.
Honest gate: sim systems PASS tests; macro render inspected ~5/10 schematic
(coarse weave grid, flat skin) — 8.5 gate NOT met. Next challenge: beauty-tier
macro renderer (weave normals/thread geometry, skin SSS/pores, DOF) over same sim.
Sim wall time inflated by shared-VM contention (user time ~2.3s for 180 steps).
