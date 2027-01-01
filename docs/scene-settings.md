# Scene camera and environment round trips

A semantic graph may include an optional `settings` object:

```json
{
  "camera": {
    "position": [2, 1, 4], "look_at": [0, 0, 0], "up": [0, 1, 0],
    "fov_deg": 40, "width": 640, "height": 360
  },
  "environment": [0.5, 0.5, 0.5]
}
```

Environment values are nonnegative **linear radiance**, not sRGB. Camera
vectors must be finite and the view and up directions independent. An absent
camera is fitted to bounded subjects, and an absent environment defaults to
the engine's unit sky. Explicit API overrides take precedence. The settings
are included in the graph source hash, but changing them does not rebuild
geometry or material artifacts. Graphs without settings retain their previous
source identity.

Atomic patches use `node: "$scene"` and `path: ["camera"]` or
`["environment"]` with `op: "set"` or `"remove"`. Removal restores the
default. The scene action bridge records brightness changes; the repair
reconciler records the actual camera and exposure returned by the engine.
These values survive a clean recompile and are not hidden in a renderer-only
side channel.

```sh
# Requires the engine lane's repair and render implementations:
python -m forge.measure_settings_seam --runs 100 --json settings.json
```

The measured scope includes real auto-camera, a 2-spp 24×18 preview, exposure
repair, and semantic reconciliation with clean verification. It is a small
compiler integration diagnostic, not display latency, an image-quality proof,
or a frontier-model comparison. The report includes every sample and confirms
that geometry was reused.
