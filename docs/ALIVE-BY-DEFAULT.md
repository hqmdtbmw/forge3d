# Alive by default — the bare minimum

Daniel's primary lesson, 1 Jan 2027, from the wet-nylon Short
(`docs/YT-AZ39ELgQkec-EVALUATION.md`): the lesson is not only cloth
tearing. **Everything generated or made in FORGE is alive by default.**
That is the bare minimum. Not something you need technical know-how or
skills to achieve. Just a single command.

## The law

- Every material, object, character and environment FORGE makes gets
  life automatically, classified by what it is made of.
- Universal channels on everything: **micro-motion, physics response,
  wetness behaviour, wind response, ageing, interaction.**
- Kind channels on top: characters breathe, sway, blink, shift gaze;
  cloth flutters, wicks, can tear; water flows and ripples; vegetation
  sways and grows; fire flickers and consumes; metal vibrates, heats,
  oxidises; stone settles, darkens wet, weathers, mosses; glass beads
  and condenses; wood creaks, swells, silvers. Lights flicker like real
  sources. Air itself moves: wind, humidity, temperature, dust.
- No two things share a phase: nothing breathes in lockstep.
- Amplitudes are small and physical. Alive is not wobbling jelly; a
  stone's life is sub-millimetre and seasonal, a banner's is centimetres
  and hertz. Material truth sets the scale.

## Single command

```
forge make "a living valley"     # or "make me a game", "rain street", anything
forge alive scene.json --out scene-alive.json   # enliven any existing scene
```

`forge make` builds, enlivens, audits and times itself. Exit 2 if the
gate fails. The user/model supplies intent only; life is engine work.

## The gate rejects dead

`alive.audit(scene)` — dead is a defect, not a style:

- `DEAD` — a node with no life attached (critical)
- `HALF_ALIVE` — missing universal channels (critical)
- `STATIC` — zero micro-motion (critical)
- `UNRESPONSIVE` — nothing can affect it (critical)
- `NOT_BREATHING` — a character that does not breathe (critical)
- `DEAD_AIR` — environment without wind/humidity/temperature (critical)
- `NO_VISIBLE_LIFE` — life claimed, nothing visibly moves (critical)

Gate: 100% coverage, no critical defects, score ≥ 90. The dead default
every other engine ships scores **0** and is rejected.

## Proof

`proofs/alive/prove.js` — one command timed, frames at t=0/2/4s at
native 1920×1080, pixel-diff between frames measured (life visible, not
claimed), gust/rain/poke interaction responses counted, dead default
rejected in the same report. Numbers in `proofs/alive/timing.json`.

## Next challenges to solve

- Wetness/ageing written into materials over time (darkening, patina,
  moss) in the beauty renderer, not only sampled numerically.
- Interaction as real physics impulses (poke → cloth tear, splash,
  ring) unified with the XPBD/cloth-fluid lane.
- Sound of life: breath, creak, ring, rain-on-material per kind.
- Life LOD: full channels near camera, statistical life far away,
  same perceived aliveness on a budget phone.
