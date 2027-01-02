# iBOGin Labs: collision ownership, not visibility masking

The scan supplies observed skin (face/hands and other segmented skin). The
under-clothing body is an inferred CC0 template. Treating the full inferred
head and hands as physical truth produces duplicate contact against the
observed skin. Conversely, disabling every hidden body surface would conceal
real clothing/body collisions.

The diagnostic checks three representations separately:

1. The **raw** full inferred-body audit remains in the #105 report.
2. The **owned inferred** collider retains only the explicit
   `Under-clothing visibility` source-ownership mask. All garment visibility
   masks and the shod-feet mask are disabled, so inferred torso and feet
   remain checked even if visually hidden.
3. The **observed scan skin** collider is checked independently against each
   garment. It is not replaced with inferred head or hands.

This is a hypothesis about surface ownership, not an identity or coverage
certificate. The segmentation, neck/wrist/ankle boundaries and shape
correspondence require independent review. The raw audit cannot be erased
or converted to a pass. Both the semantic and raw gates must be reported.

```sh
blender -b -t 2 --disable-autoexec --python-exit-code 1 \
  --python tools/measure-semantic-contact.py -- \
  --scene /data/scene.blend --library /tmp/forge-ccd.so \
  --raw-summary /data/contact-summary.json --out /data/semantic-contact.json
```

Build the native library and raw summary as described in
[continuous-contact.md](continuous-contact.md). The tool binds the scene,
library, sample rate and depth to the raw report. It preserves per-interval
counts for both semantic surfaces and reports unresolved intervals separately.
All results assume linear motion between samples. Exit 2 means at least one
linear gate failed; exit 3 means coverage remains unverified even if both
linear gates are clear. Neither is physical or visual proof.

## Measured 144-interval result

On the same #103 scene, the owned-inferred contact pair-intervals were
27,618 jacket / 230,080 trousers / 176,497 shoes. Observed-scan-skin
pair-intervals were 304,628 / 23,512 / 0. Unresolved pair-intervals were
900 / 9,077 / 6,528 for owned inferred and 52 / 715 / 0 for observed skin.
The semantic and raw gates both **FAIL**. The single host run took 164.1 s.
Counts include potential touching at source seams; they are not unique
penetrations and must not be compared as a simple subtraction from the raw
audit. Source-adjacent seam contact needs a spatially bounded, independently
checked witness policy, not blanket suppression.

The [numeric evidence](../benchmarks/results/human-scan/semantic-contact-20270102.json)
retains every interval's counts and hashes the raw report. To reproduce the
compact result from a full run:

```sh
python tools/summarize-semantic-contact.py \
  --raw /data/semantic-contact.json --out /data/semantic-summary.json
```
