# GLOSS Programme Initiation Report (`WP0`)

- **Repository:** `grandchallenge/GLOSS`
- **Bound Upstream Head:** `16bf4bf85d41f0ae584f383d399952f9e8616551`
- **Execution Branch:** `gcl/programme-v1` (preserving protected `main` non-write rule)
- **Issued Date:** `2026-12-07`
- **Pinned Formal Baseline:** Lean 4 `leanprover/lean4:v4.32.0` (`8c9756b28d64dab099da31a4c09229a9e6a2ef35`) / `mathlib4` `v4.32.0`
- **Governing Standards Read Back:**
  - `GCL-ENGINEERING-001@1.0.0` (`gcl-standards@2a3cfed9419ba9b74eeaaee70b9db8c3f47f3c9b`)
  - `GCL-AGENT-CONTINUITY-001@1.0.0` (`INTELLECT@99b645f08888220e7d5f72186c79e94a99a983c9`, specialization `GLOSS-SEMANTIC-CONTINUITY-001`)
  - `GCL-AGENT-STAFFING-001@1.0.0` (`gcl-standards@94e94ddf2d4158494c084d0acaff04009971c16c`, `GI-STEWARD-0003@7e01dc6b1be46171f0cba5e140ca881f6ab2f50f`)
  - `GCL-CIR-001@1.0.0` (`governance/ci_routing_baseline.json` + `governance/ci_components/`)

---

## 1. Repository Inventory & Baseline Assessment

1. **Specifications (`docs/00`–`14`) & Prompts (`prompts/00`–`19`)**: Complete 15-part split normative specification and 20-prompt operational package verified at version `1.0.0`.
2. **Machine-Readable Contracts (`schemas/*.schema.json`)**: 11 Draft 2020-12 JSON Schemas validated (`semantic_ir`, `rendering`, `rule`, `proof_trace`, `fixture`, `work_package`, `decision_record`, `agent_review`, `corpus_record`, `experiment_manifest`, and `agent_continuity_adoption` pinned to Git blob `b019881a54763a949613c8116260b729742867bd`).
3. **Identified Baseline Gaps Fixed in `WP0`**:
   - Added `.gitignore` and hardened `scripts/generate_manifest.py` so build caches (`scaffold/.lake/`, `.venv/`, `__pycache__/`, `corpus_data/`) never leak into git or `MANIFEST.sha256`.
   - Reconciled `governance/work_package.template.yaml` and `governance/agent_review.template.yaml` with `schemas/work_package.schema.json` and `schemas/agent_review.schema.json` (`additionalProperties: false`).
   - Registered `governance/ci_components/gloss_core.json` under `GCL-CIR-001` so new `tests/test_gloss_*.py` suites have explicit component ownership without creating duplicate workflow runners.

## 2. Architectural Decisions & Governance Foundations

- **8 Required ADRs Accepted**: Recorded in machine-validated JSON (`governance/decisions/ADR-0001.json`..`ADR-0008.json`) and Markdown (`docs/adr/ADR-0001`..`ADR-0008`):
  1. `ADR-0001`: `SemanticIR` production architecture over direct source-to-English.
  2. `ADR-0002`: Lean-native `Environment` and `InfoTree` extraction authority.
  3. `ADR-0003`: Deterministic Controlled English as reference renderer and pivot.
  4. `ADR-0004`: Explicit node-level loss accounting (`covered`, `compressed`, `elided`, `unrendered`).
  5. `ADR-0005`: Learned/mined rule proposals gated by Council review and qualified symbol matching.
  6. `ADR-0006`: Proof narration grounded in before/after proof-state deltas.
  7. `ADR-0007`: 6-level equivalence ladder (rejecting compile-only backtranslation claims).
  8. `ADR-0008`: Pinned Lean/mathlib `v4.32.0` baseline with `Gloss.Compat` isolation.
- **Traceability, Terminology, and Risk Ledgers**:
  - `docs/TRACEABILITY_MATRIX.md` (`REQ-001`–`REQ-018`)
  - `docs/TERMINOLOGY.md` (controlled vocabulary enforcement)
  - `docs/RISK_REGISTER.md` (`R-01`–`R-18` with owners, detectors, mitigations, and severities)
- **Work Packages & Council Ledgers**:
  - `governance/work_packages/WP0.yaml`..`WP12.yaml` (acyclic DAG verified)
  - `governance/reviews/WP0.agent_review.yaml`..`WP12.agent_review.yaml`
- **Seed Fixtures**:
  - 56 schema-validated seed fixtures in `examples/fixtures/` (1 baseline + 55 `WP0` seed fixtures across all 15 required syntactic/semantic categories, compiled in `scaffold/Gloss/SeedFixtures.lean`).

## 3. Dependency Graph & Dispatch Order

```text
WP0 (complete)
 └──> WP1 (Lean-native extraction & alignment spike)
       └──> WP2 (SemanticIR v1 & 4-profile normalizer; contract freeze)
             ├──> WP3 (Canonical & spoken controlled-English renderer)
             │     ├──> WP4 (Governed construct rule registry: 100+ constructs)
             │     ├──> WP6 (7-layer corpus, provenance & grouped splits)
             │     │     ├──> WP7 (Constrained learned clause-planner ensemble)
             │     │     └──> WP8 (Semantic backtranslation & 12 mutation classes)
             │     └──> WP10 (Lean commands #gloss/#gloss!/#gloss_trace, CLI, JSON API, accessible UI)
             └──> WP5 (InfoTree proof-state delta engine & tactic narration)
                   └──> WP9 (L0-L7 benchmark & release-gate harness; consumes WP3..WP8)
                         └──> WP11 (Sandboxing, limits, latency, SBOM & hardening)
                               └──> WP12 (Read-only Adversary/Referee passes & release report)
```

**Mandatory Sequential Spine**: `WP0 -> WP1 -> WP2 -> WP3` executes strictly sequentially before downstream components finalize against frozen `SemanticIR` and `RenderingArtifact` contracts.

## 4. Trust & Authority Boundaries

- `GLOSS` remains a research-infrastructure provider with **zero mathematical certification authority** (`MATHCERT` boundary) and **zero production semantic-kernel authority** (`AETHER` boundary).
- Human-authored double annotations (`human-annotations`) are never fabricated from synthetic model outputs (`synthetic-renderings`).
