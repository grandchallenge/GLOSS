# GLOSS Benchmark & Conformance Report

- **Run ID:** `gloss-eval-7f09f3a82980`
- **Git Commit:** `7f09f3a82980`
- **Toolchain:** Lean `v4.32.0` / Mathlib `v4.32.0`
- **Rule Registry Digest:** `sha256:40a022d500fa54fa79ce2ac9e038134979191397d378335a5e326dabd8830610`
- **Status:** `SUCCESS`

## 1. Hard Semantic Coverage & Bootstrap 95% Confidence Intervals

| Metric | Mean | 95% CI Low | 95% CI High | Denominator (`N`) |
|---|---|---|---|---|
| **Canonical Critical-Node Recall** | `1.000000` | `1.000000` | `1.000000` | `499` |
| **Exact Material Coverage** | `1.000000` | `1.000000` | `1.000000` | `499` |
| **Effective Material Coverage** | `1.000000` | `1.000000` | `1.000000` | `499` |
| **Explicit Opaque/Partial Abstentions** | `6` | — | — | `505` |

## 2. L0–L7 Benchmark Ladder Counts

| Level | Items Evaluated |
|---|---|
| `L0` | `137` |
| `L1` | `178` |
| `L2` | `94` |
| `L3` | `55` |
| `L4` | `41` |
| `L5` | `44` |
| `L6` | `18` |
| `L7` | `1` |

## 3. Contrastive Semantic Mutation Rejection by Class

| Mutation Class | Mutated Cases | Rejected | Rejection Rate |
|---|---|---|---|
| `drop_hypothesis` | `173` | `173` | `1.0000` |
| `reverse_implication` | `59` | `59` | `1.0000` |
| `swap_forall_exists` | `400` | `400` | `1.0000` |
| `move_binder_scope` | `5` | `5` | `1.0000` |
| `weaken_or_strengthen_relation` | `66` | `66` | `1.0000` |
| `reverse_relation` | `60` | `60` | `1.0000` |
| `reverse_composition` | `36` | `36` | `1.0000` |
| `change_mem_to_subset` | `10` | `10` | `1.0000` |
| `change_eq_to_iff_or_equiv` | `302` | `302` | `1.0000` |
| `drop_negation` | `43` | `43` | `1.0000` |
| `change_domain` | `113` | `113` | `1.0000` |
| `confuse_pointwise_uniform` | `5` | `5` | `1.0000` |

## 4. Executable Release Gates

| Gate | Pass |
|---|---|
| `leakage_audit_passed` | `PASS` |
| `zero_silent_critical_omissions` | `PASS` |
| `all_alignments_valid` | `PASS` |
| `canonical_critical_recall_ge_999` | `PASS` |
| `l0_l1_fixture_count_ge_250` | `PASS` |
| `promoted_construct_rules_ge_100` | `PASS` |
| `all_12_mutation_classes_exercised_and_rejected` | `PASS` |
| `all_release_gates_passed` | `PASS` |

> **Claim Boundary:** Compilation/elaboration (`Level 2`) is never counted as semantic equivalence. Generated English and proof narrations remain interpretations outside the Lean kernel TCB.
