# iBOGin Labs: GLB skin-stream audit

A Blender mesh can have more than four influences per vertex. A default
export may silently emit only `JOINTS_0` and `WEIGHTS_0`. Inspect the
**embedded** GLB, not just the source weights:

```sh
python tools/audit-gltf-skin.py --glb /data/character.glb \
  --out /data/skin-audit.json --min-active 5
```

The command exits 2 when the requested active-influence count is absent.
It checks paired, contiguous joint/weight streams, joint bounds, accessor
bounds, vertex counts, weight sums, and active influences. It does not
certify the entire glTF, source-to-export pose parity, or the consumer's
support for additional sets. Sparse accessors are rejected.

On the pinned real-scan candidate, Blender 4.3.2's default export had one
joint set, at most four active influences, and no vertices above four.
With `export_all_influences=True`, the GLB had two sets, up to seven
active influences, and 7,005 of 16,120 exported vertices above four.
Maximum weight-sum error was 1.44e-7. The default export failed the
`--min-active 5` gate; the all-influences export passed it. These are
structural measurements on an experimental candidate, not a realism,
physical, export-deformation, or visual proof. The source scene and GLB
hashes are in `benchmarks/results/human-scan/gltf-skin-streams-20270102.json`.
