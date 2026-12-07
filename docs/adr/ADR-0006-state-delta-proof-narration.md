# ADR-0006: Proof narration grounded in before/after proof-state deltas

- Status: Accepted
- Date: 2026-12-07
- Owners: Formalist, Composer
- Related work packages: WP5, WP10

## Context

Tactic syntax alone (e.g., simp, aesop, rw, apply) does not state which hypotheses changed, which subgoals opened, or how witnesses were instantiated.

## Decision

Proof narration operates on verified (context_t, goals_t, tactic_t) -> (context_t+1, goals_t+1) transitions and computed state deltas; tactic adapters must verify observed deltas, and mathematical motivation narration remains labeled experimental.

## Alternatives considered

Template translation of tactic AST strings without inspecting goal deltas was rejected as frequently misleading.

## Consequences

- Operational and logical narration tiers report verified context/goal transitions and metavariable correspondence.
- Automation tactics (simp, aesop, omega, grind) report observed state effects and exposed lemmas without invented human proofs.
- Ambiguous goal correspondence emits explicit warnings.

## Verification

`python -m unittest tests/test_gloss_trace.py`

## Supersession

None.
