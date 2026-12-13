# ADR-0003: Controlled English as deterministic reference renderer

- Status: Accepted
- Date: 2026-12-07
- Owners: Grammarian, Formalist
- Related work packages: WP3, WP6, WP8

## Context

Natural mathematical prose routinely compresses binder types, quantifier scopes, and ambient assumptions, creating ambiguity when used as a ground-truth reference or backtranslation pivot.

## Decision

Canonical Controlled English is the total, offline, deterministic reference renderer and primary backtranslation pivot, realizing declarations in five ordered discourse zones with explicit quantifier and connective scope.

## Alternatives considered

Using fluent learned prose as the primary reference mode was rejected because fluency can mask omitted hypotheses and inverted polarity.

## Consequences

- Canonical mode requires zero network services or model weights.
- Canonical output achieves >=99.5% weighted material coverage on L0-L1 with zero unreported critical omissions.
- Parallel speech mode disambiguates auditory scope, symbols, and short-name collisions.

## Verification

`python -m unittest tests/test_gloss_ir_and_render.py tests/test_gloss_accessibility.py`

## Supersession

None.
