# FORGE challenge registry

One JSON file per lane, named by its id prefix: `ENG.json` is the engineering
lane (render, runtime, physics, animation, capture scoring, export). Other
lanes add their own file with their own prefix (for example `CMP.json` for
the compiler lane) and never reuse another lane's prefix.

Each challenge has `id`, `area`, `challenge`, `why_hard`, `solution`, `gate`
(a measurable pass/fail test), `evidence` (what has to exist before the gate
can be judged) and `status`. Statuses are defined in each file. Nothing is
`PROVEN` until it is scored against real captured evidence, and a `PROVEN`
entry needs an `evidence_ref` to the scored report in the repo.

Check it with `python -m forge.challenges`. It fails when the ENG lane has
100 or fewer challenges, when an id repeats across any files, when two
challenges say the same thing, or when a field or status is wrong. CI runs it.

The physical footage gate, `ENG-001`, is `FAIL` until a real ball-drop video
is scored by `python -m forge.capture.drop`.
