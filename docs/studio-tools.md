# iBOGin Labs: typed local studio tools

Start the local, newline-delimited MCP-style JSON-RPC server:

```sh
python -m pip install -e '.[dev,blender]'
python -m forge.studio_mcp --workspace /path/to/private/forge-studio --blender blender
```

The client initializes, calls `tools/list`, then calls the named tools.
No request accepts a filesystem path, shell command, Python snippet or
user-selected Blender executable. The server owns the workspace and the
configured Blender executable. The protocol is local; do not expose this stdio
process as an unauthenticated network service.

| Tool | Result |
|---|---|
| `forge_studio_open` | Compile a scene and validate uploaded hash-keyed blobs, then create a journal. |
| `forge_studio_seed` | Create an editable visual-hull seed from base64 PNGs, retaining source bytes and evidence. |
| `forge_studio_rgbd` / `forge_studio_rgbd_verify` | Fuse calibrated registered RGB-D frames and independently rebuild the pinned surface. |
| `forge_studio_seed_verify` | Rebuild the seed from pinned source images and check its original revision. |
| `forge_studio_inspect` / `forge_studio_node` | Page semantic IDs or inspect one node; oversized node payloads are explicitly summarized. |
| `forge_studio_edit` | Apply a revision-checked atomic batch, including ordered input-list edits. |
| `forge_studio_rig_fit` | Fit supplied landmarks and optionally seed skin weights. This is not anatomical inference. |
| `forge_studio_garment` | Validate separate fabric panels/seams and create a garment binding. |
| `forge_studio_render` | Run the fixed Blender backend; optionally compare a supplied, aligned PNG with fixed gates. |
| `forge_studio_verify_pose` | Compare canonical and imported skinned PBR renders at one time, with a wrong-time control. |
| `forge_studio_export` / `forge_studio_read` | Verify an editable GLB and retrieve immutable artifacts in bounded chunks. Export profiles include `static_pbr`, `character`, and `character_pbr`. |

Rig and garment nodes must be reachable from a valid world. Without
`attach_operations` the builders return an explicit proposal, not a committed
revision. Supply attachment operations to add the character or update its
ordered inputs in the same atomic transaction. The kernel validates all
bindings and rejects stale revisions. Structural input-list requests are stored
as content-addressed operation evidence and imported as a verified kernel
receipt.

Example tool arguments (the IDs and revision are returned by `open`):

```json
{"project":"<32 hex>","revision":"<64 hex>","operations":[
  {"op":"set_parameter","node":"material","path":["albedo"],"value":[0.2,0.4,0.8]}
]}
```

The image seed accepts registered orthographic views only. It cannot recover
unseen concavities, materials, identity, anatomy or motion. Render comparison
requires matching camera, lighting and resolution; an image score is not a
physical capture. PBR rendering and static GLB export support only their
explicit profiles. Physical timed-instant, realism and frontier comparison
remain unpassed or unmeasured. Chunked artifact reads verify the whole stored
hash before returning bytes; the default upload budget is 12 MiB.
