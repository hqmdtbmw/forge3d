# FORGE — Upstream Licences and Architectural Solution

Date: 2027-01-01. Engineering summary, not legal advice. Licence names are quoted;
obligations are paraphrased. Verify against the licence texts before any public release.

## Provenance and clone state (honest record)

- `~/workspace/forge3d/upstream/bob` — present, checked out. `LICENSE`, `README.md`,
  `docs/FAQ.md` read as plain text.
- `~/workspace/forge3d/upstream/sculta` — present, checked out. `LICENSE`, `README.md`,
  `AGENTS.md`, `ROADMAP.md`, `Cargo.toml`, `llms.txt`, `docs/BENCHMARKS.md` read as plain text.
- `~/workspace/forge3d/upstream/opensculpt` — **absent/partial**: the clone command was
  terminated after Bob and Sculta checked out; no readable openSculpt tree was present at
  study time. Per the safety constraint on that result, nothing from any clone was run,
  built, imported, installed, or opened in an editor, and no git/package commands were run
  inside cloned content. openSculpt facts below are **web-sourced** (its public GitHub page,
  crawled 2027-01-01) and **unverified against source**. Re-verify from its `LICENSE`,
  `NOTICE.md`, and `THIRD_PARTY_NOTICES.md` once a clean clone exists.

## Per-repo licence

### Bob — `Bndrwe/bob` (local LICENSE read)

- **Licence: MIT License**, copyright 2026 Andrew.
- Allows: use, copy, modify, merge, publish, distribute, sublicense, and sell copies,
  including commercially, and permits others to do the same.
- Obligations: include the copyright notice and permission notice in all copies or
  substantial portions. No copyleft: derivatives and larger works may be proprietary.
- Warranty: none ("AS IS"); no liability.
- FORGE consequence: Bob code, language design, and docs may be copied, adapted, vendored,
  or reimplemented and shipped commercially (open or closed) with attribution notices kept.
  Note the build toolchain is a separate question: Bob is written in Rattle
  (`anthropics/rattle`, per its README) — Rattle's own licence governs that toolchain if
  FORGE ever builds with it; it does not restrict Bob's MIT code. Optional side binaries
  (`bob-gpu`, `bob-fbx`, Metal/CUDA builds) and Python tools in `tools/` should each be
  licence-checked file-by-file before vendoring, since a repo-level MIT file does not prove
  every bundled asset/font/texture is MIT.

### Sculta — `wrong-nebula/sculta` (local LICENSE read)

- **Licence: MIT License**, copyright 2026 wrong-nebula and Sculta contributors.
  `Cargo.toml` also declares `license = "MIT"`, version 0.6.0.
- Allows / obligations: identical in effect to Bob — full commercial use, copy, modify,
  merge, sublicense, sell; keep copyright + permission notices; no copyleft; no warranty.
- FORGE consequence: Sculta-Pipe language, kernel, exporters, MCP design, GBNF grammar,
  benchmarks, and docs may be absorbed directly with attribution. Same per-asset caveat:
  check `assets/`, fonts, example models, and the optional crates (`sculta-print`,
  `sculta-cad`, `sculta-sheet`, `sculta-fem`, server/wasm) plus any third-party Rust
  dependencies (via `Cargo.lock`) before redistribution; MIT at the root does not launder
  a differently-licensed dependency.

### openSculpt — `ig-shadow-walker/openSculpt` (WEB-SOURCED, unverified against source)

- **Licence: GNU General Public License v3.0 or later (GPL-3.0-or-later)**, per its GitHub
  licence badge/metadata and README "Licence" section. README states the reason: the engine
  is a modified part of SculptForge, which carries that licence; `NOTICE.md` describes the
  changes and `THIRD_PARTY_NOTICES.md` names everything else bundled. Both files must be
  read before any reuse decision is final.
- Allows: use, study, copy, modify, and redistribute, including commercially (selling GPL
  software is permitted), and output produced by running it is the user's — the README
  states this explicitly, and that running its CLI/MCP server from another program does not
  change that program's licence.
- Obligations (copyleft scope): if FORGE **distributes** a work that is based on / combined
  with openSculpt code (e.g. shipping its library/engine inside FORGE, linking its WASM
  core into a FORGE binary, or copying its source into FORGE), the whole combined work must
  be licensed GPL-3.0-or-later, with corresponding source available to recipients, licence
  text and copyright notices preserved, changes marked, and no additional restrictions.
  Private/internal use without distribution does not trigger source-disclosure duties.
  Patent grant and anti-tivoization terms of GPLv3 apply to distributed covered works.
- FORGE consequence: openSculpt is the one upstream that cannot be silently merged into a
  closed or differently-licensed FORGE core. It is fully usable through the adapter and
  GPL-distribution paths below; its *ideas* (brush taxonomy, workflow, file layout) are not
  copyrightable expression and can be reimplemented clean-room, but its code, WASM engine,
  skill text, and example assets must not be copied into a non-GPL FORGE.

## FORGE architectural solution

Three layers, so licence boundaries are structural rather than remembered:

1. **Clean-room unified core (FORGE's own licence, Daniel's choice).**
   One FORGE language/scene IR, kernel, renderer, and agent loop written by FORGE.
   Bob and Sculta (both MIT) may be directly absorbed into this core — code included —
   with their notices preserved in a `THIRD_PARTY_NOTICES` file and per-file attribution
   where code is copied substantially. openSculpt contributes **specification-level**
   knowledge only here: capability lists, brush/tool names as functional vocabulary,
   workflow patterns, and test expectations, reimplemented from scratch. No openSculpt
   source, WASM, skill text, or assets enter the core. This keeps the core free to be
   MIT/Apache/proprietary as Daniel decides, and keeps a future licence change possible.
2. **Separate-process adapters (optional, runtime-detected).**
   FORGE invokes upstream tools as independent programs over CLI/MCP/file exchange
   (`.pipe`/script in, GLB/PNG/JSON out) when they are present on the user's machine:
   `bob`/`bob-gpu`/`bob-fbx`, `sculta`/`sculta-mcp`, `opensculpt` CLI/MCP. This is
   arm's-length aggregation, not linking: FORGE ships no upstream binary by default,
   bundles no GPL code, and degrades gracefully to core-only operation. For openSculpt
   this matches its own README position (running its CLI/MCP from another program does
   not relicence that program) and standard GPL aggregation practice. Adapters must
   exchange data through documented file/JSON formats, never through shared-memory or
   in-process FFI into GPL code.
3. **Optional GPL-compliant distribution path.**
   A separate, clearly-labelled FORGE edition (e.g. `forge-gpl`) may bundle/embed
   openSculpt (and any other GPL components such as Blender/OpenSCAD bridges) and is
   distributed wholly under GPL-3.0-or-later with full corresponding source, notices,
   and change logs. This is the route if Daniel wants openSculpt's actual sculpting
   engine inside the product rather than beside it. MIT components (Bob, Sculta) are
   GPL-compatible and can be included in that edition with their notices intact.
   The two editions share the clean-room core; only the GPL edition links GPL code.

Supporting hygiene, all editions: an SBOM/`THIRD_PARTY_NOTICES` generated from actual
vendored files (not repo-level assumptions), per-asset licence checks for fonts/textures/
example models, no trademark use of upstream names to imply endorsement, and a release
checklist item that re-reads `LICENSE`/`NOTICE` files at the pinned upstream commit —
licences can change between versions, and openSculpt's are not yet source-verified.
