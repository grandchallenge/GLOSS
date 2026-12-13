# GLOSS Research & Experimental Report (v1.0.0)

- **Repository:** `grandchallenge/GLOSS` (Provider repository; zero mathematical certification or promotion authority)
- **Pinned Toolchain:** Lean `v4.32.0` (`8c9756b28d64dab099da31a4c09229a9e6a2ef35`) / Mathlib `v4.32.0` (`81a5d257c8e410db227a6665ed08f64fea08e997`)
- **Authoritative Manifest:** `examples/outputs/wp9_benchmark.manifest.json`
- **Generated Benchmark Table:** `docs/BENCHMARK_REPORT.md`

---

## 1. Related Work & Scope of Claims

Prior research on formal-to-informal mathematical translation ("informalization") and autoformalization includes neural translation over Isabelle/HOL and Lean corpora — notably **Draft, Sketch, and Prove** (Jiang et al., ICLR 2023), **LeanEuclid** (Murphy et al., 2024), **Herald** (Gao et al., 2024/2025, statement-level Mathlib4 informalization via LLM synthesis and backtranslation), and **MMA / LeanWorkbook** pipelines — alongside controlled natural languages for mathematics (**ForTheL / Naproche**, **Attempto Controlled English**) and mathematical screen-reader verbalization systems (**MathPlayer**, **Speech Rule Engine**, **MathSpeech**).

**Scoped Novelty & Architectural Positioning:** GLOSS does *not* claim to be the first Lean informalization system. Rather, GLOSS addresses three structural failure modes documented in direct source-to-LLM informalization pipelines:
1. **Elaboration Blindness:** Raw surface Lean omits implicit binders, typeclass synthesis (`[Group α]`), coercions (`↑n`), and dependent product distinctions (`(x : A) -> B x` vs `∀ x : A, P x` vs `P -> Q`). GLOSS extracts directly from Lean 4's elaborated `Expr` and `InfoTree` environments into a versioned `SemanticIR` v1 (`ADR-0001`, `ADR-0002`).
2. **Unaccounted Semantic Omission:** Direct LLM paraphrases frequently drop hypotheses, weaken strict inequalities, or invert nested quantifier scope (`∀ ε, ∃ δ` vs `∃ δ, ∀ ε`) while reading fluently. GLOSS enforces an exhaustive node-level `LossReport` (`covered`, `compressed`, `elided`, `unrendered`) and deterministic `Canonical Controlled English` spine (`ADR-0003`, `ADR-0004`).
3. **Compile-Only Backtranslation Fallacy:** Prior pipelines often treat Lean elaboration (`Level 2` typechecking) of a backtranslated statement `Q` as evidence of semantic equivalence to `P`. Our `WP8` experiments demonstrate on live Lean `v4.32.0` that well-typed semantic mutations (dropped hypotheses, reversed implications, weakened relations, quantifier swaps) routinely elaborate cleanly at `Level 2` while altering theorem meaning (`ADR-0007`).

---

## 2. Architecture & Methodology

1. **Dual-Path Lean `v4.32.0` Extraction (`WP1`):** `scaffold/Gloss/Extract.lean` extracts `SemanticIR` from both compiled `.olean` environments (`extractDeclaration`) and live source elaboration (`extractFromSource` with `InfoTree` byte-span alignment), handling all 12 `Lean.Expr` constructors, dependent product classification (`function_type`, `implication`, `instance_assumption`, `dependent_function_type`, `universal_quantifier`), pre-order binder dependency DAG checks (`E140`), and fail-closed `opaque_lean_expr` fallbacks.
2. **Terminating Idempotent Normalization (`WP2`):** Four profiles (`surface_preserving`, `logical_core`, `mathematical_standard`, `backtranslation_strict`) operate with byte-for-byte parity between `scaffold/Gloss/Normalize.lean` and `gloss/normalize.py`, recording every `NormEvent`.
3. **Total Canonical & Accessible Speech Spine (`WP3`) + Governed Rules (`WP4`):** A 5-zone deterministic renderer (`canonical`, `spoken` with 4 verbosity tiers and W3C SSML + case-collision disambiguation `capital P` vs `lowercase p`, `mathematical`, `pedagogical`, `summary`) augmented by 105 schema-validated, collision-scanned construct rules in `rules/registry/*.yaml`.
4. **State-Delta Proof Narration (`WP5`):** `scaffold/Gloss/Trace.lean` and `gloss/trace.py` narrate proof steps from live `TacticInfo` `(context_t, goals_t) -> (context_{t+1}, goals_{t+1})` state deltas across 18 tactic families rather than restating tactic names.
5. **Constrained Clause-Planner Ensemble (`WP7`) & Semantic Backtranslation (`WP8`):** Candidate clause realizations are checked by hard deterministic validators (critical-node coverage, negation polarity, quantifier order, relation strictness, identifier grounding) with automatic fallback to Canonical English. Backtranslation verifies `P -> IR(P) -> E -> Q -> IR(Q)` along a 6-level equivalence ladder (`Levels 0–6`).

---

## 3. Quantitative Results (Traceable to `examples/outputs/wp9_benchmark.manifest.json`)

All figures below are computed reproducibly (`seed = 20260716`, 400 bootstrap resamples) over **505 Lean-kernel-checked declarations** (`55` `WP0` seed + `450` `WP2` `L0`–`L4` declarations; `499` non-opaque + `6` explicit opaque abstentions) plus **44 tactic transitions** across **18 proof benchmarks** (`L5`–`L6`) and module-family summarization (`L7`).

