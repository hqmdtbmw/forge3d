# FORGE cloth beauty macro (2027-01-01)
Beauty tier over the same cloth-fluid sim (`proofs/cloth-fluid/states.json`,
63 torn / 126 residue threads / 553 wet cells / 83 bead cells / 3mm
compression). `src/cloth-beauty.js`: over-under plain weave, cylindrical
thread normals, Kajiya-Kay fibre spec, skin SSS wrap + red bleed + wet spec,
circle-of-confusion DOF. `proofs/cloth-beauty/render.py`: ~14,800 individual
warp/weft thread segments drawn with shadow/body/fibre-highlight strokes,
jitter and alpha variation, fibre fuzz, skin SSS gradient with 9,000 pores,
fine hair, mottling, pressure blush, tear-hole inner shadow, wet darkening,
viscous stain tint, 170 beading droplets with specular + refraction dots,
snagged residue curls, sheen band, DOF blur to edges, vignette, ACES curve,
grain. Hero 1440x1800, timed frames with clock/audit burned in,
`timed-macro.mp4` 3s.
Render wall time inflated by shared-VM contention (user ~20s for 7 frames,
~3s/frame CPU); sim itself unchanged.
Honest gate, inspected full-size: **~7.8/10, 8.5 NOT met.** Weave, wet
darkening, droplets and DOF read macro-real; tear edge still stair-steps at
sim-cell resolution, exposed skin in the hole is flatter than surrounding
SSS skin, residue curls read scribbly at density. Next challenges: sub-cell
ragged tear edge from damage field, hole skin detail pass, residue thinning
by strain, path-traced thread geometry replacing stroke shading.
Tests: cloth-beauty PASS, cloth-fluid PASS.
