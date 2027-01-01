---
name: forge-alive
description: Convert a front-facing six-part flat robot PNG to an animated GLB with the FORGE character compiler.
---

From the forge3d checkout, follow studio/README.md for dependencies.
Run `python studio/alive.py input.png output.glb` with the provided reference
and a fresh output path. The engine reads the pixels and generates both clips.
Do not provide dimensions or pose instructions. On rejection report the input
limitation and preserve the reference. Do not substitute the demo robot.
Report the generated file and distinguish compilation from identity validation.
