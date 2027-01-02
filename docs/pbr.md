# Physically based materials

`forge.render.pbr` gives the path tracer the glTF 2.0 metallic-roughness
material model, so what FORGE renders and what it exports as GLB are the same
material.

```json
{"albedo": [0.98, 0.78, 0.34], "metallic": 1.0, "roughness": 0.25}
```

A material with no `metallic` and no `roughness` stays exactly Lambertian, so
every existing scene and analytic reference is unchanged.

## The model

    f = m * f_metal(F0 = base) + (1 - m) * [ f_spec(F0 = 0.04) + f_diffuse ]

- **Specular:** GGX microfacets (alpha = roughness squared), height-correlated
  Smith masking, Schlick Fresnel.
- **Multiple scattering:** single-scattering GGX drops light that bounces
  between microfacets more than once. On a fully rough white metal that is more
  than 25% of the light (measured from the tables: average single-scattering
  albedo below 0.75), so rough metal renders too dark. A compensating lobe
  (Kulla and Conty 2017) puts it back, with the colour shift real metals show.
- **Layering:** the diffuse layer under the dielectric coat only receives the
  light the coat didn't reflect, weighted so the layer as a whole reflects
  exactly what came in.
- **Tables:** the albedos these terms need are computed once (about 2 s) and
  cached on disk, keyed by the source file, so a model change never reuses
  stale tables.

## Sampling

Each bounce draws one direction from a mixture of two strategies, each chosen
in proportion to the energy it carries toward the current view:

1. **Specular:** a visible-normal sample (Heitz 2018). When the reflected
   direction would point below the surface, it is redrawn from the
   multiple-scattering shape, which is where that light really goes. Without
   this, 10–16% of samples on rough metal carried zero weight.
2. **Diffuse:** drawn from the tabulated shape of the diffuse layer.

The weight is the full BRDF times cosine over the full mixture pdf, so the
estimate is unbiased for the whole material.

Measured on 300,000 samples per point, white base colour, metallic 0 and 1,
15 roughness values and 7 view angles: reflectance within 0.45% of 1 everywhere.
Before redrawing and energy-share sampling, a fully rough metal sample ranged
from 0 to 1.4 and a near-mirror at grazing angles produced samples up to 25×
the mean; after, rough metal samples stay within 0.5–1.4 with none at zero.

## Gates (`tests/test_pbr.py`, `forge.bench`)

| gate | what it proves | result |
|---|---|---|
| white material, 12 metallic/roughness pairs × 4 angles | energy conservation | within 0.8% of 1 (measured worst 0.45% on a denser grid) |
| importance sampling vs brute-force integration, coloured base | the sampler is unbiased | within 2% |
| f(a, b) = f(b, a) | reciprocity | to 1e-6 |
| white PBR sphere in the white furnace, path traced | end to end | within 1% |
| `furnace-white-pbr` benchmark scene | interreflection between PBR surfaces | PASS, score ~92, PSNR 36.5–37 dB at 512 spp |
| scene JSON and GLB round trip | the material survives export | exact; Lambertian is marked so it comes back Lambertian |

## Where it plugs in

- **Typed edits:** `forge.act` understands gold, silver, copper, chrome, metal,
  shiny, glossy, polished, rough and matte. A new colour keeps the finish.
- **Perfection loop:** metals are allowed base colours up to 0.98 (silver is
  ~0.97); diffuse surfaces keep the 0.03–0.9 range. Clamping keeps
  metallic and roughness.
- **GLB:** metallic and roughness factors are exported and read back.
- **Runtime bake:** stores light per surface point, which is only right for
  matte surfaces, so it refuses scenes with PBR materials instead of showing
  them wrong. Those scenes use the film target until the runtime gets
  view-dependent (prefiltered) reflections. **UNVERIFIED** until then.

![PBR showcase](../examples/pbr/showcase.png)

`python -m forge.perfect examples/pbr/showcase.json --budget 200 --out showcase.png`:
chrome, gold, glossy red and rough copper; the engine placed the camera and set
the light itself, and rendered 256 samples per pixel to reach 1.4% noise in 55 s
on 4 CPU cores. The environment is uniform, so the metals show the other balls
and the ground rather than a sky.
