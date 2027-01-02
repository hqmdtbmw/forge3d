# iBOGin Labs: new observed-human visit shot

This is a new composition, **not** a physical timed proof or an approved human
performance. The scene combines a different photographed person and a
professionally authored, editable 3D set. The set is **Pawn Shop** by James and
Rico / Poly Haven (CC0); the observed person is **HSR0015-Body-009**, Digital
Reality Lab / Human Scan Repository, HSRD-100 (CC BY 4.0). The latter is a
single captured pose. No endorsement is implied. We changed the staging,
lighting, camera and approximate surface partition. We did not create the
original set or infer the person's hidden anatomy.

- [Set and license](https://blog.polyhaven.com/pawn-shop-scene-file/)
- [Scan and license](https://huggingface.co/datasets/digitalrealitylab/HSRD-100)
- [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)

The source assets are not committed. The manifest pins the scan archive,
set archive, and every named extracted file. A changed upstream archive fails
closed. The set's auxiliary mist/depth layers are not rendered. A
shot-specific frustum cull hides distant set objects; it is not certified
pixel-equivalent to the original set. The scene has a new camera and a
separate fill light. Source images are textures, not a pre-rendered
background. The new scene uses all source scan faces, split by **heuristic**
labels; it does not reconstruct a hidden body or fully separate hair and
garments. Shared source IDs and UVs are retained. A small continuous
source-space breathing and head-nod field is a candidate animation, not
validated motion capture or a physics pass.

## Reproduce

Use the official Blender 4.3.2 Linux build, with CPU OpenImageDenoise support,
for the full render. The distribution checksum is
`4da1c956673c0485e63054e563ee69198cc8f80d8157dd7592dffc8a6a5592e6`.
Keep the downloaded assets outside the checkout. The output scene references
that asset directory; keep it alongside the scene when opening it.

```sh
python tools/fetch-observed-station.py --out /data/visit-assets
python tools/run-observed-station.py --blender /path/to/blender \
  --assets /data/visit-assets --out /data/visit-new --threads 8
/path/to/blender -b -t 4 --disable-autoexec --python-exit-code 1 \
  --python tools/audit-observed-station.py -- \
  --scene /data/visit-new/scene.blend --out /data/visit-motion.json
```

For an **internal diagnostic only**, `--preview` selects 960×540, 12 samples,
a texture limit and no denoising. It must not be used as full-quality or
timed-instant proof. The full path uses 1920×1080, 64 Cycles samples, original
textures and OpenImageDenoise. The renderer first writes a full linear
multilayer EXR with albedo, normal and vector passes; a separate Blender
process applies OpenImageDenoise and saves the AgX PNG. This avoids running
the denoiser while the large set remains resident. The raw and denoised EXRs
are retained and hash-bound. Its receipt records host process/build/render time,
hashes, source face counts, camera bounds and the exact source attribution.
These are not first-visible-frame measurements. The independent audit samples
seams, edge strain, movement and framing; it does not validate anatomical
motion, collision freedom, independent visual quality or physical capture.

The physical timed-instant, independent realism, full separability, frontier
comparison and energy gates remain **FAIL / UNMEASURED**. A fresh visible
clock/log capture with calibrated physical timing and independent review is
still required. No score is inferred from a test pass.

## Fresh measured candidate, 2 January

The [full 1920×1080 render](../benchmarks/results/observed-visit-20270102/diagnostic-render.png)
is a **diagnostic candidate, not a FORGE proof**. It uses a different scan and
set from the rejected walking scene. Its original, unmodified PNG hash is
`8ec63938740b8646abf9264efb569dec3b726f9f0e23009f1d38882f66a88e49`.

One host run: render process 301.508 s; separate denoising/export process
19.013 s; total 320.867 s. This is not a 20-run cohort or a physical
first-visible-frame measurement. The physical timed-instant gate is **FAIL**.
No clock or run log was physically captured on a display. No frontier-model
comparison or energy measurement was made.

The [motion audit](../benchmarks/results/observed-visit-20270102/motion-audit.json)
sampled eight frames: source seams matched
exactly and all sampled vertices stayed in frame. Maximum sampled displacement
was 14.91 mm, worst p99 edge ratio 1.0299. These are geometry diagnostics, not
validated anatomy, cloth, contact or motion. The visual review remains
**unapproved**: the source scan's face and garment shading do not establish a
living character, and grounding and scene-light integration still need
independent review. No 8/10 claim is made.
