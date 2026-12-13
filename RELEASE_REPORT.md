# GLOSS v1.0.0 Release Report

- **Release Version:** `1.0.0` (`VERSION`, `gloss/__init__.py`, `scaffold/Gloss/Compat.lean`, `ui/vscode-gloss/package.json`)
- **Schema Contract Version:** `1.0.0` (`schemas/*.schema.json`)
- **Stable Lean / Mathlib Pin:** `leanprover/lean4:v4.32.0` / `mathlib4` `v4.32.0` (`81a5d257c8e410db227a6665ed08f64fea08e997`)
- **Forward Compatibility Rehearsal:** `leanprover/lean4:v4.33.0` (`PASS`, non-mutating; `docs/COMPATIBILITY_REPORT.md`)
- **Branch:** `gcl/programme-v1` (protected `main` untouched per `GCL-ENGINEERING-001` & `GCL-AGENT-STAFFING-001`)

---

## 1. Release Summary by Subsystem

| Category | Status | Key Artifacts & Evidence |
|---|---|---|
| **Schemas & Governance (`WP0`)** | Complete | 11 Draft 2020-12 JSON Schemas (`schemas/*.schema.json`), 8 accepted ADRs (`governance/decisions/ADR-0001..0008.json` + `docs/adr/`), `docs/TERMINOLOGY.md`, `docs/RISK_REGISTER.md`, `docs/TRACEABILITY_MATRIX.md` |
| **Lean `v4.32.0` Extractor (`WP1`)** | Complete | `scaffold/Gloss/Compat.lean`, `scaffold/Gloss/Extract.lean`, `scaffold/Main.lean`, `gloss/lean_bridge.py`, dual-process byte-identical determinism across 110+ declarations |
| **SemanticIR & Normalizers (`WP2`)** | Complete | 4 idempotent profiles (`surface_preserving`, `logical_core`, `mathematical_standard`, `backtranslation_strict`) with 100% Lean-Python parity across 505 compiled declarations (`506` fixture JSONs) |
| **Canonical & Spoken Renderers (`WP3`)** | Complete | `gloss/render.py`, `gloss/loss.py`, `gloss/speech.py`, `scaffold/Gloss/Render/Canonical.lean`, `scaffold/Gloss/Render/Spoken.lean`, `100.0%` critical/material coverage across 499 non-opaque items + 6 explicit `partial` opaque abstentions |
| **Governed Construct Rules (`WP4`)** | Complete | 105 approved YAML rules (`rules/registry/*.yaml`), `gloss/rules.py`, `scaffold/Gloss/Rules.lean`, collision scanner, promotion guard, and anti-unification candidate miner |
| **Proof-State Narration (`WP5`)** | Complete | `scaffold/Gloss/Trace.lean`, `gloss/trace.py`, 18 tactic adapters, `examples/lean/ProofTraceBenchmark.lean`, `examples/outputs/proof_benchmark.trace.json` (`44` steps) |
| **Corpus & Constrained Ensemble (`WP6`–`WP7`)** | Complete | `gloss/corpus.py` (7 layers, SPDX quarantine, grouped leakage-free splits, IAA metrics), `gloss/ensemble.py` (B0–B4 baselines, hard validators, deterministic fallback), `docs/DATASET_CARD.md`, `docs/MODEL_CARD.md` |
| **Backtranslation & L0–L7 Eval (`WP8`–`WP9`)** | Complete | `gloss/backtranslate.py`, `gloss/mutations.py` (12 classes, 1,279 cases, `100.0%` rejection), `gloss/eval.py`, `examples/outputs/wp9_benchmark.manifest.json`, `docs/BENCHMARK_REPORT.md` |
| **Interfaces, Accessibility & Hardening (`WP10`–`WP11`)** | Complete | `#gloss`, `#gloss!`, `#gloss_trace` (`scaffold/Gloss/Commands.lean`), `gloss/cli.py` (exit codes `0, 2..8`), `gloss/api.py` (7 versioned ops), `ui/inspector.html`, `ui/vscode-gloss/`, `gloss/sandbox.py`, `docs/SBOM.cdx.json`, `MANIFEST.sha256` |

---

## 2. Clean-Room Reproduction Commands

From a clean checkout with `elan` (`leanprover/lean4:v4.32.0`) and Python `3.12+` (`uv`):

```powershell
# 1. Build Lean v4.32.0 extractor, renderer, commands, and 505 kernel-checked fixture declarations
Push-Location scaffold
lake build --no-ansi
lake env lean ../examples/lean/CommandsSmoke.lean
Pop-Location

# 2. Run authoritative schema, fixture, rule, governance, GCL-CIR-001 routing, and WP0-WP12 test suites
.\.venv\Scripts\python.exe scripts/validate_package.py

# 3. Regenerate benchmark report deterministically from validated ExperimentManifest
.\.venv\Scripts\python.exe -m gloss.cli --no-network eval --manifest-json examples/outputs/wp9_benchmark.manifest.json

# 4. Verify SHA-256 checksums of all tracked release files
.\.venv\Scripts\python.exe -m unittest tests/test_gloss_wp12_release_and_cleanroom.py -v
```

---

## 3. Institutional & Reserved Steward Boundaries

1. **Mathematical Authority Boundary:** GLOSS is a provider repository. Generated English, summaries, and proof narrations carry zero proof certification or claim-promotion authority (`MATHCERT` / Lean kernel remain sole formal authorities).
2. **Staffing Audit Compliance (`GCL-AGENT-STAFFING-001@1.0.0`):** All `Adversary` and `Referee` audit passes in `governance/reviews/*.agent_review.yaml` were executed strictly as `mode=non_authoring_read_only` passes without file mutation during audit execution.
3. **Protected Branch & External Campaign Boundary:** Automation has not written directly to `main`, pushed unreviewed tags, or fabricated external human double-annotations (`human-annotations` layer remains fail-closed pending external mathematician annotation campaigns). Merging `gcl/programme-v1` -> `main` and cutting the signed GitHub release tag `v1.0.0` are reserved for Human Steward / protected branch controls.
