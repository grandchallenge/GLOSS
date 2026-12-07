# GLOSS Dataset Card (`WP6` / `WP12`)

- **Dataset Name:** GLOSS Pilot Formal-to-Natural Semantic Corpus (`v1.0.0`)
- **Pinned Toolchain:** Lean `v4.32.0` (`8c9756b28d64dab099da31a4c09229a9e6a2ef35`) / `mathlib4` `v4.32.0` (`81a5d257c8e410db227a6665ed08f64fea08e997`)
- **Contract Schema:** `schemas/corpus_record.schema.json` (JSON Schema Draft 2020-12)
- **License:** Apache-2.0 (preserving upstream Lean 4 and Mathlib4 Apache-2.0 notices on every record)

## 1. Immutable Seven-Layer Architecture

1. `raw-formal`: Pinned repository URL, commit SHA, module, declaration, and SPDX license metadata.
2. `extracted-ir`: Validated `SemanticIR` v1 graphs with content-addressed `ir_hash`.
3. `deterministic-renderings`: Total `canonical`, `spoken`, and 105-rule `mathematical` `RenderingArtifact`s.
4. `human-annotations`: Reserved strictly for human-authored/adjudicated alignments with verified `reviewer_code` (`0` synthetic records permitted; enforced fail-closed by `CorpusQuarantineError`).
5. `synthetic-renderings`: Constrained clause-planner ensemble outputs carrying explicit `is_synthetic: true` and model provenance.
6. `backtranslations`: Reconstructed Lean 4 candidates `Q`, `IR(Q)`, and 6-level equivalence verification outcomes.
7. `benchmark`: Frozen L0–L7 evaluation items and 12-family contrastive semantic mutations.

## 2. Contamination-Controlled Splits

Random declaration splits are prohibited. Records are hashed into `contamination_group` buckets by namespace prefix and declaration family, then partitioned atomically into `dev` (~50%), `public_test` (~20%), `private_conformance` (~15%), `adversarial_mutation` (~10%), and `future_toolchain` (~5%). Zero cross-split leakage is enforced by `gloss.corpus.audit_split_leakage`.

## 3. Quarantine & Limitations

Declarations with unresolved metavariables (`E110`), missing commit/license metadata, or opaque root nodes are never silently dropped; they are routed to an explicit quarantine ledger. The bundled repository ships 506 designated fixtures and deterministic pilot builders; large external 50k Mathlib dumps and 2,000 human double-annotations remain external operational runs per Global Constraint 11 and `TROVE-CURATA` data-estate governance.
