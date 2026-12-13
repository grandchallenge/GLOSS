# ADR-0001: SemanticIR instead of direct source-to-English production architecture

- Status: Accepted
- Date: 2026-12-07
- Owners: Cartographer, Steward
- Related work packages: WP0, WP2, WP3, WP7

## Context

Direct source-to-English translation conflates Lean macro/notation sugar with elaborated dependent-type semantics, making loss accounting, binder-domain verification, and multi-mode rendering unauditable.

## Decision

All GLOSS production renderers (canonical, spoken, mathematical, pedagogical, summary, and constrained learned) consume a versioned, content-addressed SemanticIR v1 graph produced from elaborated Lean declarations.

## Alternatives considered

Direct LLM translation from raw Lean source or pretty-printer scraping was rejected because pretty-printer output drops implicit domain/coercion structure and prevents deterministic node-level coverage accounting.

## Consequences

- Every output clause aligns to deterministic SemanticIR node IDs or carries an explicit explanatory tag.
- Deterministic and learned renderers share one schema-validated intermediate contract.
- Breaking SemanticIR changes require major-version migration harnesses.

## Verification

`python scripts/validate_package.py && pytest/unittest tests/test_gloss_ir_and_render.py`

## Supersession

None.
