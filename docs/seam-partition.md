# iBOGin Labs: non-suppressing seam evidence

The native continuous-contact query counts all candidate contacts. A separate
partition labels an observed garment/body pair as localized only when the
shared-source-edge certificate bounds its within-epsilon proximity throughout
the linear interval. The original counts remain intact. Uncertain events are
never clearance, and inferred anatomy has no shared source IDs: it is audited
separately, both with and without the ownership mask. An incomplete event list,
changed topology, invalid source IDs, or changed input is rejected.

## Measured on the pinned scan

At 120 Hz over 144 linear intervals, with 10 µm proximity and a 2 mm maximum
seam width, the observed jacket had 304,628 contacts and 52 unresolved
pair-intervals. Of those contacts, 15,720 localized to a shared edge and
288,908 remained unclassified. Trousers: 23,512 contacts and 715 unresolved,
none localized. Shoes: no observed-surface candidates. These are pair-interval
counts, not distinct collisions or penetration depths. No contact was removed.
The raw and residual gates both FAIL. Inferred anatomy also failed; the report
preserves its unmasked and ownership-masked counts. The ownership assignment
itself is unverified. This is not a physical, visual, or continuous nonlinear
motion pass.

A second extraction matched localized counts for 15/15 part-interval rows.
It checks extraction/count consistency using the same certificate, not
independent correctness of the certificate. The 460.5 s wall time is for the
host audit, not a visible-frame measurement. Physical timed-instant and
realism remain FAIL. No model was called; no quality or speed comparison to a
frontier AI was measured. The original editable scene was not modified.

## Reproduce

Use the pinned scene preparation in the human-scan documentation and compile
the native library from this checkout:

```sh
c++ -std=c++17 -O3 -shared -fPIC forge/native/continuous_contact.cpp -o /tmp/ccd.so
blender -b -t 2 --disable-autoexec --python-exit-code 1 \
  --python tools/measure-seam-partition.py -- \
  --scene /data/scene.blend --library /tmp/ccd.so --out /tmp/seams-raw.json \
  --start-frame 1 --end-frame 37 --hz 120
# Exit 2 is expected when the contact gate fails; check the report exists.
python tools/summarize-seam-partition.py --raw /tmp/seams-raw.json --out /tmp/seams.json
# Generate the separate extraction with tools/audit-shared-seams.py first.
python tools/verify-seam-holdout.py --scan /tmp/seams.json \
  --holdout /tmp/shared-seams.json --out /tmp/verification.json
```

The checked-in summary binds the raw report, scene, native binary and source
hashes. Rebuilding the binary may change its hash. The source scan and raw
report are not redistributed in this repository.
