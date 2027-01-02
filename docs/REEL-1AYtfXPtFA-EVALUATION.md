# Reel 1AYtfXPtFA evaluation (2027-01-01)

Daniel asked: can this be useful for FORGE?
Source: https://www.facebook.com/share/r/1AYtfXPtFA/ — Kevin Teng AI,
"Claude just killed 3D animation", 56.4s, 1080x1920, uploaded 2026-12-31.
Downloaded with yt-dlp, no Facebook login. Evidence in
`references/reel-1AYtfXPtFA/` (reel.mp4, 56 frames, contact sheet, transcript).

## Verdict
Useful as adapter/reference stack, not as FORGE core. All 5 named tools real.
Skill installed: `~/workspace/custom-skills/forge-external-3d-stack/SKILL.md`
(verified: git ls-remote HEAD for all 4 repos, 2027-01-01).

| Tool | Real? | Licence | Cost | FORGE use |
|---|---|---|---|---|
| Blender MCP (ahujasid/mcp-for-blender) | ~41-43k stars, active | GPL-3.0+ (MIT <=2.3.4) | Free, own keys; Premium $10-60/mo optional | Pattern: agent tools + viewport verification -> FORGE own MCP over recipe compiler. Adapter only |
| BlenderGIS (domlysz) | 10,059 stars | GPL-3.0; OSM data ODbL | Free | Clean-room OSM->procedural city recipe lane |
| Microsoft TRELLIS(.2) | 14,805 stars (v1) | MIT code+weights; some NVIDIA deps non-commercial | Free code, 16-24GB NVIDIA VRAM, Linux | Optional cloud image->prop adapter, reality-gated |
| Mixamo | Adobe, real | Royalty-free in projects; no redistribution/ML training | Free | Already ruled: reference/per-project only (HUMAN-SYSTEM.md) |
| BlenderKit/Blendkit | Real, renamed Blendkit Jun 2026 | Add-on GPL-2.0; assets RF or CC0 | Free plan large; Full ~$3.99/mo | Asset-library pattern; CC0 stock only for shipping |

## Ignore
- "Killed 3D animation" framing: it is Claude driving Blender, the exact
  dependency FORGE exists to surpass. Reel demos are stylised/chibi, below
  FORGE hyperreal gate; no physics/reality scoring shown.
- Comment-"3D" lead magnet: no need, links verified directly.
- Paid tiers (Blender MCP Premium, Blendkit Full): not approved, not needed.

## Take, in priority order
1. FORGE MCP server pattern (typed actions + look/evidence) — model-agnostic.
2. OSM/GIS procedural city import (recipe KB, not baked GB).
3. TRELLIS.2 cloud adapter for props, output reality/contact checked.
4. In-engine CC0 asset/material/HDRI library with per-asset licence badges.