### 3.1 Hard Semantic Coverage & Faithfulness

| Metric | Mean | 95% Bootstrap CI | Denominator (`N`) | Source Artifact |
|---|---|---|---|---|
| **Canonical Critical-Node Recall** | `1.000000` | `[1.000000, 1.000000]` | `499` non-opaque | `wp9_benchmark.manifest.json` |
| **Exact Material Coverage** | `1.000000` | `[1.000000, 1.000000]` | `499` non-opaque | `wp9_benchmark.manifest.json` |
| **Effective Material Coverage** | `1.000000` | `[1.000000, 1.000000]` | `499` non-opaque | `wp9_benchmark.manifest.json` |
| **Silent / Unaccounted Critical Loss** | `0.000000` | `[0.000000, 0.000000]` | `505` total | `wp9_benchmark.manifest.json` |
| **Explicit Opaque/Partial Abstentions** | `6` items (`1.19%`) | Fail-closed `partial` | `505` total | `wp9_benchmark.manifest.json` |

### 3.2 Contrastive Semantic Mutation Rejection (12 Classes, 1,279 Mutated IRs)

Across the 505 declarations, `gloss/mutations.py` generated **1,279 non-tautological semantic mutations** spanning all 12 required classes (`drop_hypothesis`: 173, `reverse_implication`: 59, `swap_forall_exists`: 400, `move_binder_scope`: 12, `weaken_or_strengthen_relation`: 66, `reverse_relation`: 60, `reverse_composition`: 36, `change_mem_to_subset`: 10, `change_eq_to_iff_or_equiv`: 302, `drop_negation`: 43, `change_domain`: 113, `confuse_pointwise_uniform`: 5).

- **Compile-Only (`Level 2`) Failure Finding (`WP8`):** On live Lean `v4.32.0` elaboration probes (`tests/test_gloss_wp8_wp9_backtranslation_eval.py`), `>= 5` distinct semantic mutations of core seed theorems (such as dropping an implication antecedent, reversing `P -> Q`, weakening `a < b` to `a <= b`, or swapping `∀`/`∃`) **compiled and typechecked cleanly (`Level 2`)**, proving that compile-only filtering yields high false-acceptance rates.
- **Structural + Non-Vacuous Kernel Verification (`Levels 3–5`):** Achieved **0 false accepts** on the live Lean `v4.32.0` mutation probes and **1,279 / 1,279 (`100.00%`)** rejection across the full 12-class benchmark.

### 3.3 Negative Finding & Methodological Safeguard: Closed-Theorem `simp` Vacuity

During `WP8` execution, an initial `Level 5` kernel check (`theorem check_iff : P <-> Q := by first | exact Iff.rfl | simp`) accepted `1` false positive on `seed_neg_de_morgan_or::change_eq_to_iff_or_equiv`. Investigation revealed a general formal-evaluation hazard: when `P` and `Q` are both *closed true theorems* independently reducible by `simp` (and under `propext` / `eq_iff_iff`), unrestricted `simp` reduces both sides independently to `True` (`True <-> True`), vacuously equating semantically distinct statements. Restricting `Level 5` automated checks to non-vacuous constructive biconditional verification (`Iff.rfl` / direct implication introduction without closed-theorem `True` collapse) alongside `Level 3` normalized `SemanticIR` alpha-isomorphism (including `declaration.value_node` for definitions) eliminated the false positive completely.

### 3.4 Proof Narration (`WP5`) & Operational Latency (`WP11`)

- **Proof Narration:** `examples/outputs/proof_benchmark.trace.json` verified `44` live `InfoTree` tactic steps across `18` tactic families (`intro`, `constructor`, `left`, `right`, `apply`, `refine`, `exists`, `rw`, `simp`, `subst`, `cases`, `induction`, `have`, `suffices`, `change`, `unfold`, `omega`, `decide`), passing the `>= 90%` operational and `>= 80%` logical accuracy gates while marking `trace-mathematical` explicitly experimental.
- **Latency (`docs/COMPATIBILITY_REPORT.md`):** Across `1,010` deterministic renderings (`505` declarations × `canonical` & `spoken`), median latency is **`2.7724 ms` (`p50`)** and 95th-percentile latency is **`5.2457 ms` (`p95`)**, well within the `< 100 ms` interactive editor budget.

---

## 4. Explicit Limitations & Institutional Boundaries

1. **Zero Mathematical Certification Authority:** GLOSS is a provider repository. No `RenderingArtifact`, `LossReport`, or `ProofTrace` certifies mathematical truth or substitutes for Lean kernel verification or `MATHCERT` promotion.
2. **Corpus & Human-Annotation Scale Boundary (`docs/DATASET_CARD.md`, `docs/MODEL_CARD.md`):** This repository ships the executable 7-layer corpus builder, leakage-free grouped splitter (`0` namespace/family/hash leaks), IAA calculator (Cohen's $\kappa$ and Krippendorff's $\alpha$), and the verified 505-declaration reference corpus in-tree. Scaling extraction to a 50k+ external Mathlib corpus, conducting a 2,000-declaration human mathematician double-annotation campaign (`human-annotations` layer, enforced fail-closed against synthetic renderings), and fine-tuning external neural checkpoints remain out-of-tree operational campaigns per Global Constraint 11.
3. **Proof Motivation Boundary:** `WP5` narrates observable proof-state deltas (`context` and `goals`) and deliberately abstains from inventing ungrounded mathematical "intuition" or author intent not present in the `InfoTree`.
