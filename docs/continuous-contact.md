# iBOGin Labs: continuous contact on piecewise-linear scene motion

The native query builds swept triangle AABB trees and checks candidate pairs
with adaptive time subdivision. At each midpoint, exact triangle distance
(up to floating-point error) is compared with a bound from the maximum
vertex speeds. An interval that cannot be separated within the depth budget
is **unresolved**, not clear. An observed distance within epsilon is reported
as proximity, not necessarily penetration. Counts are per triangle pair per
interval, not unique physical collisions.

The backend is explicitly compiled; importing the Python module never builds
or downloads anything. The provided build command targets a Unix-like C++
toolchain. The source is included in the Python package.

```sh
c++ -std=c++17 -O3 -shared -fPIC forge/native/continuous_contact.cpp -o /tmp/forge-ccd.so
blender -b -t 2 --disable-autoexec --python-exit-code 1 \
  --python tools/measure-continuous-scan.py -- \
  --scene /data/scene.blend --library /tmp/forge-ccd.so --out /data/contact.json \
  --start-frame 1 --end-frame 37 --hz 120 --depth 8
```

The tool triangulates the rest mesh once in the same order for every pose,
disables underbody visibility masks on a separate audit copy, and checks
jacket, trousers and shoes independently. It binds the report to the scene,
implementation and native binary hashes. Exit 2 means the linear-motion
proximity gate failed. The event list is bounded, but the full candidate,
contact and unresolved counts are retained. A truncated event list is not a
complete witness list.

The query assumes vertices move linearly between samples. Blender's actual
skin/animation interpolation may be nonlinear, so a clear result does not
certify the true continuous trajectory. Increase sampling or add a verified
nonlinear motion bound before making that claim. This does not certify cloth
dynamics, anatomical identity, visual realism, physical timing or export.


A static cross-check against Blender's independent BVH can be run with:

```sh
blender -b -t 2 --disable-autoexec --python-exit-code 1 \
  --python tools/verify-continuous-parity.py -- \
  --scene /data/scene.blend --library /tmp/forge-ccd.so --frame 10 \
  --out /data/static-parity.json
```

The native adapter rejects empty geometry and tolerances below its coordinate
precision guard. Rebase large-world coordinates into a local frame. Static
agreement is a cross-check, not a proof of the linear or nonlinear algorithm.

## Pinned scan run: failure, not a proof

On the #103 candidate, 144 intervals at 120 Hz returned 123,299 jacket,
246,880 trouser and 162,035 shoe proximity pair-intervals within 10 µm.
There were also 5,478 / 9,797 / 5,950 unresolved pair-intervals respectively.
These are **not unique collisions**. The linear-motion gate exited 2. The
independent static Blender BVH cross-check at frame 10 found 2,867 intersecting
pairs; the native query missed none in that check. The full host run took
156.7 seconds, not a visible-frame or physical timing measurement.

See `benchmarks/results/human-scan/continuous-contact-20270102.json` for
per-interval counts, bounded witnesses, hashes and the fail-closed status.
To compact a rerun:

```sh
python tools/summarize-continuous-contact.py \
  --raw /data/contact.json --parity /data/static-parity.json \
  --out /data/contact-summary.json
```

The measured native library was built with Debian c++ 14.2.0 using the command
above on Linux x86_64 (9 logical CPUs available). The 156.7 s figure is a
single host diagnostic, not a benchmark of physical display latency. The
summary preserves the full-report SHA-256 and all interval counts but only
two witnesses per part/interval; rerun the raw command for complete bounded
witness lists. A matching static check does not establish nonlinear motion.
