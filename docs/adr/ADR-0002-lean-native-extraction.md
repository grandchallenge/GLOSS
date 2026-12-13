# ADR-0002: Lean-native extraction and verification via Environment and InfoTree

- Status: Accepted
- Date: 2026-12-07
- Owners: Formalist, Mechanist
- Related work packages: WP1, WP2, WP5

## Context

External regex or grammar parsers for Lean 4 cannot resolve user macros, typeclass synthesis, coercions, or local binder contexts accurately.

## Decision

The Lean 4 package owns declaration lookup, Expr traversal, local-context type inference, InfoTree/SourceInfo alignment, proof-state capture, and definitional/kernel equivalence checks. Python tooling consumes validated JSON artifacts.

## Alternatives considered

Tree-sitter or standalone Python parsing of Lean syntax as semantic authority was rejected as unsound for dependent type theory.

## Consequences

- Imported-environment and elaboration-time InfoTree capability differences are explicitly serialized.
- Unresolved metavariables fail closed with E110 diagnostics.
- External Python components mirror deterministic rendering with strict parity tests rather than re-elaborating raw Lean.

## Verification

`cd scaffold && lake build && lake exe gloss --help`

## Supersession

None.
