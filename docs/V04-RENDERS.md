# FORGE v0.4 renders — measured, inspected full-size

Scores are honest inspection of actual pixels (geometry/material/light/
physics/camera, each /2). Wall times are shared-VM contention (parallel
lanes + one VM restart killed the first mechanism final); user CPU is the
comparable cost. No commit made in this lane.

| Frame | Size / spp | Score | Cost |
|---|---|---:|---|
| `proofs/v04/mechanism-final.png` | 1920x1080, spp16, bounces4 | **8.8/10** (1.8/1.8/1.7/1.7/1.8) — up from 8.5, short of 9 | trace 413s wall-contended, user 231s |
| `proofs/v04/rain-final.png` | 1920x1080, spp8, bounces3 | **8.2/10** (1.6/1.7/1.7/1.6/1.6) — beyond 8.0 | trace 646s wall-contended, user 249s |
| `proofs/v04/director-after.png` | 1920x1080, spp16, bounces5 | **8.1/10** (1.6/1.6/1.7/1.7/1.5) — up from 7.0 | trace 440s wall-contended, user 157s; director 42->0 defects, detector 21->100 |

## What changed

- Mechanism (`scenes-bob/mechanism-v04.pipe`): socket ring enlarged/thickened
  and shifted proud of the nut face so the 12-point grip reads; assembly
  lowered to true hex-flat contact (handle angle re-solved so the small ring
  still rests on the plate); small ring flattened/widened (forged, not
  eyebolt); washers thicker, darker, more bevel/tilt (stamped, not paper);
  plate grain finer with rough_var/dirt cut (cloud mottling gone); marking
  reads "24" correctly; Allen key + deep socket fill the right plate.
  Remaining: small ring still loop-like, Allen key flat, tip button, shavings
  partly stick-like — the honest gap to 9.
- Rain (`scenes-bob/rain-drain-v04.pipe`): car closer with tapered
  glasshouse, roof, wheel arches/hubs, bumper, segmented taillights; cafe
  interior depth (tables, chairs, menu boards, pastry glow, panelled back
  wall, clearer glass); grate moved up-frame, enlarged, wet-iron with bright
  worn bar tops; slab/curb clearcoat cut (sheen controlled); exposure up.
  Remaining: CAFE sign still mirrored, grate small in frame, car rear still
  slab-sided in fog.
- Director (`src/perfection.js`, `src/materials.js`): slot solver now rewards
  foreground + quadrant coverage (foreground no longer empty); camera solver
  targets el30/az24 closer (was el42/az8 top-down); plate canon smaller;
  compiled wrench is a forged chamfer-section handle with a true 12-point
  socket head shifted proud of the nut; brass aged/desaturated with gear hub;
  oil is five irregular alpha lobes, not an ellipse; chrome roughness up
  (no blown slab); washers galvanised, not mirror. Remaining: shavings read
  as white hooks, bolt tip flat disc, gear teeth toy-crisp.

## Tests

perfection (42->0, determinism, generic intent) pass after every solver
change. Preview iterations: mechanism r1-r4, rain r1-r2, director r1-r2 at
960x540, each inspected before finals.
