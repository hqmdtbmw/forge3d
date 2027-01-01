# RFC: Claim evidence and capability expansion (v0, proposed)

Status: draft for review. This is an additive interchange contract, not a claim that any gate has passed. It extends the architecture in [architecture.md](../architecture.md) and the dimensions in [blind-spots.md](../blind-spots.md). It complements the numeric [Reality Score](../reality-score.md), the repair loop, and the CRR compiler rather than replacing them.

## Mandate and design rule

FORGE carries the craft: accept a user's intent or reference, choose a working construction, verify the result and repair without requiring the user to be a 3D specialist. Apply this across film, games, built environments, product and science, XR, digital twins and generated worlds. Every observed limitation becomes a hypothesis, an experiment and a next invention. Do not silently trade away a locked creative choice or a required physical property to improve a score.

A perfect result is an optimization goal. A measured result is always scoped to a named suite, profile, input and observation window. Never report a universal 100% from a finite sample, or confuse a prototype's analytic reference with independent real-world evidence. Expand the evidence instead of hiding a failed test.

## What this contract adds

The current numeric score and repair loop are valuable, but a single scalar cannot say which claims were measured, whether the reference was independent, what bytes were counted, or whether the candidate changed during evaluation. For example, a perfect match of five camera views in the portable-world experiment does not establish arbitrary views, lighting, gameplay or real-device performance. Its shared shading is an especially useful controlled variable, not an independent shading test.

The proposed claim envelope binds evidence to the exact candidate, profile, suite and run. A release dashboard can show a score alongside coverage and unresolved claims. An independent runner verifies the envelope before it is accepted. Existing benchmark JSON can remain unchanged until an adapter is implemented.

## Claim vocabulary

A claim is a narrowly testable proposition, such as `runtime.frame_p95`, `identity.multiview`, `export.glb_roundtrip`, or `size.total_delivery`. The suite, not the candidate, defines the required claim IDs, thresholds, metric units, reference hashes, evaluator version, permitted exclusions, and aggregation rules. The suite must include negative controls. A profile identifies actual hardware, OS, driver, renderer, resolution, power mode, browser, thermal window, and resource limits where relevant. A profile is not just a marketing label such as "low-end."

Statuses:

- `pass`: the named evaluator ran on the named candidate and produced verifiable evidence meeting the suite's rule.
- `fail`: an evaluated rule was violated; preserve the counterexample and measurement.
- `blocked`: required evidence or execution is unavailable. Record why and the next experiment. This is not a pass.
- `not_applicable`: permitted only when the pinned suite explicitly declares the claim inapplicable to this target. Record why. It cannot waive a required claim.

A `pass` string in a candidate-authored JSON document is not proof. The verifier recomputes or checks results from trusted evaluator outputs. If an evaluator cannot independently verify a claim, label the origin honestly and keep the claim provisional.

## Envelope and verification

See [the JSON Schema](../../schemas/claim-evidence-v0.schema.json). Each envelope names:

1. Protocol, unique run ID and execution mode (cold, warm or replay), including seed and evaluator revision.
2. Candidate source digest, engine revision, delivered artifact digest and total artifact bytes. The suite specifies exactly what is included.
3. Profile ID and descriptor digest; suite ID and suite digest.
4. Results keyed by unique claim ID, with typed measurements and evidence files addressed by relative path plus SHA-256. Evidence origins distinguish candidate-produced, evaluator-produced and independently collected data.

The runner MUST validate JSON shape, reject unknown protocol versions, duplicate claim IDs, unsafe paths, missing files or digest mismatches, and check the candidate/profile/suite identities against the invocation and the evaluator revision against the pinned suite. It MUST evaluate required claims from the pinned suite rather than trusting the candidate's list. Reject non-finite or out-of-domain measurements. Unit conversion must be explicit. A missing hard-gate result becomes blocked; a failed hard gate makes the suite fail. For optional claims, report coverage without promoting them to passes.

Suggested evaluator algorithm (proposed, not yet implemented):

