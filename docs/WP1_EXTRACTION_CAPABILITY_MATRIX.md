# WP1 Extraction Feasibility Spike: Capability Matrix & API Volatility Report

- **Work Package:** `WP1`
- **Baseline Toolchain:** `leanprover/lean4:v4.32.0` / `mathlib4` `v4.32.0`
- **Bound Parent Checkpoint:** `8bb5e9d9d7f2e9c95231bd01c91dc4922beb99e3` (`WP0`)
- **Modules:** `scaffold/Gloss/Compat.lean`, `scaffold/Gloss/IR.lean`, `scaffold/Gloss/Extract.lean`, `scaffold/Main.lean`

---

## 1. Imported-Environment vs. Source-Elaboration (`InfoTree`) Capability Matrix

Both extraction paths were implemented and evaluated in `Gloss.Extract`:

| Capability Dimension | Imported-Environment Path (`extractDeclaration`) | Source-Elaboration + `InfoTree` Path (`extractFromSource`) | Serialization & Policy |
|---|---|---|---|
| **Semantic Authority (`Expr` + `Environment`)** | Full kernel-accepted `ConstantInfo` (`type`, `value`, universe params, typeclass instances). | Full kernel-accepted `ConstantInfo` in post-command `Frontend.State.commandState.env`. | Identical normalized node graphs and structural hashes across both paths. |
| **Declaration Lookup Throughput** | High-throughput batch mode (`>100` declarations/sec once `.olean` modules load). | Elaboration-bound (`0.2s–3s` per file depending on imports and tactics). | Use Imported-Environment for batch corpus extraction (`WP6`); use `InfoTree` for interactive editor/file inspection (`WP10`) and proof tracing (`WP5`). |
| **Exact Byte Source Spans (`start_byte`, `end_byte`)** | Unavailable as byte offsets (`findDeclarationRanges?` stores UTF-16 line/column ranges only; serialized honestly as `provenance: "reconstructed"` or `"absent"`). | Full byte-exact spans via `TermInfo.stx.getPos?` / `getTailPos?` (`provenance: "original"` or `"synthetic"`, `confidence: "exact"`). | Never fabricate byte offsets (`docs/04`). Capability differences are serialized in `SemanticIR.spans`. |
| **Local Binder Context & Types** | Reconstructed deterministically via `withLocalDecl` / `withLetDecl` and `Meta.isProp`. | Available both via `TermInfo.lctx` and `MetaM` telescope traversal. | Unified `MetaM` traversal guarantees identical binder IDs and dependency DAGs. |
| **Proof-State Transitions (`TacticInfo`)** | Not retained in `.olean` imports (`E180` if proof trace requested without source). | Complete `mctxBefore`/`goalsBefore` and `mctxAfter`/`goalsAfter` via `ContextInfo.ppGoals`. | Powers `trace-source` (`WP5` state-delta engine). |
| **Docstrings & Module Provenance** | Available via `Lean.findDocString?` and `env.getModuleIdxFor?`. | Available via elaborated `Command.State.env`. | Preserved in `declaration.docstring` and `symbols[*].module`. |

---

## 2. Core `Lean.Expr` Constructor Coverage & Live Kernel Findings

Every `Lean.Expr` constructor in Lean `v4.32.0` is handled explicitly without pretty-printer scraping:

