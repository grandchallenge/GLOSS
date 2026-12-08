# GLOSS Migration & Compatibility Guide (v1.0.0)

## 1. Schema & Interface Versioning Policy

All public machine-readable contracts (`SemanticIR`, `RenderingArtifact`, `ProofTrace`, `Rule`, `CorpusRecord`, `ExperimentManifest`) use strict `MAJOR.MINOR.PATCH` semantic versioning (`1.0.0` at v1.0.0 release):

- **PATCH (`1.0.x`)**: Clarifications, bug fixes, or diagnostic descriptions that preserve full wire compatibility.
- **MINOR (`1.x.0`)**: Additive optional fields with explicit defaults handled automatically by `gloss.ir.migrate_semantic_ir`.
- **MAJOR (`2.0.0+` or `0.x.x`)**: Breaking structural changes. Both the CLI (`gloss.cli`) and the JSON API (`gloss.api.handle_api_request`) reject incompatible major versions fail-closed with **exit code `7`** (`E700_INCOMPATIBLE_SCHEMA_MAJOR`).

## 2. Migrating `SemanticIR` 1.x Payloads

Downstream tools ingesting persisted `1.x` JSON artifacts should normalize incoming payloads through `migrate_semantic_ir`:

```python
from gloss.ir import migrate_semantic_ir

ir_v1 = migrate_semantic_ir(raw_payload, target_version="1.0.0")
```

If `raw_payload["schema_version"]` has a major version other than `1`, `SchemaMigrationError` (`exit_code = 7`) is raised immediately rather than silently coercing incompatible fields.

## 3. Rule Registry Evolution & Deprecation Tombstones

Per `docs/11` §Versioning and `ADR-0005`:

1. **Rule IDs are immutable and never reused.**
2. Retiring an approved rule requires transitioning `status: deprecated`, retaining its YAML file in `rules/registry/` as a tombstone, and setting `replaced_by: <new_rule_id>`.
3. Every rendered artifact records `renderer.rule_registry_hash` (`sha256:...` over canonicalized rule definitions) so historical renderings remain auditable against the exact registry state.

## 4. Lean & Mathlib Toolchain Upgrade Playbook (`v4.32.0` -> `v4.33.0+`)

GLOSS v1.0.0 is pinned to **`leanprover/lean4:v4.32.0`** and **`mathlib4` `v4.32.0`** (`81a5d257c8e410db227a6665ed08f64fea08e997`). Version-sensitive Lean metaprogramming APIs (`Frontend`, `InfoTree`, `Meta.ppGoal`, `String.trimAscii`) are isolated inside `scaffold/Gloss/Compat.lean` (`ADR-0008`).

To upgrade to a newer Lean release (such as `v4.33.0`, rehearsed in `docs/COMPATIBILITY_REPORT.md`):

1. Open a dedicated toolchain-upgrade work package on an isolated branch (never mutate `scaffold/lean-toolchain` on `main`).
2. Run `gloss.sbom.run_toolchain_compatibility_rehearsal("leanprover/lean4:<target>")` to verify core `MetaM` and `forallTelescopeReducing` behavior before bumping `scaffold/lake-manifest.json`.
3. Update `scaffold/lean-toolchain` and `scaffold/lake-manifest.json` together, adapting only `scaffold/Gloss/Compat.lean` if `InfoTree` or `Frontend` signatures changed.
4. Re-run the full 506-fixture extraction, normalization idempotence (`505 × 4 = 2,020` checks), backtranslation cycle, and L0–L7 benchmark gates (`python scripts/validate_package.py`), classifying any diffs as `semantic`, `alignment`, `pretty-print`, or `bug`.
5. Obtain `Formalist`, `Experimentalist`, and `Steward` review sign-off before tagging a new release.
