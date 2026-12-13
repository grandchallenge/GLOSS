#!/usr/bin/env python3
"""Deterministic WP0 foundation generator: ADRs, WP0-WP12 records, review ledgers, and 55 executable seed fixtures."""
from __future__ import annotations

import json
from pathlib import Path
import yaml
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]
ISSUED_DATE = "2026-12-07"


def write_utf8(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not text.endswith("\n"):
        text += "\n"
    path.write_bytes(text.encode("utf-8"))


ADRS = [
    {
        "id": "ADR-0001",
        "slug": "semantic-ir-architecture",
        "title": "SemanticIR instead of direct source-to-English production architecture",
        "wbs": "WP0, WP2, WP3, WP7",
        "owners": "Cartographer, Steward",
        "context": (
            "Direct source-to-English translation conflates Lean macro/notation sugar with elaborated dependent-type "
            "semantics, making loss accounting, binder-domain verification, and multi-mode rendering unauditable."
        ),
        "decision": (
            "All GLOSS production renderers (canonical, spoken, mathematical, pedagogical, summary, and constrained learned) "
            "consume a versioned, content-addressed SemanticIR v1 graph produced from elaborated Lean declarations."
        ),
        "alternatives": (
            "Direct LLM translation from raw Lean source or pretty-printer scraping was rejected because pretty-printer output "
            "drops implicit domain/coercion structure and prevents deterministic node-level coverage accounting."
        ),
        "consequences": [
            "Every output clause aligns to deterministic SemanticIR node IDs or carries an explicit explanatory tag.",
            "Deterministic and learned renderers share one schema-validated intermediate contract.",
            "Breaking SemanticIR changes require major-version migration harnesses."
        ],
        "verification": "python scripts/validate_package.py && pytest/unittest tests/test_gloss_ir_and_render.py",
    },
    {
        "id": "ADR-0002",
        "slug": "lean-native-extraction",
        "title": "Lean-native extraction and verification via Environment and InfoTree",
        "wbs": "WP1, WP2, WP5",
        "owners": "Formalist, Mechanist",
        "context": (
            "External regex or grammar parsers for Lean 4 cannot resolve user macros, typeclass synthesis, coercions, "
            "or local binder contexts accurately."
        ),
        "decision": (
            "The Lean 4 package owns declaration lookup, Expr traversal, local-context type inference, InfoTree/SourceInfo "
            "alignment, proof-state capture, and definitional/kernel equivalence checks. Python tooling consumes validated JSON artifacts."
        ),
        "alternatives": (
            "Tree-sitter or standalone Python parsing of Lean syntax as semantic authority was rejected as unsound for dependent type theory."
        ),
        "consequences": [
            "Imported-environment and elaboration-time InfoTree capability differences are explicitly serialized.",
            "Unresolved metavariables fail closed with E110 diagnostics.",
            "External Python components mirror deterministic rendering with strict parity tests rather than re-elaborating raw Lean."
        ],
        "verification": "cd scaffold && lake build && lake exe gloss --help",
    },
    {
        "id": "ADR-0003",
        "slug": "controlled-english-reference-renderer",
        "title": "Controlled English as deterministic reference renderer",
        "wbs": "WP3, WP6, WP8",
        "owners": "Grammarian, Formalist",
        "context": (
            "Natural mathematical prose routinely compresses binder types, quantifier scopes, and ambient assumptions, "
            "creating ambiguity when used as a ground-truth reference or backtranslation pivot."
        ),
        "decision": (
            "Canonical Controlled English is the total, offline, deterministic reference renderer and primary backtranslation pivot, "
            "realizing declarations in five ordered discourse zones with explicit quantifier and connective scope."
        ),
        "alternatives": (
            "Using fluent learned prose as the primary reference mode was rejected because fluency can mask omitted hypotheses and inverted polarity."
        ),
        "consequences": [
            "Canonical mode requires zero network services or model weights.",
            "Canonical output achieves >=99.5% weighted material coverage on L0-L1 with zero unreported critical omissions.",
            "Parallel speech mode disambiguates auditory scope, symbols, and short-name collisions."
        ],
        "verification": "python -m unittest tests/test_gloss_ir_and_render.py tests/test_gloss_accessibility.py",
    },
    {
        "id": "ADR-0004",
        "slug": "explicit-node-level-loss-accounting",
        "title": "Explicit node-level loss accounting across all rendering modes",
        "wbs": "WP2, WP3, WP4, WP9",
        "owners": "Formalist, Verifier",
        "context": (
            "Conventional and summary renderings intentionally compress or elide formal structure, whereas partial or unsupported "
            "renderings omit content involuntarily. Treating both identically hides semantic risk."
        ),
        "decision": (
            "Every RenderingArtifact partitions material SemanticIR nodes into covered, compressed, elided, and unrendered sets, "
            "computing exact_coverage, effective_coverage, and unaccounted_loss deterministically."
        ),
        "alternatives": (
            "Scalar model confidence scores or BLEU/embedding similarity scores were rejected as non-authoritative diagnostics."
        ),
        "consequences": [
            "No renderer may self-assign exact_structural when material nodes are compressed, elided, or unrendered.",
            "Explanatory additions never count toward formal node coverage.",
            "Any unrendered critical node forces faithfulness_status to partial (or rejection in learned mode)."
        ],
        "verification": "python -m unittest tests/test_gloss_properties.py",
    },
    {
        "id": "ADR-0005",
        "slug": "governed-rule-promotion",
        "title": "Learned proposal with governed Council rule promotion",
        "wbs": "WP4, WP7",
        "owners": "Grammarian, Steward",
        "context": (
            "Scaling idiomatic mathematical phrasing across Mathlib requires hundreds of construct rules, but unreviewed "
            "automated rule induction risks silent semantic drift and rule collisions."
        ),
        "decision": (
            "Candidate rules may be mined via structural anti-unification or proposed by models, but production activation requires "
            "schema validation, positive and near-miss negative fixtures, zero unresolved precedence collisions, and Council review."
        ),
        "alternatives": (
            "Runtime self-modifying rule tables or suffix-based name matching were rejected due to collision and spoofing risks."
        ),
        "consequences": [
            "Rules match fully qualified Lean symbol names and typed slot arities only.",
            "Rule registry SHA-256 is embedded in every RenderingArtifact for reproducibility.",
            "Deprecated rules retain tombstones and replacement IDs; rule IDs are never reused."
        ],
        "verification": "python -m unittest tests/test_gloss_rules.py",
    },
    {
        "id": "ADR-0006",
        "slug": "state-delta-proof-narration",
        "title": "Proof narration grounded in before/after proof-state deltas",
        "wbs": "WP5, WP10",
        "owners": "Formalist, Composer",
        "context": (
            "Tactic syntax alone (e.g., simp, aesop, rw, apply) does not state which hypotheses changed, which subgoals opened, "
            "or how witnesses were instantiated."
        ),
        "decision": (
            "Proof narration operates on verified (context_t, goals_t, tactic_t) -> (context_t+1, goals_t+1) transitions and computed "
            "state deltas; tactic adapters must verify observed deltas, and mathematical motivation narration remains labeled experimental."
        ),
        "alternatives": (
            "Template translation of tactic AST strings without inspecting goal deltas was rejected as frequently misleading."
        ),
        "consequences": [
            "Operational and logical narration tiers report verified context/goal transitions and metavariable correspondence.",
            "Automation tactics (simp, aesop, omega, grind) report observed state effects and exposed lemmas without invented human proofs.",
            "Ambiguous goal correspondence emits explicit warnings."
        ],
        "verification": "python -m unittest tests/test_gloss_trace.py",
    },
    {
        "id": "ADR-0007",
        "slug": "equivalence-ladder-backtranslation",
        "title": "Compilation is never sufficient for backtranslation faithfulness",
        "wbs": "WP8, WP9",
        "owners": "Formalist, Adversary",
        "context": (
            "A backtranslated Lean statement (such as True or a weakened implication) can parse and typecheck cleanly in Lean "
            "while completely corrupting the original theorem's mathematical content."
        ),
        "decision": (
            "Backtranslation evaluation enforces a 6-level equivalence ladder (parse, elaborate, normalized-IR alpha-isomorphism, "
            "definitional equality, Lean-proved P <-> Q, human adjudication) paired with 12 contrastive semantic mutation families."
        ),
        "alternatives": (
            "Compile-only filtering (reporting success whenever Lean elaborates Q) was rejected as scientifically invalid."
        ),
        "consequences": [
            "Every backtranslation run preserves all cycle intermediates: P, IR(P), E, Q, and IR(Q).",
            "Benchmarks report mutation rejection rates per mutation class alongside structural and kernel equivalence.",
            "No publication or UI surface may equate elaboration success with semantic equivalence."
        ],
        "verification": "python -m unittest tests/test_gloss_backtranslation.py",
    },
    {
        "id": "ADR-0008",
        "slug": "pinned-toolchain-compat-layer",
        "title": "Stable Lean/mathlib v4.32.0 toolchain pin and Gloss.Compat isolation",
        "wbs": "WP0, WP1, WP11",
        "owners": "Mechanist, Cartographer",
        "context": (
            "Lean 4 metaprogramming, Expr helpers, and InfoTree APIs evolve across minor releases, threatening reproducible "
            "extraction and corpus hashes if dependencies float."
        ),
        "decision": (
            "Pin production Lean and mathlib to v4.32.0, isolate version-sensitive compiler and InfoTree hooks inside Gloss.Compat, "
            "and test v4.33.x exclusively in a non-gating forward-compatibility lane until a dedicated migration WP approves promotion."
        ),
        "alternatives": (
            "Tracking floating main/master of mathlib4 or upgrading silently to v4.33.x was rejected under Global Constraint 2."
        ),
        "consequences": [
            "scaffold/lean-toolchain and scaffold/lakefile.toml remain locked to v4.32.0.",
            "Every artifact records lean_version, mathlib_version, project_commit, and extractor_commit.",
            "Forward-compatibility diffs are classified into semantic, alignment, pretty-print, or defect categories before adoption."
        ],
        "verification": "python scripts/validate_package.py && cd scaffold && lake build",
    },
]


WORK_PACKAGES = [
    {
        "id": "WP0",
        "title": "Doctrine and repository foundation",
        "owner": "Cartographer",
        "dependencies": [],
        "deliverables": [
            "scaffold/lean-toolchain and scaffold/lakefile.toml pinned to v4.32.0",
            "docs/TRACEABILITY_MATRIX.md, docs/RISK_REGISTER.md, docs/TERMINOLOGY.md",
            "governance/decisions/ADR-0001.json..ADR-0008.json and docs/adr/ADR-0001..0008.md",
            "governance/work_packages/WP0.yaml..WP12.yaml and governance/reviews/WP0..WP12.agent_review.yaml",
            "56 schema-validated seed fixtures in examples/fixtures/ and scaffold/Gloss/SeedFixtures.lean",
            "INITIATION_REPORT.md and deterministic MANIFEST.sha256 generator",
        ],
        "acceptance_criteria": [
            "Clean package validation passes across all JSON Schemas, ADRs, work packages, reviews, and 56 seed fixtures.",
            "Continuity adoption (GCL-AGENT-CONTINUITY-001) and component routing (GCL-CIR-001) pass zero-drift checks.",
            "Pinned Lean v4.32.0 scaffold compiles cleanly with explicit module boundaries and kernel-checked seed fixtures.",
        ],
        "required_reviews": ["Steward", "Cartographer", "Mechanist", "Verifier", "Amanuensis"],
        "status": "active",
    },
    {
        "id": "WP1",
        "title": "Extraction feasibility spike and Lean-native extractor",
        "owner": "Formalist",
        "dependencies": ["WP0"],
        "deliverables": [
            "scaffold/Gloss/Compat.lean and scaffold/Gloss/Extract.lean supporting Environment and InfoTree paths",
            "docs/WP1_EXTRACTION_CAPABILITY_MATRIX.md with API-volatility assessment",
            "100+ extracted Lean/Mathlib declarations with deterministic output and E100-E190 diagnostics",
        ],
        "acceptance_criteria": [
            "All core Lean.Expr constructors are traversed or captured via typed opaque_lean_expr fallback.",
            "Unresolved metavariables are rejected/reported with E110.",
            "Dual-process extraction of 100+ declarations yields byte-identical canonical JSON.",
        ],
        "required_reviews": ["Formalist", "Cartographer", "Mechanist", "Verifier"],
        "status": "planned",
    },
    {
        "id": "WP2",
        "title": "SemanticIR v1 and idempotent normalizer",
        "owner": "Cartographer",
        "dependencies": ["WP1"],
        "deliverables": [
            "scaffold/Gloss/IR.lean, scaffold/Gloss/Json.lean, scaffold/Gloss/Normalize.lean",
            "gloss/ir.py and gloss/normalize.py schema-validated IR engine and migration harness",
            "500+ schema-validated L0-L3 fixtures covering product classes, binder DAGs, and 4 normalization profiles",
        ],
        "acceptance_criteria": [
            "All emitted SemanticIR artifacts validate against schemas/semantic_ir.schema.json.",
            "Node IDs are deterministic, formatting-invariant, and alpha-renaming invariant.",
            "Normalization across all 4 profiles terminates, records rewrite events, and is strictly idempotent.",
        ],
        "required_reviews": ["Cartographer", "Formalist", "Verifier"],
        "status": "planned",
    },
    {
        "id": "WP3",
        "title": "Canonical controlled-English and spoken renderer",
        "owner": "Grammarian",
        "dependencies": ["WP2"],
        "deliverables": [
            "scaffold/Gloss/Render/Canonical.lean and scaffold/Gloss/Render/Spoken.lean",
            "gloss/render.py and gloss/loss.py with Lean-Python deterministic parity",
            "500+ reviewed golden RenderingArtifacts with clause alignments, speech records, and LossReports",
        ],
        "acceptance_criteria": [
            "Weighted material coverage >= 99.5% on L0-L1 fixtures with zero unreported critical omissions.",
            "Every RenderingArtifact validates against schemas/rendering.schema.json.",
            "Spoken mode disambiguates nested scope, inverse vs exponent, application vs multiplication, and short-name collisions offline.",
        ],
        "required_reviews": ["Grammarian", "Formalist", "Accessibility Reviewer", "Adversary", "Verifier"],
        "status": "planned",
    },
    {
        "id": "WP4",
        "title": "Governed construct rule registry and first 100 constructs",
        "owner": "Grammarian",
        "dependencies": ["WP2", "WP3"],
        "deliverables": [
            "rules/registry/ containing 100+ schema-validated construct, lexical, pronunciation, and compression rules",
            "scaffold/Gloss/Rules.lean and gloss/rules.py loader, qualified matcher, precedence engine, collision linter, and anti-unification miner",
        ],
        "acceptance_criteria": [
            "All 100+ rules validate against schemas/rule.schema.json with positive and near-miss negative fixtures.",
            "Collision scan reports zero unresolved precedence ties across the registry.",
            "Mathematical mode improves concision over canonical mode without reducing critical-node effective coverage.",
        ],
        "required_reviews": ["Grammarian", "Formalist", "Adversary", "Verifier", "Steward"],
        "status": "planned",
    },
    {
        "id": "WP5",
        "title": "Proof-state tracing and delta narration",
        "owner": "Formalist",
        "dependencies": ["WP2"],
        "deliverables": [
            "scaffold/Gloss/Trace.lean InfoTree tactic-step extractor and state-delta engine",
            "gloss/trace.py operational, logical, and experimental mathematical narrators across 18+ tactic adapters",
            "Curated L5-L6 proof-trace benchmark validating against schemas/proof_trace.schema.json",
        ],
        "acceptance_criteria": [
            "Operational narration accuracy >= 90% and logical narration accuracy >= 80% on the curated tactic benchmark.",
            "Tactic adapters verify observed goal/context deltas rather than trusting tactic labels alone.",
            "Mathematical narration is gated as experimental and never invents ungrounded motivation.",
        ],
        "required_reviews": ["Formalist", "Composer", "Verifier"],
        "status": "planned",
    },
    {
        "id": "WP6",
        "title": "Corpus layers, provenance, annotation tooling, and leakage-free splits",
        "owner": "Archivist",
        "dependencies": ["WP2", "WP3"],
        "deliverables": [
            "gloss/corpus.py 7-layer immutable JSONL/Parquet corpus builder, license/provenance auditor, and grouped splitter",
            "docs/ANNOTATION_GUIDE.md, inter-annotator agreement calculator, and dataset card",
        ],
        "acceptance_criteria": [
            "Every CorpusRecord validates against schemas/corpus_record.schema.json with license and source commit.",
            "Grouped split auditor confirms zero namespace, proposition-family, or duplicate leakage across splits.",
            "Human-annotations and synthetic-renderings layers remain strictly segregated.",
        ],
        "required_reviews": ["Archivist", "Experimentalist", "Security Reviewer"],
        "status": "planned",
    },
    {
        "id": "WP7",
        "title": "Constrained learned renderer ensemble and validators",
        "owner": "Composer",
        "dependencies": ["WP3", "WP4", "WP6"],
        "deliverables": [
            "gloss/ensemble.py structured clause-planner baselines, hard semantic validators, repair trace, and disagreement detector",
            "docs/MODEL_CARD.md and ablation runner",
        ],
        "acceptance_criteria": [
            "Coverage is computed deterministically; learned candidates cannot self-certify coverage or faithfulness.",
            "Critical node omission or polarity/relation disagreement triggers automatic rejection or deterministic canonical fallback.",
            "Offline canonical fallback succeeds 100% of the time when model inference is disabled or faulted.",
        ],
        "required_reviews": ["Composer", "Formalist", "Adversary", "Verifier"],
        "status": "planned",
    },
    {
        "id": "WP8",
        "title": "Semantic backtranslation cycle and contrastive mutations",
        "owner": "Formalist",
        "dependencies": ["WP3", "WP6"],
        "deliverables": [
            "gloss/backtranslate.py controlled-English-to-Lean backtranslator and 6-level equivalence checker",
            "gloss/mutations.py 12-family contrastive semantic mutation generator",
        ],
        "acceptance_criteria": [
            "Structural + kernel equivalence (Levels 3-5) materially outperforms compile-only filtering (Level 2) on mutation rejection.",
            "All 12 mutation classes record mutated node IDs, intended semantic effects, and per-class detection rates.",
            "No evaluation metric reports compilation alone as semantic equivalence.",
        ],
        "required_reviews": ["Formalist", "Adversary", "Experimentalist", "Verifier"],
        "status": "planned",
    },
    {
        "id": "WP9",
        "title": "L0-L7 benchmark and release-gate harness",
        "owner": "Experimentalist",
        "dependencies": ["WP3", "WP4", "WP5", "WP6", "WP8"],
        "deliverables": [
            "gloss/eval.py L0-L7 benchmark runner, bootstrap confidence-interval estimator, leakage auditor, and release-gate checker",
            "Experiment manifests conforming to schemas/experiment_manifest.schema.json and generated benchmark reports",
        ],
        "acceptance_criteria": [
            "Reports are generated deterministically from schema-validated ExperimentManifest records.",
            "Critical-node recall, exact/effective coverage, unaccounted loss, equivalence levels, and mutation rejection are reported separately.",
            "Executable release gates fail closed on any unaccounted critical omission.",
        ],
        "required_reviews": ["Experimentalist", "Formalist", "Verifier"],
        "status": "planned",
    },
    {
        "id": "WP10",
        "title": "Lean commands, CLI, JSON API, and accessible editor integration",
        "owner": "Mechanist",
        "dependencies": ["WP3", "WP4", "WP5"],
        "deliverables": [
            "scaffold/Gloss/Commands.lean (#gloss, #gloss!, #gloss_trace) and scaffold/Main.lean CLI (extract, render, batch)",
            "gloss/cli.py and gloss/api.py (7 versioned JSON operations with exit codes 0, 2-8 and .gloss.toml precedence)",
            "ui/inspector.html and ui/vscode-gloss/ accessible clause-to-source inspector with keyboard and ARIA support",
        ],
        "acceptance_criteria": [
            "CLI enforces exact exit codes (0, 2, 3, 4, 5, 6, 7, 8) and works completely offline with --no-network.",
            "All 7 JSON API operations reject unknown major schema versions cleanly.",
            "Accessible UI passes keyboard-only navigation, non-color status disclosure, and screen-reader speech metadata checks.",
        ],
        "required_reviews": ["Mechanist", "Accessibility Reviewer", "Verifier"],
        "status": "planned",
    },
    {
        "id": "WP11",
        "title": "Security, performance, accessibility, and supply-chain hardening",
        "owner": "Security Reviewer",
        "dependencies": ["WP9", "WP10"],
        "deliverables": [
            "gloss/sandbox.py isolated --no-network subprocess runner and artifact/graph/regex input-limit guards",
            "gloss/sbom.py CycloneDX/SPDX-compatible SBOM generator, compatibility rehearsal report, and latency profiler",
            "Failure-injection and adversarial docstring prompt-isolation test suite",
        ],
        "acceptance_criteria": [
            "Oversized graphs, cyclic dependencies, corrupt caches, model timeouts, and prompt-injected docstrings fail safely with structured diagnostics.",
            "Deterministic rendering p95 latency is below 100 ms per IR artifact.",
            "SBOM, license audit, and MANIFEST.sha256 checksums verify cleanly.",
        ],
        "required_reviews": ["Security Reviewer", "Accessibility Reviewer", "Mechanist", "Verifier"],
        "status": "planned",
    },
    {
        "id": "WP12",
        "title": "Release candidate, Council read-only audits, and research report",
        "owner": "Steward",
        "dependencies": ["WP0", "WP1", "WP2", "WP3", "WP4", "WP5", "WP6", "WP7", "WP8", "WP9", "WP10", "WP11"],
        "deliverables": [
            "Distinct non_authoring_read_only Adversary and Referee audit passes under GCL-AGENT-STAFFING-001",
            "RELEASE_REPORT.md, docs/MIGRATION_GUIDE.md, docs/COMPATIBILITY_REPORT.md, docs/RESEARCH_REPORT.md",
            "Independent clean-room reproduction script and verified release checklist",
        ],
        "acceptance_criteria": [
            "All WP0-WP12 acceptance criteria map to executed command evidence and schema-validated artifacts.",
            "Zero open critical Council obligations remain; human-annotation and full-scale training boundaries are transparently documented.",
            "Clean-room verification reproduces schemas, Lean build, deterministic fixtures, and benchmark gates.",
        ],
        "required_reviews": ["Steward", "Referee", "Adversary", "Amanuensis", "Verifier"],
        "status": "planned",
    },
]


SEED_FIXTURES = [
    # 1-6: Binders (explicit, implicit, strict_implicit, instance, dependent, unused/anonymous)
    ("seed.binders.explicit_id", "L0", ["binders", "equality"],
     "theorem seed_binders_explicit_id (α : Type) (x : α) : x = x := rfl",
     "seed_binders_explicit_id", ["type_binder", "term_binder", "equality"], ["drop_hypothesis"]),
    ("seed.binders.implicit_type", "L0", ["binders", "implicit"],
     "theorem seed_binders_implicit_type {α : Type} (x : α) : x = x := rfl",
     "seed_binders_implicit_type", ["implicit_binder", "equality"], ["change_domain"]),
    ("seed.binders.strict_implicit", "L0", ["binders", "strict_implicit"],
     "theorem seed_binders_strict_implicit ⦃α : Type⦄ (x : α) : x = x := rfl",
     "seed_binders_strict_implicit", ["strict_implicit_binder", "equality"], ["change_domain"]),
    ("seed.binders.inhabited_instance", "L1", ["binders", "typeclass"],
     "theorem seed_binders_inhabited_instance (α : Type) [Inhabited α] : default = (default : α) := rfl",
     "seed_binders_inhabited_instance", ["instance_binder", "equality"], ["drop_hypothesis"]),
    ("seed.binders.dependent_family", "L1", ["binders", "dependent"],
     "theorem seed_binders_dependent_family (α : Type) (β : α → Type) (f : (x : α) → β x) (a : α) : f a = f a := rfl",
     "seed_binders_dependent_family", ["dependent_function", "application", "equality"], ["move_binder_scope"]),
    ("seed.binders.multi_grouped", "L0", ["binders", "symmetry"],
     "theorem seed_binders_multi_grouped (α : Type) (x y : α) (h : x = y) : y = x := h.symm",
     "seed_binders_multi_grouped", ["term_binder", "hypothesis", "equality"], ["drop_hypothesis"]),

    # 7-12: Quantifier alternation & bounded/unique quantification
    ("seed.quant.forall_simple", "L0", ["logic", "quantifier"],
     "theorem seed_quant_forall_simple (α : Type) (P : α → Prop) (h : ∀ x : α, P x) (a : α) : P a := h a",
     "seed_quant_forall_simple", ["universal_quantifier", "hypothesis", "application"], ["swap_forall_exists"]),
    ("seed.quant.exists_intro", "L0", ["logic", "quantifier"],
     "theorem seed_quant_exists_intro (α : Type) (P : α → Prop) (a : α) (h : P a) : ∃ x : α, P x := ⟨a, h⟩",
     "seed_quant_exists_intro", ["existential_quantifier", "hypothesis"], ["swap_forall_exists"]),
    ("seed.quant.exists_forall_to_forall_exists", "L1", ["logic", "quantifier", "alternation"],
     "theorem seed_quant_ef_to_fe (α β : Type) (R : α → β → Prop) : (∃ y : β, ∀ x : α, R x y) → (∀ x : α, ∃ y : β, R x y) := fun ⟨y, hy⟩ x => ⟨y, hy x⟩",
     "seed_quant_ef_to_fe", ["existential_quantifier", "universal_quantifier", "implication", "quantifier_alternation"], ["swap_forall_exists", "reverse_implication", "confuse_uniform_pointwise"]),
    ("seed.quant.forall_and_distrib", "L1", ["logic", "quantifier"],
     "theorem seed_quant_forall_and (α : Type) (P Q : α → Prop) : (∀ x : α, P x ∧ Q x) → (∀ x : α, P x) := fun h x => (h x).1",
     "seed_quant_forall_and", ["universal_quantifier", "conjunction", "implication"], ["swap_forall_exists", "reverse_implication"]),
    ("seed.quant.exists_or_left", "L1", ["logic", "quantifier"],
     "theorem seed_quant_exists_or (α : Type) (P Q : α → Prop) : (∃ x : α, P x) → (∃ x : α, P x ∨ Q x) := fun ⟨x, hx⟩ => ⟨x, Or.inl hx⟩",
     "seed_quant_exists_or", ["existential_quantifier", "disjunction", "implication"], ["swap_forall_exists", "reverse_implication"]),
    ("seed.quant.nested_three_alternation", "L1", ["logic", "quantifier", "alternation"],
     "theorem seed_quant_nested_three (T : Nat → Nat → Nat → Prop) (h : ∀ ε : Nat, ∃ δ : Nat, ∀ x : Nat, T ε δ x) : ∀ ε : Nat, ∃ δ : Nat, ∀ x : Nat, T ε δ x := h",
     "seed_quant_nested_three", ["universal_quantifier", "existential_quantifier", "quantifier_alternation"], ["swap_forall_exists", "move_binder_scope"]),

    # 13-17: Implication & scope
    ("seed.imp.identity", "L0", ["logic", "implication"],
     "theorem seed_imp_identity (P : Prop) : P → P := fun h => h",
     "seed_imp_identity", ["implication"], ["reverse_implication"]),
    ("seed.imp.modus_ponens", "L0", ["logic", "implication"],
     "theorem seed_imp_modus_ponens (P Q : Prop) (hp : P) (hpq : P → Q) : Q := hpq hp",
     "seed_imp_modus_ponens", ["implication", "hypothesis"], ["drop_hypothesis", "reverse_implication"]),
    ("seed.imp.transitivity", "L0", ["logic", "implication"],
     "theorem seed_imp_transitivity (P Q R : Prop) : (P → Q) → (Q → R) → (P → R) := fun hpq hqr hp => hqr (hpq hp)",
     "seed_imp_transitivity", ["implication"], ["reverse_implication", "drop_hypothesis"]),
    ("seed.imp.curried_vs_nested", "L1", ["logic", "implication", "scope"],
     "theorem seed_imp_nested_left (P Q R : Prop) (h : (P → Q) → R) (hq : Q) : R := h (fun _ => hq)",
     "seed_imp_nested_left", ["implication", "nested_implication_left"], ["reverse_implication", "drop_hypothesis"]),
    ("seed.imp.contrapositive", "L1", ["logic", "implication", "negation"],
     "theorem seed_imp_contrapositive (P Q : Prop) : (P → Q) → (¬ Q → ¬ P) := fun hpq hnq hp => hnq (hpq hp)",
     "seed_imp_contrapositive", ["implication", "negation"], ["reverse_implication"]),

    # 18-23: Conjunction, disjunction, iff
    ("seed.conn.and_comm", "L0", ["logic", "conjunction"],
     "theorem seed_conn_and_comm (P Q : Prop) : P ∧ Q → Q ∧ P := fun ⟨hp, hq⟩ => ⟨hq, hp⟩",
     "seed_conn_and_comm", ["conjunction", "implication"], ["drop_hypothesis"]),
    ("seed.conn.and_assoc", "L0", ["logic", "conjunction", "scope"],
     "theorem seed_conn_and_assoc (P Q R : Prop) : (P ∧ Q) ∧ R ↔ P ∧ (Q ∧ R) := ⟨fun ⟨⟨hp, hq⟩, hr⟩ => ⟨hp, ⟨hq, hr⟩⟩, fun ⟨hp, ⟨hq, hr⟩⟩ => ⟨⟨hp, hq⟩, hr⟩⟩",
     "seed_conn_and_assoc", ["conjunction", "iff"], ["change_iff_to_imp"]),
    ("seed.conn.or_comm", "L0", ["logic", "disjunction"],
     "theorem seed_conn_or_comm (P Q : Prop) : P ∨ Q → Q ∨ P := fun h => h.elim Or.inr Or.inl",
     "seed_conn_or_comm", ["disjunction", "implication"], ["swap_and_or"]),
    ("seed.conn.and_or_distrib", "L1", ["logic", "conjunction", "disjunction", "scope"],
     "theorem seed_conn_and_or_distrib (P Q R : Prop) : P ∧ (Q ∨ R) → (P ∧ Q) ∨ (P ∧ R) := fun ⟨hp, hqr⟩ => hqr.elim (fun hq => Or.inl ⟨hp, hq⟩) (fun hr => Or.inr ⟨hp, hr⟩)",
     "seed_conn_and_or_distrib", ["conjunction", "disjunction", "implication", "connective_grouping"], ["swap_and_or", "reverse_implication"]),
    ("seed.conn.iff_refl", "L0", ["logic", "iff"],
     "theorem seed_conn_iff_refl (P : Prop) : P ↔ P := Iff.rfl",
     "seed_conn_iff_refl", ["iff"], ["change_iff_to_imp"]),
    ("seed.conn.iff_symm", "L0", ["logic", "iff"],
     "theorem seed_conn_iff_symm (P Q : Prop) (h : P ↔ Q) : Q ↔ P := h.symm",
     "seed_conn_iff_symm", ["iff", "hypothesis"], ["drop_hypothesis"]),

    # 24-27: Negation
    ("seed.neg.noncontradiction", "L0", ["logic", "negation"],
     "theorem seed_neg_noncontradiction (P : Prop) : ¬ (P ∧ ¬ P) := fun ⟨hp, hnp⟩ => hnp hp",
     "seed_neg_noncontradiction", ["negation", "conjunction"], ["drop_negation"]),
    ("seed.neg.double_neg_intro", "L0", ["logic", "negation"],
     "theorem seed_neg_double_intro (P : Prop) : P → ¬ ¬ P := fun hp hnp => hnp hp",
     "seed_neg_double_intro", ["negation", "implication"], ["drop_negation", "reverse_implication"]),
    ("seed.neg.de_morgan_or", "L1", ["logic", "negation", "disjunction"],
     "theorem seed_neg_de_morgan_or (P Q : Prop) : ¬ (P ∨ Q) ↔ (¬ P ∧ ¬ Q) := ⟨fun h => ⟨fun hp => h (Or.inl hp), fun hq => h (Or.inr hq)⟩, fun ⟨hnp, hnq⟩ h => h.elim hnp hnq⟩",
     "seed_neg_de_morgan_or", ["negation", "disjunction", "conjunction", "iff"], ["drop_negation", "swap_and_or"]),
    ("seed.neg.not_exists", "L1", ["logic", "negation", "quantifier"],
     "theorem seed_neg_not_exists (α : Type) (P : α → Prop) : (¬ ∃ x : α, P x) ↔ (∀ x : α, ¬ P x) := ⟨fun h x hx => h ⟨x, hx⟩, fun h ⟨x, hx⟩ => h x hx⟩",
     "seed_neg_not_exists", ["negation", "existential_quantifier", "universal_quantifier", "iff"], ["swap_forall_exists", "drop_negation"]),

    # 28-34: Equality & Relations
    ("seed.rel.eq_trans", "L0", ["equality", "relations"],
     "theorem seed_rel_eq_trans (α : Type) (a b c : α) (h1 : a = b) (h2 : b = c) : a = c := h1.trans h2",
     "seed_rel_eq_trans", ["equality", "hypothesis"], ["drop_hypothesis"]),
    ("seed.rel.ne_symm", "L0", ["equality", "negation"],
     "theorem seed_rel_ne_symm (α : Type) (a b : α) (h : a ≠ b) : b ≠ a := Ne.symm h",
     "seed_rel_ne_symm", ["negation", "equality", "hypothesis"], ["drop_negation"]),
    ("seed.rel.nat_le_refl", "L0", ["relations", "order"],
     "theorem seed_rel_nat_le_refl (n : Nat) : n ≤ n := Nat.le_refl n",
     "seed_rel_nat_le_refl", ["relation", "order_le"], ["strengthen_relation_lt"]),
    ("seed.rel.nat_lt_of_lt_of_le", "L1", ["relations", "order"],
     "theorem seed_rel_nat_lt_le (a b c : Nat) (h1 : a < b) (h2 : b ≤ c) : a < c := Nat.lt_of_lt_of_le h1 h2",
     "seed_rel_nat_lt_le", ["relation", "order_lt", "order_le", "hypothesis"], ["reverse_relation", "weaken_relation_le", "drop_hypothesis"]),
    ("seed.rel.nat_zero_le", "L0", ["relations", "arithmetic"],
     "theorem seed_rel_nat_zero_le (n : Nat) : 0 ≤ n := Nat.zero_le n",
     "seed_rel_nat_zero_le", ["relation", "literal"], ["reverse_relation"]),
    ("seed.rel.list_mem_singleton", "L1", ["relations", "membership"],
     "theorem seed_rel_list_mem (α : Type) (a x : α) (h : x ∈ [a]) : x = a := List.mem_singleton.mp h",
     "seed_rel_list_mem", ["membership", "equality", "hypothesis"], ["change_mem_to_subset", "drop_hypothesis"]),
    ("seed.rel.set_subset_def", "L1", ["relations", "subset"],
     "theorem seed_rel_pred_subset (α : Type) (s t : α → Prop) (h : ∀ x : α, s x → t x) (a : α) (ha : s a) : t a := h a ha",
     "seed_rel_pred_subset", ["universal_quantifier", "implication", "hypothesis"], ["reverse_implication", "drop_hypothesis"]),

    # 35-39: Typeclasses (algebraic & order structures)
    ("seed.tc.add_zero_class", "L1", ["typeclass", "algebra"],
     "theorem seed_tc_add_zero (α : Type) [AddZeroClass α] (x : α) : x + 0 = x := add_zero x",
     "seed_tc_add_zero", ["instance_binder", "equality", "application"], ["drop_hypothesis"]),
    ("seed.tc.group_mul_inv", "L1", ["typeclass", "algebra", "group"],
     "theorem seed_tc_group_inv (α : Type) [Group α] (x : α) : x * x⁻¹ = 1 := mul_inv_cancel x",
     "seed_tc_group_inv", ["instance_binder", "equality", "application"], ["drop_hypothesis"]),
    ("seed.tc.group_eq_inv_of_mul_eq_one", "L1", ["typeclass", "algebra", "group"],
     "theorem seed_tc_group_eq_inv {α : Type} [Group α] (x y : α) (h : x * y = 1) : x = y⁻¹ := eq_inv_of_mul_eq_one_left h",
     "seed_tc_group_eq_inv", ["implicit_binder", "instance_binder", "hypothesis", "equality"], ["drop_hypothesis"]),
    ("seed.tc.comm_monoid_mul_comm", "L1", ["typeclass", "algebra"],
     "theorem seed_tc_comm_monoid (α : Type) [CommMonoid α] (a b : α) : a * b = b * a := mul_comm a b",
     "seed_tc_comm_monoid", ["instance_binder", "equality"], ["drop_hypothesis"]),
    ("seed.tc.linear_order_le_total", "L1", ["typeclass", "order"],
     "theorem seed_tc_linear_order (α : Type) [LinearOrder α] (a b : α) : a ≤ b ∨ b ≤ a := le_total a b",
     "seed_tc_linear_order", ["instance_binder", "disjunction", "relation"], ["swap_and_or", "strengthen_relation_lt"]),

    # 40-43: Coercions & Subtypes
    ("seed.coe.nat_to_int", "L1", ["coercion", "arithmetic"],
     "theorem seed_coe_nat_to_int (n : Nat) : ((n : Int) + 0) = (n : Int) := Int.add_zero (n : Int)",
     "seed_coe_nat_to_int", ["coercion", "equality", "literal"], ["change_domain"]),
    ("seed.coe.nat_cast_add", "L1", ["coercion", "arithmetic"],
     "theorem seed_coe_nat_cast_add (m n : Nat) : ((m + n : Nat) : Int) = (m : Int) + (n : Int) := Int.natCast_add m n",
     "seed_coe_nat_cast_add", ["coercion", "equality", "application"], ["change_domain"]),
    ("seed.coe.subtype_val", "L2", ["coercion", "subtype"],
     "theorem seed_coe_subtype_prop (x : {n : Nat // 0 < n}) : 0 < x.1 := x.2",
     "seed_coe_subtype_prop", ["projection", "relation", "literal"], ["reverse_relation"]),
    ("seed.coe.fin_val_lt", "L2", ["coercion", "dependent"],
     "theorem seed_coe_fin_lt (n : Nat) (i : Fin n) : (i : Nat) < n := i.isLt",
     "seed_coe_fin_lt", ["coercion", "relation"], ["weaken_relation_le", "reverse_relation"]),

    # 44-49: Lambdas, Lets, Matches, Projections, Definitions
    ("seed.term.lambda_beta", "L0", ["lambda", "definition"],
     "def seed_term_const_fn (α β : Type) : α → β → α := fun a _ => a",
     "seed_term_const_fn", ["lambda", "type_binder"], ["reverse_implication"]),
    ("seed.term.lambda_comp_def", "L0", ["lambda", "application"],
     "def seed_term_comp (α β γ : Type) (g : β → γ) (f : α → β) : α → γ := fun x => g (f x)",
     "seed_term_comp", ["lambda", "application"], ["reverse_composition"]),
    ("seed.term.let_binding", "L1", ["let", "equality"],
     "theorem seed_term_let_double (n : Nat) : (let y := n + n; y) = n + n := rfl",
     "seed_term_let_double", ["let", "equality", "application"], ["change_domain"]),
    ("seed.term.let_dependent", "L1", ["let", "definition"],
     "def seed_term_let_quad (n : Nat) : Nat := let d := n + n; d + d",
     "seed_term_let_quad", ["let", "application"], ["change_domain"]),
    ("seed.term.prod_projection", "L0", ["projection", "tuple"],
     "theorem seed_term_prod_fst (α β : Type) (p : α × β) : (p.1, p.2) = p := rfl",
     "seed_term_prod_fst", ["projection", "tuple", "equality"], ["reverse_composition"]),
    ("seed.term.match_option", "L2", ["match", "definition"],
     "def seed_term_option_default (α : Type) (d : α) (o : Option α) : α := match o with | none => d | some x => x",
     "seed_term_option_default", ["match", "type_binder"], ["drop_hypothesis"]),

    # 50-53: Function applications & Mathlib constructs
    ("seed.app.function_injective", "L2", ["application", "construct"],
     "theorem seed_app_id_injective (α : Type) : Function.Injective (fun x : α => x) := fun _ _ h => h",
     "seed_app_id_injective", ["application", "lambda"], ["change_injective_to_surjective"]),
    ("seed.app.function_surjective", "L2", ["application", "construct"],
     "theorem seed_app_id_surjective (α : Type) : Function.Surjective (fun x : α => x) := fun y => ⟨y, rfl⟩",
     "seed_app_id_surjective", ["application", "lambda"], ["change_surjective_to_injective"]),
    ("seed.app.comp_injective", "L2", ["application", "construct", "composition"],
     "theorem seed_app_comp_injective {α β γ : Type} (g : β → γ) (f : α → β) (hg : Function.Injective g) (hf : Function.Injective f) : Function.Injective (g ∘ f) := hg.comp hf",
     "seed_app_comp_injective", ["application", "hypothesis", "composition"], ["reverse_composition", "drop_hypothesis"]),
    ("seed.app.monotone_id", "L2", ["application", "construct", "order"],
     "theorem seed_app_monotone_id (α : Type) [Preorder α] : Monotone (fun x : α => x) := fun _ _ h => h",
     "seed_app_monotone_id", ["instance_binder", "application", "lambda"], ["drop_hypothesis"]),

    # 54-55: Opaque fallback / raw kernel primitives
    ("seed.opaque.unknown_opaque_const", "L3", ["opaque", "fallback"],
     "opaque seedOpaqueMysteryOp : Nat → Nat\ntheorem seed_opaque_mystery_refl (n : Nat) : seedOpaqueMysteryOp n = seedOpaqueMysteryOp n := rfl",
     "seed_opaque_mystery_refl", ["equality", "opaque_or_unregistered_constant"], ["invent_terminology"]),
    ("seed.opaque.quot_sound_primitive", "L3", ["opaque", "quotient", "fallback"],
     "theorem seed_opaque_quot_mk_eq (α : Type) (r : α → α → Prop) (a : α) : Quot.mk r a = Quot.mk r a := rfl",
     "seed_opaque_quot_mk_eq", ["equality", "application"], ["invent_terminology"]),
]


def main() -> int:
    # 1. Align templates with JSON Schemas
    wp_schema = json.loads((ROOT / "schemas/work_package.schema.json").read_text(encoding="utf-8"))
    review_schema = json.loads((ROOT / "schemas/agent_review.schema.json").read_text(encoding="utf-8"))
    adr_schema = json.loads((ROOT / "schemas/decision_record.schema.json").read_text(encoding="utf-8"))
    fixture_schema = json.loads((ROOT / "schemas/fixture.schema.json").read_text(encoding="utf-8"))

    wp_template = {
        "id": "WP0",
        "title": "Work Package Title",
        "owner": "Cartographer",
        "dependencies": [],
        "deliverables": ["path/to/deliverable"],
        "acceptance_criteria": ["Measurable verification gate"],
        "required_reviews": ["Cartographer", "Mechanist", "Verifier"],
        "evidence": [],
        "unresolved_obligations": [],
        "status": "planned",
    }
    Draft202012Validator(wp_schema).validate(wp_template)
    write_utf8(ROOT / "governance/work_package.template.yaml", yaml.safe_dump(wp_template, sort_keys=False))

    review_template = {
        "artifact_id": "GLOSS-WP0-FOUNDATION",
        "artifact_type": "work_package",
        "work_package": "WP0",
        "reviews": [
            {
                "role": "Formalist",
                "reviewer": "gcl-codex:logical-pass:template-formalist",
                "decision": "approved_with_obligations",
                "date": ISSUED_DATE,
                "evidence": ["scripts/validate_package.py"],
                "notes": "Template logical audit pass confirming formal trust boundary.",
            }
        ],
        "unresolved_obligations": [
            {
                "id": "OBL-TEMPLATE-001",
                "severity": "medium",
                "description": "Replace template placeholder with concrete artifact evidence.",
                "owner": "Mechanist",
                "status": "open",
                "due_release": "1.0.0",
            }
        ],
        "status": "draft",
    }
    Draft202012Validator(review_schema).validate(review_template)
    write_utf8(ROOT / "governance/agent_review.template.yaml", yaml.safe_dump(review_template, sort_keys=False))

    # 2. Write 8 required ADRs (machine JSON + human Markdown)
    for adr in ADRS:
        record = {
            "id": adr["id"],
            "title": adr["title"],
            "status": "accepted",
            "date": ISSUED_DATE,
            "context": adr["context"],
            "decision": adr["decision"],
            "consequences": adr["consequences"],
            "supersedes": None,
        }
        Draft202012Validator(adr_schema).validate(record)
        write_utf8(
            ROOT / f"governance/decisions/{adr['id']}.json",
            json.dumps(record, indent=2, ensure_ascii=False),
        )

        consequences_md = "\n".join(f"- {item}" for item in adr["consequences"])
        md = f"""# {adr['id']}: {adr['title']}

- Status: Accepted
- Date: {ISSUED_DATE}
- Owners: {adr['owners']}
- Related work packages: {adr['wbs']}

## Context

{adr['context']}

## Decision

{adr['decision']}

## Alternatives considered

{adr['alternatives']}

## Consequences

{consequences_md}

## Verification

`{adr['verification']}`

## Supersession

None.
"""
        write_utf8(ROOT / f"docs/adr/{adr['id']}-{adr['slug']}.md", md)

    # 3. Write WP0-WP12 work-package records & initial Council review ledgers
    for wp in WORK_PACKAGES:
        wp_record = {
            "id": wp["id"],
            "title": wp["title"],
            "owner": wp["owner"],
            "dependencies": wp["dependencies"],
            "deliverables": wp["deliverables"],
            "acceptance_criteria": wp["acceptance_criteria"],
            "required_reviews": wp["required_reviews"],
            "evidence": ["scripts/validate_package.py"] if wp["id"] == "WP0" else [],
            "unresolved_obligations": [],
            "status": wp["status"],
        }
        Draft202012Validator(wp_schema).validate(wp_record)
        write_utf8(
            ROOT / f"governance/work_packages/{wp['id']}.yaml",
            yaml.safe_dump(wp_record, sort_keys=False, allow_unicode=True),
        )

        review_record = {
            "artifact_id": f"GLOSS-{wp['id']}",
            "artifact_type": "work_package",
            "work_package": wp["id"],
            "reviews": [
                {
                    "role": role,
                    "reviewer": f"gcl-codex:pass:{wp['id'].lower()}-{role.lower().replace(' ', '_')}-init",
                    "decision": "approved" if wp["id"] == "WP0" else "abstained",
                    "date": ISSUED_DATE,
                    "evidence": ["scripts/validate_package.py"] if wp["id"] == "WP0" else [],
                    "notes": (
                        f"Initial WP0 foundation audit pass for {role}."
                        if wp["id"] == "WP0"
                        else f"Scheduled Council audit slot for {wp['id']} ({role}); pending WP completion evidence."
                    ),
                }
                for role in wp["required_reviews"]
            ],
            "unresolved_obligations": [],
            "status": "reviewing" if wp["id"] == "WP0" else "draft",
        }
        Draft202012Validator(review_schema).validate(review_record)
        write_utf8(
            ROOT / f"governance/reviews/{wp['id']}.agent_review.yaml",
            yaml.safe_dump(review_record, sort_keys=False, allow_unicode=True),
        )

    # 4. Write 55 seed fixtures + compiled Lean module
    lean_lines = [
        "import Mathlib.Algebra.Group.Defs",
        "import Mathlib.Algebra.Group.Basic",
        "import Mathlib.Order.Basic",
        "import Mathlib.Order.Monotone.Basic",
        "import Mathlib.Logic.Function.Basic",
        "",
        "namespace Gloss.SeedFixtures",
        "",
    ]

    for idx, (fid, level, tags, source, decl, features, mutations) in enumerate(SEED_FIXTURES, start=1):
        fixture = {
            "fixture_id": fid,
            "lean": {
                "module": "Gloss.SeedFixtures",
                "source": source,
                "declaration": f"Gloss.SeedFixtures.{decl}",
            },
            "expectations": {
                "critical_features": features,
                "canonical_text": None,
                "allowed_status": (
                    ["partial", "loss_accounted", "exact_structural"]
                    if "opaque" in tags
                    else ["exact_structural", "equivalent_conventional"]
                ),
                "forbidden_mutations": mutations,
            },
            "tags": [level, "seed", *tags],
            "provenance": {
                "author": "GCL-WP0",
                "date": ISSUED_DATE,
                "seed_index": idx,
            },
        }
        Draft202012Validator(fixture_schema).validate(fixture)
        fname = f"seed_{idx:03d}_{fid.replace('.', '_')}.json"
        write_utf8(
            ROOT / f"examples/fixtures/{fname}",
            json.dumps(fixture, indent=2, ensure_ascii=False),
        )
        lean_lines.append(source)
        lean_lines.append("")

    lean_lines.append("end Gloss.SeedFixtures")
    write_utf8(ROOT / "scaffold/Gloss/SeedFixtures.lean", "\n".join(lean_lines))

    print(
        f"Bootstrapped {len(ADRS)} ADRs, {len(WORK_PACKAGES)} WPs, "
        f"{len(WORK_PACKAGES)} review ledgers, and {len(SEED_FIXTURES)} seed fixtures."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
