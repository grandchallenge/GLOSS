# GLOSS Human Annotation Guide (`WP6`)

Version: 1.0.0  
Authority: `docs/08_DATA_BACKTRANSLATION.md`, `docs/02_TRUST_SEMANTICS_LOSS.md`, `docs/TERMINOLOGY.md`

## 1. Annotator Package & Isolation Rules

1. Every annotator receives:
   - The exact Lean declaration source and pinned `v4.32.0` module context;
   - The deterministic **Canonical Controlled English** rendering and its `SemanticIR` node table;
   - Optional surrounding module definitions.
2. **Strict Human/Synthetic Separation**: Human annotators must author or adjudicate prose directly. Machine-paraphrased outputs belong exclusively to `synthetic-renderings` and MUST NEVER be committed to `human-annotations`.

## 2. Required Annotation Outputs

For each declaration item:
1. **Natural Mathematical Prose**: Concise, idiomatic mathematical English preserving every critical quantifier, domain, hypothesis, polarity, and relation direction.
2. **Clause-to-Node Alignment**: Map each formal sentence/clause to the `SemanticIR` `node_ids` it realizes. Mark pedagogical background sentences with `kind` in `{"definition_expansion", "background_fact", "motivation"}` and `node_ids: []`.
3. **Compression & Elision Labels**: Whenever conventional phrasing compresses a coercion or ambient carrier, tag the affected node ID as `compressed` or `elided` with a reason code.
4. **Accept / Reject Judgment**: Binary faithfulness verdict (`accept` iff zero critical semantic omissions or inversions exist).

## 3. Double Annotation & Expert Adjudication Protocol

- Benchmark items (`public_test`, `private_conformance`) require independent double annotation (`annotator_a`, `annotator_b`).
- Inter-annotator agreement is measured via `gloss.corpus.compute_annotator_agreement` (reporting observed agreement, **Cohen's $\kappa$**, and **mean clause-node alignment F1**).
- Any item with binary disagreement (`accept` vs `reject`) or alignment F1 below `0.80` is automatically routed to `adjudication_required_ids` for Formalist domain-expert resolution.
