# ADR-0007: Compilation is never sufficient for backtranslation faithfulness

- Status: Accepted
- Date: 2026-12-07
- Owners: Formalist, Adversary
- Related work packages: WP8, WP9

## Context

A backtranslated Lean statement (such as True or a weakened implication) can parse and typecheck cleanly in Lean while completely corrupting the original theorem's mathematical content.

## Decision

Backtranslation evaluation enforces a 6-level equivalence ladder (parse, elaborate, normalized-IR alpha-isomorphism, definitional equality, Lean-proved P <-> Q, human adjudication) paired with 12 contrastive semantic mutation families.

## Alternatives considered

Compile-only filtering (reporting success whenever Lean elaborates Q) was rejected as scientifically invalid.

## Consequences

- Every backtranslation run preserves all cycle intermediates: P, IR(P), E, Q, and IR(Q).
- Benchmarks report mutation rejection rates per mutation class alongside structural and kernel equivalence.
- No publication or UI surface may equate elaboration success with semantic equivalence.

## Verification

`python -m unittest tests/test_gloss_backtranslation.py`

## Supersession

None.