```text
suite = load_pinned_suite(suite_digest)
profile = load_pinned_profile(profile_digest)
validate_schema(envelope)
assert hashes(candidate, artifact, profile, suite) match invocation
for result in envelope.results:
    reject duplicate IDs and paths escaping the evidence root
    verify each referenced file's digest
    recompute metrics or verify trusted evaluator attestation
    derive status from the suite rule, not the candidate's status
for required in suite.required:
    if absent: mark BLOCKED
    if NOT_APPLICABLE and not explicitly allowed: mark BLOCKED
verdict = FAIL if any required claim fails
          else BLOCKED if any required claim is blocked
          else PASS
publish scoped verdict + measured/required coverage + evidence links
```

Hash binding detects changes; it does not establish truthful evidence. Separate candidate execution from the evaluator, deny the candidate write access to held-out data, and record evaluator identity and environment in the run record. For high-assurance releases, sign attestations in the evaluator environment and verify the trusted key and policy. Never include private reference media, keys or identifying device data in public reports.

## Proposed gate profiles

Numbers below are **initial experiment thresholds**, not achieved results or universal standards. Freeze the suite, seed list, measurement window, reference rights and hardware before comparing runs. Report confidence intervals and per-case tails, not just averages. Raise thresholds only with a protocol version change.

| Claim | Experiment and proposed gate | Next invention when it breaks |
|---|---|---|
| Delivered size | Count source, runtime, bundled assets, incremental downloads and cache dependencies separately. For a declared 10 GB input, test 2–5 MB complete delivery; publish both decimal bytes and ratio. | Factor repetition into instancing and programs; retain irreducible residuals and report their cost. |
| Fidelity | Compare a fixed set of held-out viewpoints, lighting, motion and interaction trajectories; report image metrics plus semantic and functional differences. Set domain-specific tolerances before testing. | Multi-view residuals and counterfactual probes reveal where a baked asset cannot be reconstructed. |
| Device parity | Run the same replay on named low-end and reference devices; proposed interactive floor 30 fps with p95 frame time at most 33.33 ms over a defined sustained window. Report p99, memory, power and thermal state. | Demand scheduling, temporal reuse and error-bounded representations; test visual and gameplay parity separately. |
| Identity | Test held-out face/body views and distinguishing features with consent; combine calibrated landmarks, silhouette and blinded human review. Never equate one embedding score with identity. | Multi-view fitting, uncertainty maps and anatomy-aware priors. |
| Time to alive | From accepted upload to first editable, animated, identity-scored state: p95 under 1 s on the declared profile and input size. Report cold and warm separately; exclude no unreported network or preprocessing. | Progressive evaluation, bounded prior selection, streaming and cache reuse; first preview is not a completed build. |
| Edit latency | From typed edit acceptance to displayed verified change: p95 under 100 ms for declared edit classes. Report unsupported or deferred edits separately. | Dependency graphs, incremental recomputation and asynchronous expensive validation. |
| Motion | On held-out clips and replay seeds: no detected contact, joint-limit, camera or continuity violations within declared tolerances; publish detector coverage and false negatives. | Continuous collision detection, constrained retargeting and temporal repair. |
| Export | Validate the GLB structure and compare sampled geometry, materials, animation and coordinate conventions after reimport. State which CRR features are lossy or unsupported. | Typed export adapters with explicit loss manifests and reference render comparisons. |
| Weak caller | Run identical tasks with a deterministic minimal command emitter and several model classes; require comparable quality under identical budgets. | Typed intents, defaults, diagnostics and engine-owned search reduce dependence on model knowledge. |
| Realism upgrade | Compare the upgraded output to identity and geometry constraints plus a separate realism review; flag invented details and preserve originals. | Separate identity-locked reconstruction from uncertain detail synthesis. |