| Constructor | Extraction Handling | Edge-Case / Kernel Verification Finding (`v4.32.0`) |
|---|---|---|
| `.bvar` | Instantiated by `withLocalDecl`/`withLetDecl`; unexpected loose bvars emit `variable` + `E190_LOOSE_BVAR`. | Prevents silent De Bruijn index corruption. |
| `.fvar` | Mapped through active binder stack to De Bruijn depth for alpha-invariant node hashing. | Preserves `display_name` in `BinderRecord` while keeping `IRNode.id` invariant under alpha-renaming. |
| `.mvar` | `instantiateMVars` applied first; unassigned metavariables fail closed with `E110_UNRESOLVED_METAVARIABLE`. | Guarantees zero unresolved metavariables in accepted `SemanticIR` artifacts (`WP2` gate). |
| `.sort` | Classified into `Prop` (`Level.zero`, `material`) vs `Type`/`Sort u` (`presentational`/`type_parameter`). | Supports clean Zone-1 type-setup discourse planning (`WP3`). |
| `.const` | Fully qualified registration in `symbols`; `ConstantInfo.opaqueInfo` emits `opaque_lean_expr`. | Prevents invented meanings for `opaque` declarations (`seed.opaque.unknown_opaque_const`). |
| `.lit` & `OfNat.ofNat` | Recognizes both raw kernel `.lit (.natVal / .strVal)` and elaborated `@OfNat.ofNat α n inst`. | Critical in Lean 4 where surface numerals `0`, `1` elaborate to `OfNat.ofNat` applications. |
| `.mdata` | Transparently traversed while preserving inner term identity. | Avoids spurious wrapper nodes from Lean hygiene metadata. |
| `.proj` & `Prod.fst`/`snd` | Resolves flattened structure field names via `Lean.getStructureFieldsFlattened`. | Uniformly represents `.1`/`.2` and projection functions as `projection` nodes. |
| `.letE` | Preserves type, bound value, binder record, and instantiated body (`let` node). | Supports configurable `let`-reduction in `WP2` normalizer without losing surface `let` in `surface_preserving`. |
| `.lam` | Preserves binder kind, domain type, dependency edges, and body (`lambda` node). | Distinguishes term lambdas from `Exists` predicate lambdas. |
| `.forallE` | 5-way dependent product classifier (`implication`, `function_type`, `instance_assumption`, `universal_quantifier`, `dependent_function_type`). | Uses live `Meta.isProp` on domain and instantiated codomain plus `hasLooseBVar 0`. |
| `.app` | Spine unfolding (`getAppFn`/`getAppArgs`) + `Meta.getFunInfoNArgs` implicit filtering + typed construct recognition. | **Live `v4.32.0` kernel audit caught two critical argument-order invariants**: (1) `@Membership.mem α γ inst coll elem` places collection `args[3]` *before* element `args[4]`; (2) `@CoeT.coe α x β inst` places coerced value `x` at `args[1]`, not `args.back`. Both are normalized accurately. |

---

## 3. Lean `v4.32.0` API-Volatility Assessment & `Gloss.Compat` Isolation

| Lean Internal API | Volatility Risk (`v4.32` -> `v4.33+`) | Isolation Mechanism |
|---|---|---|
| `Parser.mkInputContext` / `String.Pos.Raw` | **Medium-High** (`v4.32` uses `String.Pos.Raw` with proof obligations in `mkInputContext`). | Encapsulated inside `Gloss.Compat.elaborateSourceWithInfoTrees` and `classifySyntaxProvenance`. |
| `Lean.importModules` (`OLeanLevel`, `ImportArtifacts`) | **Medium** (optional parameters added in recent Lean 4.29–4.33 releases). | Encapsulated inside `Gloss.Compat.loadEnvironment` using minimal positional arguments. |
| `Elab.InfoTree.visitM'` & `ContextInfo.ppGoals` | **Medium** (tactic info representation evolves with interactive infoview changes). | Encapsulated inside `Gloss.Compat.collectTermSpans` and `Gloss.Compat.collectTacticSteps`, exposing pure `RawTermSpan` / `RawTacticStep` structs to `Gloss.Extract` and `Gloss.Trace`. |
| `Meta.getFunInfoNArgs` / `Meta.isProp` / `Meta.ppExpr` | **Low** (stable `Lean.Meta` core APIs). | Wrapped in `Gloss.Compat.runMetaInEnv` and `Gloss.Compat.prettyExpr` with bounded heartbeats (`2,000,000`) and recursion depth (`2,048`). |

---

## 4. Production Recommendation for `WP2`

1. **Adopt the dual-entry `Gloss.Extract` architecture as production baseline**: `extractDeclaration` for batch/imported modules and `extractFromSource` for file/editor/trace requests, emitting the exact `schemas/semantic_ir.schema.json` v1 envelope.
2. **Occurrence-qualified structural hashing (`makeNodeId`)**: Keep De Bruijn binder depths in `structSig` and tree occurrence path in `occHash` (`n_<16hex>`). This simultaneously guarantees alpha-renaming invariance, whitespace/offset invariance, zero intra-graph ID collisions, and distinct node IDs for repeated subformulas (e.g., hypothesis `P` vs conclusion `P` in `P → P`).
3. **Keep normalization decoupled (`WP2`)**: `Gloss.Extract` emits faithful `surface_preserving` `SemanticIR` without irreversible rewrites (e.g., `Ne`, `GE.ge`, `GT.gt`, `let` bindings remain intact until `Gloss.Normalize` applies profile-specific rewrites with recorded `NormEvent` provenance).
