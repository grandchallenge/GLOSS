# GLOSS Constrained Renderer Ensemble Model Card (`WP7` / `WP12`)

- **Component ID:** `gloss-constrained-planner-v1` (`gloss/ensemble.py`)
- **Architecture:** 5-stage `SemanticIR`-grounded Clause Planner + Hard Semantic Validators + Targeted Single-Clause Repair + Deterministic Canonical Fallback
- **Default Authority Status:** Non-default opt-in (`canonical` deterministic Controlled English remains the authoritative reference renderer per `ADR-0003` and `docs/08` line 75)

## 1. Intended Use & Trust Boundary

`gloss-constrained-planner-v1` realizes `SemanticIR` clause plans into concise mathematical prose while preserving exact clause-to-node alignments.
- **Cannot self-certify coverage**: Node coverage (`covered`, `compressed`, `elided`, `unrendered`) and `faithfulness_status` are computed exclusively by `gloss.loss.compute_loss_and_status`.
- **Prompt-injection isolation**: `sanitize_prompt_context` strips untrusted source docstrings and comments before candidate generation (`docs/11`).

## 2. Hard Validators & Failure Handling

Every candidate clause is checked against its planned `SemanticIR` node set for:
1. 100% critical-node alignment recall;
2. Negation polarity preservation (blocking dropped negations and spurious negations);
3. Universal vs. existential quantifier polarity preservation;
4. Bound variable referent retention.

When a clause fails validation, `render_with_ensemble` either repairs *only* the offending clause from the deterministic renderer (recording the full `repair_trace` in `provenance`) or rejects the candidate to deterministic canonical output (`allow_repair=False`). If the candidate generator raises a timeout or runtime error, offline canonical fallback succeeds 100% of the time (`W710_MODEL_FAILURE_DETERMINISTIC_FALLBACK`).

## 3. Limitations

No neural weights are bundled in git; the repository ships the deterministic structured clause-planner baseline and pluggable `CandidateGenerator` interface so local or remote LLMs operate behind identical fail-closed semantic validators.
