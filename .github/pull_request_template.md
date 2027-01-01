## Change and reproducible evidence

Describe the implementation, commands, measured failures, and rollback.

The block below is mandatory for the benchmark-law declaration check. Replace
all placeholders. Use null only for unmeasured values in a planned proposal.
A valid declaration is not a release pass; independently pinned evidence must
pass the benchmark-law evaluator.

<!-- forge-benchmark-law:start -->
```json
{
  "protocol": "forge.benchmark-proposal/1",
  "claim_id": "replace.this",
  "scope": "Replace with exact task and reference",
  "status": "planned",
  "comparator": {
    "kind": "frontier_ai",
    "model_id": "Claude Opus",
    "version": null,
    "selection_record_sha256": null
  },
  "profile": {"id": "not yet measured", "kind": "pending"},
  "targets": {"build_ms": 5000, "first_preview_ms": 1000, "verified_ms": 10000, "edit_p95_ms": 50, "export_ms": 1800000, "video_seconds": 3600},
  "measurements": {"build_ms": null, "first_preview_ms": null, "verified_ms": null, "edit_p95_ms": null, "export_ms": null, "video_seconds": null},
  "model": {"target_tier": "planned-small", "lowest_tested": null, "selected": null, "tiers_tested": []},
  "cost": {"input_tokens": null, "output_tokens": null, "cached_tokens": null, "api_usd": null, "local_usd": null, "energy_joules": null},
  "size": {"source_bytes": null, "artifact_bytes": null, "dependency_bytes": null, "warm_delta_bytes": null},
  "parts": ["replace-with-task-specific-parts"],
  "quality_metrics": ["replace-with-protected-metrics"],
  "enhancements": [],
  "record_sha256": null
}
```
<!-- forge-benchmark-law:end -->
