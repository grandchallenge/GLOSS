# ADR-0004: Explicit node-level loss accounting across all rendering modes

- Status: Accepted
- Date: 2026-12-07
- Owners: Formalist, Verifier
- Related work packages: WP2, WP3, WP4, WP9

## Context

Conventional and summary renderings intentionally compress or elide formal structure, whereas partial or unsupported renderings omit content involuntarily. Treating both identically hides semantic risk.

## Decision

Every RenderingArtifact partitions material SemanticIR nodes into covered, compressed, elided, and unrendered sets, computing exact_coverage, effective_coverage, and unaccounted_loss deterministically.

## Alternatives considered

Scalar model confidence scores or BLEU/embedding similarity scores were rejected as non-authoritative diagnostics.

## Consequences

- No renderer may self-assign exact_structural when material nodes are compressed, elided, or unrendered.
- Explanatory additions never count toward formal node coverage.
- Any unrendered critical node forces faithfulness_status to partial (or rejection in learned mode).

## Verification

`python -m unittest tests/test_gloss_properties.py`

## Supersession

None.
