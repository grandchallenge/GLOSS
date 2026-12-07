# ADR-0008: Stable Lean/mathlib v4.32.0 toolchain pin and Gloss.Compat isolation

- Status: Accepted
- Date: 2026-12-07
- Owners: Mechanist, Cartographer
- Related work packages: WP0, WP1, WP11

## Context

Lean 4 metaprogramming, Expr helpers, and InfoTree APIs evolve across minor releases, threatening reproducible extraction and corpus hashes if dependencies float.

## Decision

Pin production Lean and mathlib to v4.32.0, isolate version-sensitive compiler and InfoTree hooks inside Gloss.Compat, and test v4.33.x exclusively in a non-gating forward-compatibility lane until a dedicated migration WP approves promotion.

## Alternatives considered

Tracking floating main/master of mathlib4 or upgrading silently to v4.33.x was rejected under Global Constraint 2.

## Consequences

- scaffold/lean-toolchain and scaffold/lakefile.toml remain locked to v4.32.0.
- Every artifact records lean_version, mathlib_version, project_commit, and extractor_commit.
- Forward-compatibility diffs are classified into semantic, alignment, pretty-print, or defect categories before adoption.

## Verification

`python scripts/validate_package.py && cd scaffold && lake build`

## Supersession

None.