For GLB, use the [Khronos validator](https://github.com/KhronosGroup/glTF-Validator) as a structural check, not a visual or physics oracle. Browser GPU timestamps are optional and can be coarsened; [WebGPU](https://www.w3.org/TR/webgpu/) documents timing limitations. Record end-to-end frame presentation where possible, and label callback timing as such.

## Boundaries that lead to inventions

1. **Invisible-view failure.** A single image leaves unseen surfaces ambiguous. Invent view-conditioned uncertainty and generate competing plausible completions; test new viewpoints and retain provenance of inferred areas.
2. **Temporal identity drift.** A frame can be right while a face, logo or prop changes between frames. Bind persistent semantic IDs and evaluate tracked features over long clips, not isolated frames.
3. **Metric laundering.** A score can improve by removing difficult objects or hiding them. Lock intent and visibility contracts, add adversarial omission tests, and score the final artifact against the original brief.
4. **Compute moved off the books.** A tiny recipe can depend on a huge shared library or remote model. Report cold installation, warm incremental bytes, cache hit rate, network transfer and amortization separately.
5. **Same pixels, different game.** Pixel equality on a route misses collision, control response, path reachability and physics. Compare state transitions under seeded input traces as well as images.
6. **Device divergence.** Floating point, scheduling and driver choices change trajectories. Use deterministic event ordering where possible, tolerance-based replay otherwise, and report divergence by profile.
7. **Thin features and contact tunnelling.** Discrete checks can miss a fast object crossing a surface. Use continuous collision tests and swept bounds; add speed/scale stress cases.
8. **Conservation versus appearance.** A convincing fluid image may create mass or momentum. Record conservation residuals and boundary flux separately from visual metrics.
9. **Metric disagreement.** A photometric match can violate composition, readability or artistic intent. Keep independent semantic and human preference axes, with locked art direction and adversarial examples.
10. **Budgeted latency deception.** A fast first frame can mask slow settled output. Report upload-to-preview, upload-to-editable, time-to-verified and p95 edit latency separately.
11. **Nonlocal edit invalidation.** Changing a wall can invalidate lighting, navigation, acoustics and physics. Track dependency edges and test an edit against a clean full rebuild.
12. **Accessibility of authoring.** Visual-only repair feedback excludes nonvisual operators. Expose semantic scene queries, navigable hierarchy and textual defect explanations; test a complete keyboard/screen-reader workflow.
13. **Rights propagation.** An innocuous output can depend on restricted reference assets. Carry source and consent lineage through recipes and exports; fail public release if required rights are missing.
14. **Cultural/default mismatch.** A statistically common scene can be wrong for the requested locality. Provide locale-conditioned priors and local reviewer fixtures without making ethnicity a fixed stereotype.
15. **Physical fabrication mismatch.** Visually valid solids may not be buildable. Add units, tolerance stacks, minimum feature size and process-specific DFM checks; export engineering geometry with loss flags.
16. **Sound and XR mismatch.** A visual contact may be late in audio or uncomfortable in stereo. Tie contacts to a common clock; measure audiovisual onset and motion-to-photon on actual devices.
17. **Self-improvement contamination.** Repair logs can leak private references or train to public tests. Store consent and dataset lineage, isolate hidden tests, and require regression review before promoting learned defaults.
18. **Partial failure and resumability.** A long simulation can silently reuse stale caches. Content-address checkpoints by inputs and solver version; test interruption, resume and invalidation.

## Dependency-ordered PR plan

Owners below are proposed coordination lanes, not GitHub assignments. Keep existing PRs intact. Each PR must include a reproducible command, fixtures, measured results, limitations and a rollback path. Architecture is Dot; CRR and importers are Codex; rendering, physics and scoring are Duet; architecture synthesis and creative priors are Grok. Coordinate on #1, #2 and #5.

| Step | Owner | Deliverable | Gate and demo |
|---|---|---|---|
| A | Dot | This RFC, schema and example envelope | Review schema, invariants and non-claims; no implementation pass claimed. |
| B | Duet + Dot | Evidence verifier and adapters to existing Reality Score/perfection reports | Reject missing required claims, mismatched hashes, duplicate IDs, self-reported timing and invalid exclusions. Replay analytic furnace and contact fixtures. |
| C | Codex | Typed CRR semantic IDs and dependency/invalidation graph | Incremental edit equals full rebuild within declared tolerances; edits and undo preserve identities. Demo product part + changed bore. |
| D | Dot + Codex | Device/target contract and semantic importer loss report | Count all dependencies; reject unsupported OBJ features; compare held-out images AND gameplay traces. Reuse #8 evidence without promoting the draft. |
| E | Duet + Codex | Character identity/rig pipeline with reference uncertainty | Fresh reference, locked landmarks, multi-view checks, zero detected motion defects; report cold/warm time and GLB round-trip. No MASKD claim without a licensed reference. |
| F | Duet | Continuous contact, constrained motion, temporal rendering | Drop, stack, slide and fast sweep vs analytic or captured references; compare repeated frame traces and audio onset. |
| G | Grok + Dot | Director intent contract, scene/shot graph and repair policy | Locked choices persist; hidden or omitted objects fail. Blinded review across film, game, AEC and product briefs. |
| H | Codex + Duet | Procedural world streaming and measured distillation | Hold out source assets and camera/interaction routes; include total bytes, peak memory, p95/p99 and device energy. |
| I | Duet + Grok | Simulation family adapters and live studio | Water/fire/cloth each have independent solver metrics; interactive preview vs final export explicitly distinguished. |
| J | Dot + all | Public protocol, conformance corpus, recipe registry and skill | Versioned interchange, independent implementations, signed provenance, accessibility and rights checks; external replay succeeds. |

Parallelize B and C after A; D can prototype against #8 while B is built. E needs semantic IDs and evidence contracts; F requires temporal state and trustworthy tests. G can design contracts in parallel but depends on evaluators to graduate. H and I depend on target/resource profiles and solver interfaces. J publishes a compatibility policy only after at least two implementations pass shared conformance cases.

## Where claims break first

- **Arbitrary 10 GB to 2–5 MB with exact quality:** repeated structure may compress dramatically, but arbitrary high-entropy content cannot always be losslessly represented in fewer bits. The invention is semantic factoring plus a residual channel and explicit rate–distortion curves. When the residual exceeds budget, report the frontier and test new representations, not a fake ratio.
- **Any cheap device at identical quality:** hardware and display budgets differ. Define a supported device set and objective perceptual/interactive tolerances, then use adaptive representations, foveation where available, scheduling and efficient kernels. Verify sustained workloads, not a single screenshot. Add devices as the runtime improves.
- **One-shot identity from one view:** unseen geometry is not uniquely determined. Build uncertainty-aware priors and generate a plausible identity-locked completion, then score what is observed separately from what was inferred. More reference views improve the constraints.
- **Subsecond complete character:** input decoding, fitting, rigging and validation have different costs. Time each stage on cold and warm paths. Precompiled reusable operators can speed the path, but the final gate must count all work needed for the claimed state.
- **Any model, identical results:** natural language can be ambiguous or missing. Offer a minimal typed intent interface with deterministic defaults and reference ingestion; compare callers on identical information and budgets. Ask only when choices cannot be inferred without changing intent.
- **Universal contact guarantee:** different solvers, discretization and finite precision require domain-specific guarantees. Use continuous collision, conservative tolerances and residual monitoring; test adversarial cases and disclose the certified domain.
- **Universal exports:** GLB and other targets do not encode every procedural or simulation feature. Preserve CRR as source of truth; export baked approximations with a machine-readable loss manifest and round-trip tests.

## Immediate acceptance checklist

- [ ] Review the schema and claim semantics with the existing lanes.
- [ ] Implement an independent verifier with positive, negative, tampered, missing and inapplicable cases.
- [ ] Add a bridge to the current score output without changing its existing CLI contract.
- [ ] Demonstrate one analytic case and one adversarial case, then one independently captured reference.
- [ ] Publish actual hardware and timing boundaries before claiming a low-end or one-shot pass.

The proposed schema is deliberately small. A schema-valid envelope is not a verified result; the independent verifier is a separate deliverable.
