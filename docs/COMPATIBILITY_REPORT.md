# GLOSS Toolchain Compatibility & Performance Hardening Report

## 1. Stable Production Pin vs Forward-Compatibility Rehearsal

| Track | Toolchain | Mathlib Lock | Status | Classification |
|---|---|---|---|---|
| **Stable Release Baseline** | `leanprover/lean4:v4.32.0` | `v4.32.0` | `VERIFIED` | Production baseline (`scaffold/lean-toolchain` + `scaffold/lake-manifest.json`) |
| **Forward Rehearsal (Non-Mutating)** | `leanprover/lean4:v4.33.0` | Separate lock required | `PASS` | `compatible_core_meta_requires_mathlib_lock_bump` |

- **Target `lean --version` Readback:** `Lean (version 4.33.0, x86_64-w64-windows-gnu, commit d8b18978322de05a8f3dba51ef03cf5461676c17, Release)`
- **Isolation Guarantee:** `scaffold/lean-toolchain` (`v4.32.0`) and `scaffold/lake-manifest.json` were not mutated during rehearsal (`docs/11` §Toolchain upgrades).
- **Compat Isolation Boundary:** Version-sensitive Lean APIs (`Frontend`, `InfoTree`, `Meta.ppGoal`, `String.trimAscii`) remain isolated in `scaffold/Gloss/Compat.lean` per `ADR-0008`.

## 2. Deterministic Rendering Latency Profile (`WP11` `< 100 ms` p95 Gate)

- **Total Renderings Profiled:** `1010` (`505` declarations × `2` modes)
- **Overall p50 Latency:** `2.7724 ms`
- **Overall p95 Latency:** `5.2457 ms` (Budget: `< 100.0 ms` -> `PASS`)
- **Overall p99 Latency:** `6.9742 ms`
- **Overall Max Latency:** `8.9496 ms`
