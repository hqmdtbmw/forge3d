# FORGE is for everything: compile, distill, run anywhere (v0, measured)

One FORGE source compiles to film, video, interactive runtime and export
formats, and foreign assets are rebuilt natively at a fraction of their size.
Every claim below is a number from a command you can re-run, and every place
it breaks is written down, because the law says prove it or invent past it.

Measured on: Intel Xeon @ 2.10 GHz, 4 threads, no GPU, numpy 2.5.3 (this is a
cloud CPU, not yet the named cheap device; see "What only Daniel can do").

## 1. Semantic distillation: foreign asset in, native recipe out

```
python examples/distill/make_assets.py build/assets
python -m forge.distill build/assets/props.obj --report report.json
```

Each part of the mesh is recognised before it is stored. A sphere or box
becomes that primitive, exact and infinitely smooth, however many triangles it
arrived as. Anything not recognised is kept as a compact quantised mesh, so
nothing is dropped. Quality is measured against the original: surface
deviation sampled over the original triangles, and noise-free renders of both
from three views (SSIM, CIEDE2000). The gate fails if quality moved, whatever
the ratio.

| Input | Bytes in | Bytes out | Smaller by | Triangles in | Quality vs original | Gate |
|---|---|---|---|---|---|---|
| props.obj (ball, crate, marble) | 6,158,412 | 319 | ×19,305 | 177,584 | SSIM 1.0000, ΔE 0.000 | PASS |
| props at 4× density | 110,240,411 | 318 | ×346,668 | 2,859,776 | SSIM 0.9999, ΔE 0.001 | PASS |
| rock.obj (scanned-looking) | 278,943 | 40,504 | ×7 | 8,832 | SSIM 1.0000, ΔE 0.000 | PASS on quality, **breaks on size** |

**Geometry fidelity vs full-asset fidelity.** The report keeps them apart.
The source inventory lists everything in the OBJ and its .mtl (materials,
texture coordinates, authored normals, smoothing groups, texture maps) and a
fingerprint of the source files. Material colours (Kd) are imported and the
original is rendered with them, so a material-only change changes both the
fingerprint and the comparison. Any feature v0 doesn't import yet is listed,
and full-asset fidelity then reports UNVERIFIED and fails: a geometry PASS
never certifies the whole asset.

**Where it breaks, stated plainly.** The props win is the best case: the
parts really are spheres and a box, so the recipe is exact. Real game assets
are mostly organic shapes (the rock), textures, materials, rigs and
animation, and 10 GB game installs are mostly textures and audio, which v0
doesn't ingest at all. On the rock, v0 keeps quality but only gets ×7.

**Inventions to get past it (next PRs):**
1. *Displacement recipes*: fit base primitive + procedural detail (noise
   octaves, erosion) whose parameters reproduce the surface within the gate.
2. *Texture distillation*: replace bitmaps with fitted procedural materials
   where the Reality Score can't tell them apart; keep residuals compressed.
3. *Part grammar*: recognise cylinders, tori, extrusions, CSG and repeated
   instances (the CRR solids compiler merged in #4 is the target language).
4. *glTF/FBX/USD importers* with materials, rigs and animation.

## 2. Universal compile: one source, every target

```
python -m forge.compile examples/perfect/rubbish.json --out build/
```

The source (816 bytes) is first repaired by the perfection loop, then compiled:

| Target | Output | Measured |
|---|---|---|
| film | converged path tracing, 512 spp | 9.5 s at 160×120; the quality reference |
| runtime | light baked into the recipe, 1 ray per pixel; a loadable package in `runtime/` (scene.json, meta.json, bake.npz) | **34 KB package, 134–136 fps at 160×120, 34 fps at 320×240**, vs film SSIM 0.989, ΔE 0.33: invisible |
| video | 48-frame turntable from the runtime, H.264 via ffmpeg | an unseen view vs path tracing: SSIM 0.990, ΔE 0.28: invisible |
| export | GLB 2.0 (`python -m forge.export`) | round trip SSIM 0.993, ΔE 0.72, colours exact |

![film](../examples/perfect/compiled-film.png) ![runtime](../examples/perfect/compiled-runtime.png)

*Left: film (512 spp path tracing, 9.5 s). Right: runtime (baked, 1 ray per pixel, 7 ms).*

**Why the runtime holds quality on a cheap CPU.** For static diffuse scenes
the light leaving a surface doesn't depend on the viewer, so all the bouncing
is computed once at compile time and stored as a small function on each
surface. The device only does one ray and a lookup per pixel, from any
viewpoint (the unseen-view video check proves that).

## 3. Quality-preserving degradation: weaker device, invisible difference

The runtime can render fewer pixels and upsample. Only options that stay
invisible against film (ΔE ≤ 1 and SSIM ≥ 0.98) are allowed:

| Pixel scale | fps (160×120) | SSIM | ΔE | Allowed |
|---|---|---|---|---|
| 1.0 | 136 | 0.989 | 0.33 | yes |
| 0.75 | 189 | 0.955 | 0.67 | no: visible |
| 0.5 | 328 | 0.952 | 0.82 | no: visible |
| 0.35 | 437 | 0.936 | 0.98 | no: visible |
| 0.25 | 464 | 0.888 | 1.41 | no: visible |

**Where it breaks:** plain upsampling softens silhouettes, and SSIM catches it
even though colour error stays low. So today the only invisible degradation is
none. **Invention to pass it:** the recipe is analytic, so edges can be
resolved exactly at full resolution (coverage from the primitive itself) while
shading is computed at low resolution; that turns every row above into a
candidate.

## 4. Runtime scope, honestly

The bake covers spheres on a ground plane under a uniform sky, Lambertian.
Moving objects and lights, glossy materials, boxes and meshes are refused for
the runtime target rather than faked. Next: dynamic relighting via baked
transfer functions, glossy lobes, and the box/mesh/CRR-solid bake.

## What only Daniel can do

- Name the cheap reference device (a specific phone or laptop) so fps can be
  measured on it, not on a cloud CPU.
- Provide a real asset from another engine (a game model you have rights to)
  so the distillation gate runs on real data, not generated props.

## Semantic parts (benchmark law, Jan 1)

Every distilled part keeps its source name and stays separate: body parts,
garments, accessories and materials are never baked into each other. An open
surface, such as a garment band, is never turned into a solid even when its
vertices lie exactly on a sphere, because only a watertight shape can become a
solid primitive. `forge.parts` removes, swaps and recolours one part and proves
every other part is byte-for-byte unchanged. `python -m forge.law` runs the
clothes-off-body check on a layered test character: the shirt comes off and a
jacket goes on with the body untouched.
