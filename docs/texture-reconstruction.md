# Role-aware texture reconstruction (FORGE-TEX/1)

This is the first bounded texture codec experiment, not a complete procedural
material system. It recovers a constant colour or an exact repeating tile where
possible and tries a constant base plus 8x8 block-DCT residuals for other
textures. It also tests exact compressed pixels and source passthrough. The
smallest candidate that passes the role-specific pixel gates is selected.
No candidate is assumed to improve size.

## Try it

```sh
python -m pip install -e '.[texture,dev]'
python -m forge.texture_codec encode input.png --role base_color \
  --out output.fgtx --report fit.json
python -m pytest -q tests/test_texture_codec.py
OPENBLAS_NUM_THREADS=1 python -m examples.fit_flighthelmet_textures \
  path/to/FlightHelmet.gltf --out flighthelmet-fit.json
```

The real-source command expects the pinned CC0 Flight Helmet checkout described
in [glTF inventory](gltf-inventory.md). It verifies the source closure first.
The report in `benchmarks/results/flighthelmet-texture-fit.json` covers three
2048x2048 GlassPlasticMat textures only. No original pixels or encoded assets
are bundled.

## Encoding and gates

FORGE-TEX/1 has a magic, length-prefixed JSON header, main payload and optional
lossless alpha payload. The header identifies shape, role and mode. Modes are
constant RGB, repeating tile, raw RGB with zlib, base RGB plus quantized DCT
residuals, and original PNG bytes. Decoding validates sizes and never loads
pickle. v1 accepts single-frame 8-bit RGB/RGBA PNGs, with a padded 4-megapixel
budget. Authored colour/text metadata locks the source-byte fallback; alpha is
always exact. The source file remains the provenance authority.

| Role | Pixel gate |
|---|---|
| base colour / emissive | sRGB luminance SSIM ≥ 0.98, mean ΔE2000 ≤ 1, p95 ≤ 2, maximum ≤ 8 |
| normal | angular mean ≤ 0.5°, p95 ≤ 2°, maximum ≤ 10°; invalid normals block lossy candidates |
| packed data / metallic-roughness / occlusion | MAE ≤ 1/255, p95 ≤ 3/255, maximum ≤ 12/255 |
| alpha | exact for all roles |

Colour metrics use overlapping strips so SSIM windows cross strip boundaries.
The gate checks decoded texture pixels, not lighting-dependent perceptual
fidelity in a rendered scene. A source-byte fallback can be slightly larger
than the original file because of the FORGE container. Reports list rejected
candidates and the actual total encoded size.

## Measured result and next invention

On the pinned Flight Helmet sample, base colour selected lossless raw pixels:
2,306,649 source bytes → 2,105,482 FORGE bytes. The normal and packed-map
textures selected source passthrough and were slightly larger after the
container. Smaller DCT candidates failed the role gates. This is not a
10 GB → MB result, material reconstruction, or rendered-fidelity proof.

Next, infer editable PBR material graphs (for example, layered leather,
metal and glass) with residual maps where the procedural model cannot
explain the source. Score held-out lighting and view changes, normal-space
response and final target export, not only source pixels. A complete material
must preserve texture coordinates, factors, extensions and provenance.
