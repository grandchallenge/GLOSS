# ADR-0005: Learned proposal with governed Council rule promotion

- Status: Accepted
- Date: 2026-12-07
- Owners: Grammarian, Steward
- Related work packages: WP4, WP7

## Context

Scaling idiomatic mathematical phrasing across Mathlib requires hundreds of construct rules, but unreviewed automated rule induction risks silent semantic drift and rule collisions.

## Decision

Candidate rules may be mined via structural anti-unification or proposed by models, but production activation requires schema validation, positive and near-miss negative fixtures, zero unresolved precedence collisions, and Council review.

## Alternatives considered

Runtime self-modifying rule tables or suffix-based name matching were rejected due to collision and spoofing risks.

## Consequences

- Rules match fully qualified Lean symbol names and typed slot arities only.
- Rule registry SHA-256 is embedded in every RenderingArtifact for reproducibility.
- Deprecated rules retain tombstones and replacement IDs; rule IDs are never reused.

## Verification

`python -m unittest tests/test_gloss_rules.py`

## Supersession

None.
