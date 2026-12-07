#!/usr/bin/env python3
"""Generate 450 categorized, Lean-kernel-compilable L0-L4 fixtures for WP2 (bringing total fixtures to 506)."""
from __future__ import annotations

import json
from pathlib import Path
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]
ISSUED_DATE = "2026-12-07"


def write_utf8(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not text.endswith("\n"):
        text += "\n"
    path.write_bytes(text.encode("utf-8"))


def build_specs() -> list[tuple[str, str, list[str], str, str, list[str], list[str]]]:
    """Return (fixture_id, level, tags, lean_source, decl_short_name, critical_features, forbidden_mutations)."""
    specs: list[tuple[str, str, list[str], str, str, list[str], list[str]]] = []

    def add(fid: str, level: str, tags: list[str], src: str, decl: str, feats: list[str], muts: list[str]) -> None:
        specs.append((fid, level, tags, src, decl, feats, muts))

    # =========================================================================
    # L0: 120 Core Logical, Equality, Tuple, Option, Bool, Function Combinators
    # =========================================================================
    # 1..25: Propositional implication & K/S/B/C/W/I combinator families over Prop
    prop_laws = [
        ("k_comb", "(P Q : Prop) : P → Q → P := fun p _ => p", ["implication"]),
        ("s_comb", "(P Q R : Prop) : (P → Q → R) → (P → Q) → P → R := fun f g p => f p (g p)", ["implication"]),
        ("b_comb", "(P Q R : Prop) : (Q → R) → (P → Q) → P → R := fun f g p => f (g p)", ["implication"]),
        ("c_comb", "(P Q R : Prop) : (P → Q → R) → Q → P → R := fun f q p => f p q", ["implication"]),
        ("w_comb", "(P Q : Prop) : (P → P → Q) → P → Q := fun f p => f p p", ["implication"]),
        ("and_elim_l", "(P Q : Prop) : P ∧ Q → P := fun h => h.1", ["conjunction", "implication"]),
        ("and_elim_r", "(P Q : Prop) : P ∧ Q → Q := fun h => h.2", ["conjunction", "implication"]),
        ("and_intro_curried", "(P Q : Prop) : P → Q → P ∧ Q := fun p q => ⟨p, q⟩", ["conjunction", "implication"]),
        ("and_idem", "(P : Prop) : P ∧ P ↔ P := ⟨fun h => h.1, fun p => ⟨p, p⟩⟩", ["conjunction", "iff"]),
        ("or_idem", "(P : Prop) : P ∨ P ↔ P := ⟨fun h => h.elim id id, Or.inl⟩", ["disjunction", "iff"]),
        ("or_intro_l", "(P Q : Prop) : P → P ∨ Q := Or.inl", ["disjunction", "implication"]),
        ("or_intro_r", "(P Q : Prop) : Q → P ∨ Q := Or.inr", ["disjunction", "implication"]),
        ("or_assoc", "(P Q R : Prop) : (P ∨ Q) ∨ R ↔ P ∨ (Q ∨ R) := ⟨fun h => h.elim (fun pq => pq.elim Or.inl (fun q => Or.inr (Or.inl q))) (fun r => Or.inr (Or.inr r)), fun h => h.elim (fun p => Or.inl (Or.inl p)) (fun qr => qr.elim (fun q => Or.inl (Or.inr q)) Or.inr)⟩", ["disjunction", "iff"]),
        ("curry_prop", "(P Q R : Prop) : (P ∧ Q → R) ↔ (P → Q → R) := ⟨fun f p q => f ⟨p, q⟩, fun f ⟨p, q⟩ => f p q⟩", ["conjunction", "implication", "iff"]),
        ("imp_and_distrib", "(P Q R : Prop) : (P → Q ∧ R) ↔ ((P → Q) ∧ (P → R)) := ⟨fun f => ⟨fun p => (f p).1, fun p => (f p).2⟩, fun ⟨fq, fr⟩ p => ⟨fq p, fr p⟩⟩", ["implication", "conjunction", "iff"]),
        ("or_imp_distrib", "(P Q R : Prop) : (P ∨ Q → R) ↔ ((P → R) ∧ (Q → R)) := ⟨fun f => ⟨fun p => f (Or.inl p), fun q => f (Or.inr q)⟩, fun ⟨fp, fq⟩ h => h.elim fp fq⟩", ["disjunction", "implication", "conjunction", "iff"]),
        ("iff_and_congr", "(P Q R : Prop) (h : P ↔ Q) : (P ∧ R) ↔ (Q ∧ R) := ⟨fun ⟨p, r⟩ => ⟨h.mp p, r⟩, fun ⟨q, r⟩ => ⟨h.mpr q, r⟩⟩", ["iff", "conjunction", "hypothesis"]),
        ("iff_or_congr", "(P Q R : Prop) (h : P ↔ Q) : (P ∨ R) ↔ (Q ∨ R) := ⟨fun hpr => hpr.elim (fun p => Or.inl (h.mp p)) Or.inr, fun hqr => hqr.elim (fun q => Or.inl (h.mpr q)) Or.inr⟩", ["iff", "disjunction", "hypothesis"]),
        ("iff_imp_congr", "(P Q R : Prop) (h : P ↔ Q) : (P → R) ↔ (Q → R) := ⟨fun fpr q => fpr (h.mpr q), fun fqr p => fqr (h.mp p)⟩", ["iff", "implication", "hypothesis"]),
        ("false_elim_imp", "(P : Prop) : False → P := False.elim", ["implication"]),
        ("true_intro_imp", "(P : Prop) : P → True := fun _ => True.intro", ["implication"]),
        ("and_true_iff", "(P : Prop) : (P ∧ True) ↔ P := ⟨fun h => h.1, fun p => ⟨p, True.intro⟩⟩", ["conjunction", "iff"]),
        ("or_false_iff", "(P : Prop) : (P ∨ False) ↔ P := ⟨fun h => h.elim id False.elim, Or.inl⟩", ["disjunction", "iff"]),
        ("imp_false_iff_not", "(P : Prop) : (P → False) ↔ ¬ P := Iff.rfl", ["implication", "negation", "iff"]),
        ("triple_neg", "(P : Prop) : ¬ ¬ ¬ P ↔ ¬ P := ⟨fun h p => h (fun np => np p), fun np nnp => nnp np⟩", ["negation", "iff"]),
    ]
    for idx, (slug, sig, feats) in enumerate(prop_laws, start=1):
        decl = f"wp2_l0_prop_{idx:03d}_{slug}"
        add(f"wp2.l0.prop.{idx:03d}", "L0", ["logic", "prop"], f"theorem {decl} {sig}", decl, feats, ["reverse_implication", "drop_hypothesis"])

    # 26..55: Polymorphic equality, congruence, symmetry, transitivity, product & function laws (30)
    poly_laws = [
        ("eq_refl_explicit", "(α : Type) (a : α) : a = a := rfl", ["equality"]),
        ("eq_symm_imp", "(α : Type) (a b : α) : a = b → b = a := Eq.symm", ["equality", "implication"]),
        ("eq_trans_3", "(α : Type) (a b c d : α) (h1 : a = b) (h2 : b = c) (h3 : c = d) : a = d := (h1.trans h2).trans h3", ["equality", "hypothesis"]),
        ("congr_arg_1", "(α β : Type) (f : α → β) (x y : α) (h : x = y) : f x = f y := congrArg f h", ["equality", "application", "hypothesis"]),
        ("congr_fun_1", "(α β : Type) (f g : α → β) (h : f = g) (x : α) : f x = g x := congrFun h x", ["equality", "application", "hypothesis"]),
        ("congr_binop", "(α β γ : Type) (op : α → β → γ) (a1 a2 : α) (b1 b2 : β) (ha : a1 = a2) (hb : b1 = b2) : op a1 b1 = op a2 b2 := ha ▸ hb ▸ rfl", ["equality", "application", "hypothesis"]),
        ("ne_of_eq_of_ne", "(α : Type) (a b c : α) (h1 : a = b) (h2 : b ≠ c) : a ≠ c := h1 ▸ h2", ["equality", "negation", "hypothesis"]),
        ("ne_of_ne_of_eq", "(α : Type) (a b c : α) (h1 : a ≠ b) (h2 : b = c) : a ≠ c := h2 ▸ h1", ["equality", "negation", "hypothesis"]),
        ("prod_fst_mk", "(α β : Type) (a : α) (b : β) : (a, b).1 = a := rfl", ["tuple", "projection", "equality"]),
        ("prod_snd_mk", "(α β : Type) (a : α) (b : β) : (a, b).2 = b := rfl", ["tuple", "projection", "equality"]),
        ("prod_swap_def", "(α β : Type) (p : α × β) : (p.2, p.1).1 = p.2 := rfl", ["tuple", "projection", "equality"]),
        ("prod_swap_snd", "(α β : Type) (p : α × β) : (p.2, p.1).2 = p.1 := rfl", ["tuple", "projection", "equality"]),
        ("prod_mk_inj_l", "(α β : Type) (a1 a2 : α) (b1 b2 : β) (h : (a1, b1) = (a2, b2)) : a1 = a2 := congrArg Prod.fst h", ["tuple", "equality", "hypothesis"]),
        ("prod_mk_inj_r", "(α β : Type) (a1 a2 : α) (b1 b2 : β) (h : (a1, b1) = (a2, b2)) : b1 = b2 := congrArg Prod.snd h", ["tuple", "equality", "hypothesis"]),
        ("fn_id_apply", "(α : Type) (x : α) : id x = x := rfl", ["application", "equality"]),
        ("fn_comp_apply", "(α β γ : Type) (g : β → γ) (f : α → β) (x : α) : (g ∘ f) x = g (f x) := rfl", ["application", "equality"]),
        ("fn_comp_id_r", "(α β : Type) (f : α → β) : f ∘ id = f := rfl", ["application", "equality"]),
        ("fn_comp_id_l", "(α β : Type) (f : α → β) : id ∘ f = f := rfl", ["application", "equality"]),
        ("fn_comp_assoc", "(α β γ δ : Type) (h : γ → δ) (g : β → γ) (f : α → β) : (h ∘ g) ∘ f = h ∘ (g ∘ f) := rfl", ["application", "equality"]),
        ("fn_const_apply", "(α β : Type) (a : α) (b : β) : Function.const β a b = a := rfl", ["application", "equality"]),
        ("lambda_eta_eq", "(α β : Type) (f : α → β) : (fun x => f x) = f := rfl", ["lambda", "equality"]),
        ("lambda_flip_apply", "(α β γ : Type) (f : α → β → γ) (a : α) (b : β) : (fun y x => f x y) b a = f a b := rfl", ["lambda", "application", "equality"]),
        ("let_id_eq", "(α : Type) (x : α) : (let z := x; z) = x := rfl", ["let", "equality"]),
        ("let_pair_fst", "(α β : Type) (a : α) (b : β) : (let p := (a, b); p.1) = a := rfl", ["let", "tuple", "projection", "equality"]),
        ("let_pair_snd", "(α β : Type) (a : α) (b : β) : (let p := (a, b); p.2) = b := rfl", ["let", "tuple", "projection", "equality"]),
        ("option_some_ne_none", "(α : Type) (a : α) : some a ≠ (none : Option α) := by intro h; cases h", ["negation", "equality"]),
        ("option_some_inj", "(α : Type) (a b : α) (h : some a = some b) : a = b := Option.some.inj h", ["equality", "hypothesis"]),
        ("bool_not_true", ": (!true) = false := rfl", ["equality", "application"]),
        ("bool_not_false", ": (!false) = true := rfl", ["equality", "application"]),
        ("bool_and_true_r", "(b : Bool) : (b && true) = b := Bool.and_true b", ["equality", "application"]),
    ]
    for idx, (slug, sig, feats) in enumerate(poly_laws, start=1):
        decl = f"wp2_l0_poly_{idx:03d}_{slug}"
        add(f"wp2.l0.poly.{idx:03d}", "L0", ["core", "equality"], f"theorem {decl} {sig}", decl, feats, ["drop_hypothesis"])

    # 56..90: Bool & Nat elementary ground/variable L0 identities (35)
    bool_nat_l0 = [
        ("bool_and_false_r", "(b : Bool) : (b && false) = false := Bool.and_false b"),
        ("bool_or_true_r", "(b : Bool) : (b || true) = true := Bool.or_true b"),
        ("bool_or_false_r", "(b : Bool) : (b || false) = b := Bool.or_false b"),
        ("bool_not_not", "(b : Bool) : (!!b) = b := Bool.not_not b"),
        ("bool_and_self", "(b : Bool) : (b && b) = b := Bool.and_self b"),
        ("bool_or_self", "(b : Bool) : (b || b) = b := Bool.or_self b"),
        ("bool_and_comm", "(a b : Bool) : (a && b) = (b && a) := Bool.and_comm a b"),
        ("bool_or_comm", "(a b : Bool) : (a || b) = (b || a) := Bool.or_comm a b"),
        ("bool_and_assoc", "(a b c : Bool) : ((a && b) && c) = (a && (b && c)) := Bool.and_assoc a b c"),
        ("bool_or_assoc", "(a b c : Bool) : ((a || b) || c) = (a || (b || c)) := Bool.or_assoc a b c"),
        ("nat_add_zero", "(n : Nat) : n + 0 = n := Nat.add_zero n"),
        ("nat_zero_add", "(n : Nat) : 0 + n = n := Nat.zero_add n"),
        ("nat_mul_one", "(n : Nat) : n * 1 = n := Nat.mul_one n"),
        ("nat_one_mul", "(n : Nat) : 1 * n = n := Nat.one_mul n"),
        ("nat_mul_zero", "(n : Nat) : n * 0 = 0 := Nat.mul_zero n"),
        ("nat_zero_mul", "(n : Nat) : 0 * n = 0 := Nat.zero_mul n"),
        ("nat_add_comm", "(a b : Nat) : a + b = b + a := Nat.add_comm a b"),
        ("nat_add_assoc", "(a b c : Nat) : a + b + c = a + (b + c) := Nat.add_assoc a b c"),
        ("nat_mul_comm", "(a b : Nat) : a * b = b * a := Nat.mul_comm a b"),
        ("nat_mul_assoc", "(a b c : Nat) : a * b * c = a * (b * c) := Nat.mul_assoc a b c"),
        ("nat_left_distrib", "(a b c : Nat) : a * (b + c) = a * b + a * c := Nat.left_distrib a b c"),
        ("nat_right_distrib", "(a b c : Nat) : (a + b) * c = a * c + b * c := Nat.right_distrib a b c"),
        ("nat_sub_zero", "(n : Nat) : n - 0 = n := Nat.sub_zero n"),
        ("nat_sub_self", "(n : Nat) : n - n = 0 := Nat.sub_self n"),
        ("nat_zero_sub", "(n : Nat) : 0 - n = 0 := Nat.zero_sub n"),
        ("nat_pred_succ", "(n : Nat) : Nat.pred (Nat.succ n) = n := Nat.pred_succ n"),
        ("nat_succ_inj", "(m n : Nat) (h : Nat.succ m = Nat.succ n) : m = n := Nat.succ.inj h"),
        ("nat_succ_ne_zero", "(n : Nat) : Nat.succ n ≠ 0 := Nat.succ_ne_zero n"),
        ("nat_pow_zero", "(n : Nat) : n ^ 0 = 1 := Nat.pow_zero n"),
        ("nat_pow_one", "(n : Nat) : n ^ 1 = n := Nat.pow_one n"),
        ("nat_one_pow", "(n : Nat) : 1 ^ n = 1 := Nat.one_pow n"),
        ("nat_add_succ", "(m n : Nat) : m + Nat.succ n = Nat.succ (m + n) := Nat.add_succ m n"),
        ("nat_succ_add", "(m n : Nat) : Nat.succ m + n = Nat.succ (m + n) := Nat.succ_add m n"),
        ("nat_mul_two", "(n : Nat) : n * 2 = n + n := Nat.mul_two n"),
        ("nat_two_mul", "(n : Nat) : 2 * n = n + n := Nat.two_mul n"),
    ]
    for idx, (slug, sig) in enumerate(bool_nat_l0, start=1):
        decl = f"wp2_l0_arith_{idx:03d}_{slug}"
        add(f"wp2.l0.arith.{idx:03d}", "L0", ["arithmetic", "equality"], f"theorem {decl} {sig}", decl, ["equality", "application"], ["change_domain"])

    # 91..120: Core Definitions & Predicate Combinators (30)
    defs_l0 = [
        ("pred_and", "(α : Type) (P Q : α → Prop) : α → Prop := fun x => P x ∧ Q x", ["lambda", "conjunction"]),
        ("pred_or", "(α : Type) (P Q : α → Prop) : α → Prop := fun x => P x ∨ Q x", ["lambda", "disjunction"]),
        ("pred_not", "(α : Type) (P : α → Prop) : α → Prop := fun x => ¬ P x", ["lambda", "negation"]),
        ("pred_imp", "(α : Type) (P Q : α → Prop) : α → Prop := fun x => P x → Q x", ["lambda", "implication"]),
        ("pred_iff", "(α : Type) (P Q : α → Prop) : α → Prop := fun x => P x ↔ Q x", ["lambda", "iff"]),
        ("rel_flip", "(α β : Type) (R : α → β → Prop) : β → α → Prop := fun b a => R a b", ["lambda", "application"]),
        ("rel_diag", "(α : Type) (R : α → α → Prop) : α → Prop := fun a => R a a", ["lambda", "application"]),
        ("rel_symm_clos", "(α : Type) (R : α → α → Prop) : α → α → Prop := fun a b => R a b ∨ R b a", ["lambda", "disjunction"]),
        ("rel_conj", "(α : Type) (R S : α → α → Prop) : α → α → Prop := fun a b => R a b ∧ S a b", ["lambda", "conjunction"]),
        ("fn_twice", "(α : Type) (f : α → α) : α → α := fun x => f (f x)", ["lambda", "application"]),
        ("fn_thrice", "(α : Type) (f : α → α) : α → α := fun x => f (f (f x))", ["lambda", "application"]),
        ("fn_pair_map", "(α β γ δ : Type) (f : α → γ) (g : β → δ) : α × β → γ × δ := fun p => (f p.1, g p.2)", ["lambda", "tuple", "projection"]),
        ("fn_diag_pair", "(α : Type) : α → α × α := fun x => (x, x)", ["lambda", "tuple"]),
        ("fn_curry", "(α β γ : Type) (f : α × β → γ) : α → β → γ := fun a b => f (a, b)", ["lambda", "tuple"]),
        ("fn_uncurry", "(α β γ : Type) (f : α → β → γ) : α × β → γ := fun p => f p.1 p.2", ["lambda", "projection"]),
        ("nat_square_def", "(n : Nat) : Nat := n * n", ["application"]),
        ("nat_cube_def", "(n : Nat) : Nat := n * n * n", ["application"]),
        ("nat_affine_def", "(a x b : Nat) : Nat := a * x + b", ["application"]),
        ("nat_let_sum_sq", "(a b : Nat) : Nat := let s := a + b; s * s", ["let", "application"]),
        ("nat_let_diff_sq", "(a b : Nat) : Nat := let d := a - b; d * d", ["let", "application"]),
        ("int_neg_invol", "(z : Int) : -(-z) = z := Int.neg_neg z", ["equality", "application"]),
        ("int_add_zero", "(z : Int) : z + 0 = z := Int.add_zero z", ["equality", "literal"]),
        ("int_zero_add", "(z : Int) : 0 + z = z := Int.zero_add z", ["equality", "literal"]),
        ("int_mul_one", "(z : Int) : z * 1 = z := Int.mul_one z", ["equality", "literal"]),
        ("int_one_mul", "(z : Int) : 1 * z = z := Int.one_mul z", ["equality", "literal"]),
        ("int_sub_self", "(z : Int) : z - z = 0 := Int.sub_self z", ["equality", "literal"]),
        ("int_add_comm", "(a b : Int) : a + b = b + a := Int.add_comm a b", ["equality", "application"]),
        ("int_mul_comm", "(a b : Int) : a * b = b * a := Int.mul_comm a b", ["equality", "application"]),
        ("int_add_right_neg", "(z : Int) : z + (-z) = 0 := Int.add_right_neg z", ["equality", "application"]),
        ("int_add_left_neg", "(z : Int) : (-z) + z = 0 := Int.add_left_neg z", ["equality", "application"]),
    ]
    for idx, (slug, sig, feats) in enumerate(defs_l0, start=1):
        is_thm = ":=" in sig and ("=" in sig.split(":=")[0])
        kw = "theorem" if is_thm else "def"
        decl = f"wp2_l0_def_{idx:03d}_{slug}"
        add(f"wp2.l0.def.{idx:03d}", "L0", ["definitions", "core"], f"{kw} {decl} {sig}", decl, feats, ["change_domain"])

    # =========================================================================
    # L1: 150 Quantifiers, Order (including GE/GT/Ne), and Algebraic Structures
    # =========================================================================
    # 1..50: First-order logic & quantifier scoping/alternation theorems (50)
    fol_l1 = [
        ("forall_imp_distrib", "(α : Type) (P Q : α → Prop) : (∀ x : α, P x → Q x) → (∀ x : α, P x) → (∀ x : α, Q x) := fun h hp x => h x (hp x)"),
        ("forall_and_iff", "(α : Type) (P Q : α → Prop) : (∀ x : α, P x ∧ Q x) ↔ ((∀ x : α, P x) ∧ (∀ x : α, Q x)) := ⟨fun h => ⟨fun x => (h x).1, fun x => (h x).2⟩, fun ⟨hp, hq⟩ x => ⟨hp x, hq x⟩⟩"),
        ("forall_swap", "(α β : Type) (R : α → β → Prop) : (∀ x : α, ∀ y : β, R x y) ↔ (∀ y : β, ∀ x : α, R x y) := ⟨fun h y x => h x y, fun h x y => h y x⟩"),
        ("exists_swap", "(α β : Type) (R : α → β → Prop) : (∃ x : α, ∃ y : β, R x y) ↔ (∃ y : β, ∃ x : α, R x y) := ⟨fun ⟨x, y, h⟩ => ⟨y, x, h⟩, fun ⟨y, x, h⟩ => ⟨x, y, h⟩⟩"),
        ("exists_or_iff", "(α : Type) (P Q : α → Prop) : (∃ x : α, P x ∨ Q x) ↔ ((∃ x : α, P x) ∨ (∃ x : α, Q x)) := ⟨fun ⟨x, h⟩ => h.elim (fun hp => Or.inl ⟨x, hp⟩) (fun hq => Or.inr ⟨x, hq⟩), fun h => h.elim (fun ⟨x, hp⟩ => ⟨x, Or.inl hp⟩) (fun ⟨x, hq⟩ => ⟨x, Or.inr hq⟩)⟩"),
        ("exists_and_distrib_l", "(α : Type) (P : Prop) (Q : α → Prop) : (∃ x : α, P ∧ Q x) → (P ∧ ∃ x : α, Q x) := fun ⟨x, hp, hq⟩ => ⟨hp, ⟨x, hq⟩⟩"),
        ("exists_and_distrib_r", "(α : Type) (P : Prop) (Q : α → Prop) : (P ∧ ∃ x : α, Q x) → (∃ x : α, P ∧ Q x) := fun ⟨hp, ⟨x, hq⟩⟩ => ⟨x, hp, hq⟩"),
        ("forall_or_const_l", "(α : Type) (P : Prop) (Q : α → Prop) : (P ∨ ∀ x : α, Q x) → (∀ x : α, P ∨ Q x) := fun h x => h.elim Or.inl (fun hq => Or.inr (hq x))"),
        ("forall_imp_const_r", "(α : Type) (P : α → Prop) (R : Prop) : ((∃ x : α, P x) → R) ↔ (∀ x : α, P x → R) := ⟨fun h x px => h ⟨x, px⟩, fun h ⟨x, px⟩ => h x px⟩"),
        ("exists_imp_mono", "(α : Type) (P Q : α → Prop) (h : ∀ x : α, P x → Q x) : (∃ x : α, P x) → (∃ x : α, Q x) := fun ⟨x, px⟩ => ⟨x, h x px⟩"),
        ("forall_iff_congr", "(α : Type) (P Q : α → Prop) (h : ∀ x : α, P x ↔ Q x) : (∀ x : α, P x) ↔ (∀ x : α, Q x) := ⟨fun hp x => (h x).mp (hp x), fun hq x => (h x).mpr (hq x)⟩"),
        ("exists_iff_congr", "(α : Type) (P Q : α → Prop) (h : ∀ x : α, P x ↔ Q x) : (∃ x : α, P x) ↔ (∃ x : α, Q x) := ⟨fun ⟨x, px⟩ => ⟨x, (h x).mp px⟩, fun ⟨x, qx⟩ => ⟨x, (h x).mpr qx⟩⟩"),
        ("forall_not_of_not_exists", "(α : Type) (P : α → Prop) (h : ¬ ∃ x : α, P x) (x : α) : ¬ P x := fun px => h ⟨x, px⟩"),
        ("not_exists_of_forall_not", "(α : Type) (P : α → Prop) (h : ∀ x : α, ¬ P x) : ¬ ∃ x : α, P x := fun ⟨x, px⟩ => h x px"),
        ("exists_not_imp_not_forall", "(α : Type) (P : α → Prop) (h : ∃ x : α, ¬ P x) : ¬ ∀ x : α, P x := fun hall => let ⟨x, hnx⟩ := h; hnx (hall x)"),
        ("forall_eq_elim", "(α : Type) (P : α → Prop) (a : α) : (∀ x : α, x = a → P x) ↔ P a := ⟨fun h => h a rfl, fun pa _ hxa => hxa ▸ pa⟩"),
        ("exists_eq_left", "(α : Type) (P : α → Prop) (a : α) : (∃ x : α, x = a ∧ P x) ↔ P a := ⟨fun ⟨_, hxa, px⟩ => hxa ▸ px, fun pa => ⟨a, rfl, pa⟩⟩"),
        ("exists_eq_right", "(α : Type) (P : α → Prop) (a : α) : (∃ x : α, P x ∧ x = a) ↔ P a := ⟨fun ⟨_, px, hxa⟩ => hxa ▸ px, fun pa => ⟨a, pa, rfl⟩⟩"),
        ("rel_refl_to_exists", "(α : Type) (R : α → α → Prop) (hrefl : ∀ x : α, R x x) (a : α) : ∃ y : α, R a y := ⟨a, hrefl a⟩"),
        ("rel_symm_trans_refl", "(α : Type) (R : α → α → Prop) (hs : ∀ x y : α, R x y → R y x) (ht : ∀ x y z : α, R x y → R y z → R x z) (a b : α) (hab : R a b) : R a a := ht a b a hab (hs a b hab)"),
        ("bounded_forall_le", "(P : Nat → Prop) (n : Nat) (h : ∀ k : Nat, k ≤ n + 1 → P k) : ∀ k : Nat, k ≤ n → P k := fun k hk => h k (Nat.le_succ_of_le hk)"),
        ("bounded_exists_lt", "(P : Nat → Prop) (n : Nat) (h : ∃ k : Nat, k < n ∧ P k) : ∃ k : Nat, k ≤ n ∧ P k := let ⟨k, hlt, pk⟩ := h; ⟨k, Nat.le_of_lt hlt, pk⟩"),
        ("alt_forall_exists_comp", "(α β γ : Type) (R : α → β → Prop) (S : β → γ → Prop) (h1 : ∀ a : α, ∃ b : β, R a b) (h2 : ∀ b : β, ∃ c : γ, S b c) : ∀ a : α, ∃ c : γ, ∃ b : β, R a b ∧ S b c := fun a => let ⟨b, hab⟩ := h1 a; let ⟨c, hbc⟩ := h2 b; ⟨c, b, hab, hbc⟩"),
        ("unique_witness_eq", "(α : Type) (P : α → Prop) (a b : α) (ha : P a) (hb : P b) (huniq : ∀ x y : α, P x → P y → x = y) : a = b := huniq a b ha hb"),
        ("pred_ext_imp", "(α : Type) (P Q R : α → Prop) (h1 : ∀ x : α, P x → Q x) (h2 : ∀ x : α, Q x → R x) : ∀ x : α, P x → R x := fun x px => h2 x (h1 x px)"),
        ("binary_forall_diag", "(α : Type) (R : α → α → Prop) (h : ∀ x y : α, R x y) : ∀ x : α, R x x := fun x => h x x"),
        ("binary_exists_from_diag", "(α : Type) (R : α → α → Prop) (h : ∃ x : α, R x x) : ∃ x y : α, R x y := let ⟨x, hx⟩ := h; ⟨x, x, hx⟩"),
        ("forall_prod_iff", "(α β : Type) (P : α × β → Prop) : (∀ p : α × β, P p) ↔ (∀ a : α, ∀ b : β, P (a, b)) := ⟨fun h a b => h (a, b), fun h p => h p.1 p.2⟩"),
        ("exists_prod_iff", "(α β : Type) (P : α × β → Prop) : (∃ p : α × β, P p) ↔ (∃ a : α, ∃ b : β, P (a, b)) := ⟨fun ⟨p, hp⟩ => ⟨p.1, p.2, hp⟩, fun ⟨a, b, h⟩ => ⟨(a, b), h⟩⟩"),
        ("forall_unit_iff", "(P : Unit → Prop) : (∀ u : Unit, P u) ↔ P () := ⟨fun h => h (), fun h _ => h⟩"),
        ("exists_unit_iff", "(P : Unit → Prop) : (∃ u : Unit, P u) ↔ P () := ⟨fun ⟨_, h⟩ => h, fun h => ⟨(), h⟩⟩"),
        ("forall_bool_iff", "(P : Bool → Prop) : (∀ b : Bool, P b) ↔ (P true ∧ P false) := ⟨fun h => ⟨h true, h false⟩, fun ⟨ht, hf⟩ b => match b with | true => ht | false => hf⟩"),
        ("exists_bool_iff", "(P : Bool → Prop) : (∃ b : Bool, P b) ↔ (P true ∨ P false) := ⟨fun ⟨b, hb⟩ => match b with | true => Or.inl hb | false => Or.inr hb, fun h => h.elim (fun ht => ⟨true, ht⟩) (fun hf => ⟨false, hf⟩)⟩"),
        ("forall_option_iff", "(α : Type) (P : Option α → Prop) : (∀ o : Option α, P o) ↔ (P none ∧ ∀ a : α, P (some a)) := ⟨fun h => ⟨h none, fun a => h (some a)⟩, fun ⟨hn, hs⟩ o => match o with | none => hn | some a => hs a⟩"),
        ("exists_option_iff", "(α : Type) (P : Option α → Prop) : (∃ o : Option α, P o) ↔ (P none ∨ ∃ a : α, P (some a)) := ⟨fun ⟨o, ho⟩ => match o with | none => Or.inl ho | some a => Or.inr ⟨a, ho⟩, fun h => h.elim (fun hn => ⟨none, hn⟩) (fun ⟨a, ha⟩ => ⟨some a, ha⟩)⟩"),
        ("forall_congr_imp", "(α : Type) (P1 P2 Q1 Q2 : α → Prop) (hp : ∀ x : α, P2 x → P1 x) (hq : ∀ x : α, Q1 x → Q2 x) (h : ∀ x : α, P1 x → Q1 x) : ∀ x : α, P2 x → Q2 x := fun x p2 => hq x (h x (hp x p2))"),
        ("exists_pair_symm", "(α : Type) (R : α → α → Prop) (h : ∃ x y : α, R x y ∧ R y x) : ∃ u : α, ∃ v : α, R u v := let ⟨x, y, hxy, _⟩ := h; ⟨x, y, hxy⟩"),
        ("forall_three_vars", "(α β γ : Type) (P : α → β → γ → Prop) (h : ∀ a : α, ∀ b : β, ∀ c : γ, P a b c) (c : γ) (b : β) (a : α) : P a b c := h a b c"),
        ("forall_imp_neg", "(α : Type) (P Q : α → Prop) (h : ∀ x : α, P x → Q x) : ∀ x : α, ¬ Q x → ¬ P x := fun x hnq hp => hnq (h x hp)"),
        ("exists_not_of_forall_imp", "(α : Type) (P Q : α → Prop) (h1 : ∀ x : α, P x → Q x) (h2 : ∃ x : α, ¬ Q x) : ∃ x : α, ¬ P x := let ⟨x, hnq⟩ := h2; ⟨x, fun hp => hnq (h1 x hp)⟩"),
        ("forall_iff_symm", "(α : Type) (P Q : α → Prop) (h : ∀ x : α, P x ↔ Q x) : ∀ x : α, Q x ↔ P x := fun x => (h x).symm"),
        ("forall_iff_trans", "(α : Type) (P Q R : α → Prop) (h1 : ∀ x : α, P x ↔ Q x) (h2 : ∀ x : α, Q x ↔ R x) : ∀ x : α, P x ↔ R x := fun x => (h1 x).trans (h2 x)"),
        ("dependent_forall_apply", "(α : Type) (β : α → Type) (P : (a : α) → β a → Prop) (f : (a : α) → β a) (h : ∀ a : α, ∀ b : β a, P a b) : ∀ a : α, P a (f a) := fun a => h a (f a)"),
        ("dependent_exists_proj", "(α : Type) (β : α → Type) (P : (a : α) → β a → Prop) (a : α) (b : β a) (h : P a b) : ∃ x : α, ∃ y : β x, P x y := ⟨a, b, h⟩"),
        ("forall_const_inhabited", "(α : Type) [Inhabited α] (P : Prop) : (∀ _ : α, P) ↔ P := ⟨fun h => h default, fun p _ => p⟩"),
        ("exists_const_inhabited", "(α : Type) [Inhabited α] (P : Prop) : (∃ _ : α, P) ↔ P := ⟨fun ⟨_, p⟩ => p, fun p => ⟨default, p⟩⟩"),
        ("forall_eq_trans_pred", "(α : Type) (P : α → Prop) (a b : α) (hab : a = b) (h : ∀ x : α, x = b → P x) : P a := h a hab"),
        ("neg_forall_and_neg", "(α : Type) (P Q : α → Prop) (h : ∀ x : α, ¬ P x) : ¬ ∃ x : α, P x ∧ Q x := fun ⟨x, hp, _⟩ => h x hp"),
        ("disj_forall_imp", "(α : Type) (P Q R : α → Prop) (h1 : ∀ x : α, P x → R x) (h2 : ∀ x : α, Q x → R x) : ∀ x : α, (P x ∨ Q x) → R x := fun x hpq => hpq.elim (h1 x) (h2 x)"),
        ("conj_exists_split", "(α : Type) (P Q : α → Prop) (h : ∃ x : α, P x ∧ Q x) : (∃ x : α, P x) ∧ (∃ x : α, Q x) := let ⟨x, hp, hq⟩ := h; ⟨⟨x, hp⟩, ⟨x, hq⟩⟩"),
    ]
    for idx, (slug, sig) in enumerate(fol_l1, start=1):
        decl = f"wp2_l1_fol_{idx:03d}_{slug}"
        add(f"wp2.l1.fol.{idx:03d}", "L1", ["logic", "quantifier"], f"theorem {decl} {sig}", decl, ["universal_quantifier", "implication"], ["swap_forall_exists", "reverse_implication"])

    # 51..100: Order, Inequality, GE/GT/Ne Normalization Targets, Nat/Preorder/PartialOrder/LinearOrder (50)
    order_l1 = [
        ("nat_ge_refl", "(n : Nat) : n ≥ n := Nat.le_refl n"),
        ("nat_ge_zero", "(n : Nat) : n ≥ 0 := Nat.zero_le n"),
        ("nat_gt_zero_succ", "(n : Nat) : n + 1 > 0 := Nat.succ_pos n"),
        ("nat_gt_self_succ", "(n : Nat) : n + 1 > n := Nat.lt_succ_self n"),
        ("nat_ge_of_gt", "(a b : Nat) (h : a > b) : a ≥ b := Nat.le_of_lt h"),
        ("nat_ge_trans", "(a b c : Nat) (h1 : a ≥ b) (h2 : b ≥ c) : a ≥ c := Nat.le_trans h2 h1"),
        ("nat_gt_trans", "(a b c : Nat) (h1 : a > b) (h2 : b > c) : a > c := Nat.lt_trans h2 h1"),
        ("nat_ne_of_lt", "(a b : Nat) (h : a < b) : a ≠ b := Nat.ne_of_lt h"),
        ("nat_ne_of_gt", "(a b : Nat) (h : a > b) : a ≠ b := Nat.ne_of_gt h"),
        ("nat_le_antisymm", "(a b : Nat) (h1 : a ≤ b) (h2 : b ≤ a) : a = b := Nat.le_antisymm h1 h2"),
        ("nat_add_le_add", "(a b c d : Nat) (h1 : a ≤ b) (h2 : c ≤ d) : a + c ≤ b + d := Nat.add_le_add h1 h2"),
        ("nat_add_lt_add", "(a b c d : Nat) (h1 : a < b) (h2 : c < d) : a + c < b + d := Nat.add_lt_add h1 h2"),
        ("nat_mul_le_mul", "(a b c d : Nat) (h1 : a ≤ b) (h2 : c ≤ d) : a * c ≤ b * d := Nat.mul_le_mul h1 h2"),
        ("nat_le_add_right", "(a b : Nat) : a ≤ a + b := Nat.le_add_right a b"),
        ("nat_le_add_left", "(a b : Nat) : a ≤ b + a := Nat.le_add_left a b"),
        ("nat_sub_le", "(a b : Nat) : a - b ≤ a := Nat.sub_le a b"),
        ("nat_lt_succ_iff", "(a b : Nat) : a < b + 1 ↔ a ≤ b := Nat.lt_succ_iff"),
        ("nat_succ_le_succ", "(a b : Nat) (h : a ≤ b) : a + 1 ≤ b + 1 := Nat.succ_le_succ h"),
        ("nat_eq_zero_of_le_zero", "(n : Nat) (h : n ≤ 0) : n = 0 := Nat.eq_zero_of_le_zero h"),
        ("nat_pos_iff_ne_zero", "(n : Nat) : 0 < n ↔ n ≠ 0 := Nat.pos_iff_ne_zero"),
        ("preorder_le_refl", "(α : Type) [Preorder α] (a : α) : a ≤ a := le_refl a"),
        ("preorder_le_trans", "(α : Type) [Preorder α] (a b c : α) (h1 : a ≤ b) (h2 : b ≤ c) : a ≤ c := le_trans h1 h2"),
        ("preorder_lt_irrefl", "(α : Type) [Preorder α] (a : α) : ¬ (a < a) := lt_irrefl a"),
        ("preorder_lt_trans", "(α : Type) [Preorder α] (a b c : α) (h1 : a < b) (h2 : b < c) : a < c := lt_trans h1 h2"),
        ("preorder_le_of_lt", "(α : Type) [Preorder α] (a b : α) (h : a < b) : a ≤ b := le_of_lt h"),
        ("preorder_lt_of_lt_of_le", "(α : Type) [Preorder α] (a b c : α) (h1 : a < b) (h2 : b ≤ c) : a < c := lt_of_lt_of_le h1 h2"),
        ("preorder_lt_of_le_of_lt", "(α : Type) [Preorder α] (a b c : α) (h1 : a ≤ b) (h2 : b < c) : a < c := lt_of_le_of_lt h1 h2"),
        ("preorder_ge_refl", "(α : Type) [Preorder α] (a : α) : a ≥ a := le_refl a"),
        ("preorder_ge_trans", "(α : Type) [Preorder α] (a b c : α) (h1 : a ≥ b) (h2 : b ≥ c) : a ≥ c := le_trans h2 h1"),
        ("preorder_gt_irrefl", "(α : Type) [Preorder α] (a : α) : (a > a) → False := lt_irrefl a"),
        ("partial_order_antisymm", "(α : Type) [PartialOrder α] (a b : α) (h1 : a ≤ b) (h2 : b ≤ a) : a = b := le_antisymm h1 h2"),
        ("partial_order_lt_iff_le_ne", "(α : Type) [PartialOrder α] (a b : α) : a < b ↔ (a ≤ b ∧ a ≠ b) := lt_iff_le_and_ne"),
        ("partial_order_ne_of_lt", "(α : Type) [PartialOrder α] (a b : α) (h : a < b) : a ≠ b := ne_of_lt h"),
        ("partial_order_ne_of_gt", "(α : Type) [PartialOrder α] (a b : α) (h : a > b) : a ≠ b := ne_of_gt h"),
        ("partial_order_le_of_eq", "(α : Type) [PartialOrder α] (a b : α) (h : a = b) : a ≤ b := le_of_eq h"),
        ("linear_order_le_total", "(α : Type) [LinearOrder α] (a b : α) : a ≤ b ∨ b ≤ a := le_total a b"),
        ("linear_order_lt_trichotomy", "(α : Type) [LinearOrder α] (a b : α) : a < b ∨ a = b ∨ b < a := lt_trichotomy a b"),
        ("linear_order_not_lt", "(α : Type) [LinearOrder α] (a b : α) : ¬ (a < b) ↔ b ≤ a := not_lt"),
        ("linear_order_not_le", "(α : Type) [LinearOrder α] (a b : α) : ¬ (a ≤ b) ↔ b < a := not_le"),
        ("linear_order_min_le_left", "(α : Type) [LinearOrder α] (a b : α) : min a b ≤ a := min_le_left a b"),
        ("linear_order_min_le_right", "(α : Type) [LinearOrder α] (a b : α) : min a b ≤ b := min_le_right a b"),
        ("linear_order_le_max_left", "(α : Type) [LinearOrder α] (a b : α) : a ≤ max a b := le_max_left a b"),
        ("linear_order_le_max_right", "(α : Type) [LinearOrder α] (a b : α) : b ≤ max a b := le_max_right a b"),
        ("linear_order_min_comm", "(α : Type) [LinearOrder α] (a b : α) : min a b = min b a := min_comm a b"),
        ("linear_order_max_comm", "(α : Type) [LinearOrder α] (a b : α) : max a b = max b a := max_comm a b"),
        ("linear_order_min_self", "(α : Type) [LinearOrder α] (a : α) : min a a = a := min_self a"),
        ("linear_order_max_self", "(α : Type) [LinearOrder α] (a : α) : max a a = a := max_self a"),
        ("linear_order_le_min_iff", "(α : Type) [LinearOrder α] (a b c : α) : c ≤ min a b ↔ (c ≤ a ∧ c ≤ b) := le_min_iff"),
        ("linear_order_max_le_iff", "(α : Type) [LinearOrder α] (a b c : α) : max a b ≤ c ↔ (a ≤ c ∧ b ≤ c) := max_le_iff"),
        ("linear_order_eq_or_ne", "(α : Type) [LinearOrder α] (a b : α) : a = b ∨ a ≠ b := eq_or_ne a b"),
    ]
    for idx, (slug, sig) in enumerate(order_l1, start=1):
        decl = f"wp2_l1_ord_{idx:03d}_{slug}"
        add(f"wp2.l1.ord.{idx:03d}", "L1", ["order", "relations"], f"theorem {decl} {sig}", decl, ["relation"], ["reverse_relation", "weaken_relation_le"])

    # 101..150: Algebraic Typeclasses (Semigroup, Monoid, CommMonoid, Group, CommGroup, AddGroup) (50)
    alg_l1 = [
        ("semigroup_mul_assoc", "(G : Type) [Semigroup G] (a b c : G) : a * b * c = a * (b * c) := mul_assoc a b c"),
        ("add_semigroup_assoc", "(A : Type) [AddSemigroup A] (a b c : A) : a + b + c = a + (b + c) := add_assoc a b c"),
        ("comm_semigroup_comm", "(G : Type) [CommSemigroup G] (a b : G) : a * b = b * a := mul_comm a b"),
        ("add_comm_semigroup_comm", "(A : Type) [AddCommSemigroup A] (a b : A) : a + b = b + a := add_comm a b"),
        ("mul_one_class_one_mul", "(M : Type) [MulOneClass M] (x : M) : 1 * x = x := one_mul x"),
        ("mul_one_class_mul_one", "(M : Type) [MulOneClass M] (x : M) : x * 1 = x := mul_one x"),
        ("add_zero_class_zero_add", "(M : Type) [AddZeroClass M] (x : M) : 0 + x = x := zero_add x"),
        ("add_zero_class_add_zero", "(M : Type) [AddZeroClass M] (x : M) : x + 0 = x := add_zero x"),
        ("monoid_npow_zero", "(M : Type) [Monoid M] (x : M) : x ^ 0 = 1 := pow_zero x"),
        ("monoid_npow_one", "(M : Type) [Monoid M] (x : M) : x ^ 1 = x := pow_one x"),
        ("monoid_one_pow", "(M : Type) [Monoid M] (n : Nat) : (1 : M) ^ n = 1 := one_pow n"),
        ("monoid_pow_succ", "(M : Type) [Monoid M] (x : M) (n : Nat) : x ^ (n + 1) = x ^ n * x := pow_succ x n"),
        ("monoid_pow_add", "(M : Type) [Monoid M] (x : M) (m n : Nat) : x ^ (m + n) = x ^ m * x ^ n := pow_add x m n"),
        ("monoid_pow_mul", "(M : Type) [Monoid M] (x : M) (m n : Nat) : x ^ (m * n) = (x ^ m) ^ n := pow_mul x m n"),
        ("add_monoid_zero_nsmul", "(A : Type) [AddMonoid A] (x : A) : 0 • x = 0 := zero_nsmul x"),
        ("add_monoid_one_nsmul", "(A : Type) [AddMonoid A] (x : A) : 1 • x = x := one_nsmul x"),
        ("comm_monoid_mul_left_comm", "(M : Type) [CommMonoid M] (a b c : M) : a * (b * c) = b * (a * c) := mul_left_comm a b c"),
        ("comm_monoid_mul_right_comm", "(M : Type) [CommMonoid M] (a b c : M) : a * b * c = a * c * b := mul_right_comm a b c"),
        ("comm_monoid_mul_pow", "(M : Type) [CommMonoid M] (a b : M) (n : Nat) : (a * b) ^ n = a ^ n * b ^ n := mul_pow a b n"),
        ("add_comm_monoid_left_comm", "(A : Type) [AddCommMonoid A] (a b c : A) : a + (b + c) = b + (a + c) := add_left_comm a b c"),
        ("group_inv_mul_cancel", "(G : Type) [Group G] (a : G) : a⁻¹ * a = 1 := inv_mul_cancel a"),
        ("group_mul_inv_cancel", "(G : Type) [Group G] (a : G) : a * a⁻¹ = 1 := mul_inv_cancel a"),
        ("group_inv_one", "(G : Type) [Group G] : (1 : G)⁻¹ = 1 := inv_one"),
        ("group_inv_inv", "(G : Type) [Group G] (a : G) : a⁻¹⁻¹ = a := inv_inv a"),
        ("group_mul_inv_rev", "(G : Type) [Group G] (a b : G) : (a * b)⁻¹ = b⁻¹ * a⁻¹ := mul_inv_rev a b"),
        ("group_mul_left_cancel", "(G : Type) [Group G] (a b c : G) (h : a * b = a * c) : b = c := mul_left_cancel h"),
        ("group_mul_right_cancel", "(G : Type) [Group G] (a b c : G) (h : a * b = c * b) : a = c := mul_right_cancel h"),
        ("group_inv_inj", "(G : Type) [Group G] (a b : G) : a⁻¹ = b⁻¹ ↔ a = b := inv_inj"),
        ("group_div_eq_mul_inv", "(G : Type) [Group G] (a b : G) : a / b = a * b⁻¹ := div_eq_mul_inv a b"),
        ("group_div_self", "(G : Type) [Group G] (a : G) : a / a = 1 := div_self' a"),
        ("group_div_one", "(G : Type) [Group G] (a : G) : a / 1 = a := div_one a"),
        ("group_one_div", "(G : Type) [Group G] (a : G) : 1 / a = a⁻¹ := one_div a"),
        ("group_inv_div", "(G : Type) [Group G] (a b : G) : (a / b)⁻¹ = b / a := inv_div a b"),
        ("group_mul_div_cancel_right", "(G : Type) [Group G] (a b : G) : a * b / b = a := mul_div_cancel_right a b"),
        ("group_div_mul_cancel", "(G : Type) [Group G] (a b : G) : a / b * b = a := div_mul_cancel a b"),
        ("group_eq_one_iff_inv_eq", "(G : Type) [Group G] (a : G) : a⁻¹ = 1 ↔ a = 1 := inv_eq_one"),
        ("group_conj_one", "(G : Type) [Group G] (g : G) : g * 1 * g⁻¹ = 1 := by rw [mul_one, mul_inv_cancel]"),
        ("group_conj_mul", "(G : Type) [Group G] (g a b : G) : (g * a * g⁻¹) * (g * b * g⁻¹) = g * (a * b) * g⁻¹ := by simp [mul_assoc]"),
        ("comm_group_mul_inv", "(G : Type) [CommGroup G] (a b : G) : (a * b)⁻¹ = a⁻¹ * b⁻¹ := mul_inv a b"),
        ("comm_group_div_mul_eq", "(G : Type) [CommGroup G] (a b c : G) : a / b * c = a * c / b := div_mul_eq_mul_div a b c"),
        ("add_group_neg_add_cancel", "(A : Type) [AddGroup A] (a : A) : -a + a = 0 := neg_add_cancel a"),
        ("add_group_add_neg_cancel", "(A : Type) [AddGroup A] (a : A) : a + -a = 0 := add_neg_cancel a"),
        ("add_group_neg_zero", "(A : Type) [AddGroup A] : -(0 : A) = 0 := neg_zero"),
        ("add_group_neg_neg", "(A : Type) [AddGroup A] (a : A) : -(-a) = a := neg_neg a"),
        ("add_group_sub_eq_add_neg", "(A : Type) [AddGroup A] (a b : A) : a - b = a + -b := sub_eq_add_neg a b"),
        ("add_group_sub_self", "(A : Type) [AddGroup A] (a : A) : a - a = 0 := sub_self a"),
        ("add_group_sub_zero", "(A : Type) [AddGroup A] (a : A) : a - 0 = a := sub_zero a"),
        ("add_group_zero_sub", "(A : Type) [AddGroup A] (a : A) : 0 - a = -a := zero_sub a"),
        ("add_group_neg_sub", "(A : Type) [AddGroup A] (a b : A) : -(a - b) = b - a := neg_sub a b"),
        ("add_comm_group_neg_add", "(A : Type) [AddCommGroup A] (a b : A) : -(a + b) = -a + -b := neg_add a b"),
    ]
    for idx, (slug, sig) in enumerate(alg_l1, start=1):
        decl = f"wp2_l1_alg_{idx:03d}_{slug}"
        add(f"wp2.l1.alg.{idx:03d}", "L1", ["algebra", "typeclass"], f"theorem {decl} {sig}", decl, ["instance_binder", "equality"], ["drop_hypothesis"])

    # =========================================================================
    # L2: 90 Mathlib Constructs (Function, Monotone, List, Predicate Sets)
    # =========================================================================
    # 1..45: Function & Monotonicity constructs (45)
    func_l2 = [
        ("inj_id", "(α : Type) : Function.Injective (@id α) := Function.injective_id"),
        ("surj_id", "(α : Type) : Function.Surjective (@id α) := Function.surjective_id"),
        ("bij_id", "(α : Type) : Function.Bijective (@id α) := Function.bijective_id"),
        ("inj_of_comp", "(α β γ : Type) (g : β → γ) (f : α → β) (h : Function.Injective (g ∘ f)) : Function.Injective f := Function.Injective.of_comp h"),
        ("surj_of_comp", "(α β γ : Type) (g : β → γ) (f : α → β) (h : Function.Surjective (g ∘ f)) : Function.Surjective g := Function.Surjective.of_comp h"),
        ("bij_comp", "(α β γ : Type) (g : β → γ) (f : α → β) (hg : Function.Bijective g) (hf : Function.Bijective f) : Function.Bijective (g ∘ f) := Function.Bijective.comp hg hf"),
        ("inj_of_bij", "(α β : Type) (f : α → β) (hf : Function.Bijective f) : Function.Injective f := hf.1"),
        ("surj_of_bij", "(α β : Type) (f : α → β) (hf : Function.Bijective f) : Function.Surjective f := hf.2"),
        ("left_inv_inj", "(α β : Type) (f : α → β) (g : β → α) (h : Function.LeftInverse g f) : Function.Injective f := h.injective"),
        ("right_inv_surj", "(α β : Type) (f : α → β) (g : β → α) (h : Function.RightInverse g f) : Function.Surjective f := h.surjective"),
        ("involutive_bij", "(α : Type) (f : α → α) (h : Function.Involutive f) : Function.Bijective f := h.bijective"),
        ("involutive_inj", "(α : Type) (f : α → α) (h : Function.Involutive f) : Function.Injective f := h.injective"),
        ("involutive_surj", "(α : Type) (f : α → α) (h : Function.Involutive f) : Function.Surjective f := h.surjective"),
        ("inj_eq_iff", "(α β : Type) (f : α → β) (hf : Function.Injective f) (x y : α) : f x = f y ↔ x = y := hf.eq_iff"),
        ("inj_ne", "(α β : Type) (f : α → β) (hf : Function.Injective f) (x y : α) (hxy : x ≠ y) : f x ≠ f y := hf.ne hxy"),
        ("surj_forall", "(α β : Type) (f : α → β) (hf : Function.Surjective f) (P : β → Prop) : (∀ y : β, P y) ↔ (∀ x : α, P (f x)) := hf.forall"),
        ("surj_exists", "(α β : Type) (f : α → β) (hf : Function.Surjective f) (P : β → Prop) : (∃ y : β, P y) ↔ (∃ x : α, P (f x)) := hf.exists"),
        ("group_mul_left_inj_fn", "(G : Type) [Group G] (a : G) : Function.Injective (fun x : G => a * x) := mul_right_injective a"),
        ("group_mul_right_inj_fn", "(G : Type) [Group G] (a : G) : Function.Injective (fun x : G => x * a) := mul_left_injective a"),
        ("group_inv_involutive", "(G : Type) [Group G] : Function.Involutive (fun x : G => x⁻¹) := inv_involutive"),
        ("mono_id", "(α : Type) [Preorder α] : Monotone (@id α) := monotone_id"),
        ("mono_const", "(α β : Type) [Preorder α] [Preorder β] (b : β) : Monotone (Function.const α b) := monotone_const"),
        ("mono_comp", "(α β γ : Type) [Preorder α] [Preorder β] [Preorder γ] (g : β → γ) (f : α → β) (hg : Monotone g) (hf : Monotone f) : Monotone (g ∘ f) := hg.comp hf"),
        ("anti_comp_anti", "(α β γ : Type) [Preorder α] [Preorder β] [Preorder γ] (g : β → γ) (f : α → β) (hg : Antitone g) (hf : Antitone f) : Monotone (g ∘ f) := hg.comp hf"),
        ("anti_comp_mono", "(α β γ : Type) [Preorder α] [Preorder β] [Preorder γ] (g : β → γ) (f : α → β) (hg : Antitone g) (hf : Monotone f) : Antitone (g ∘ f) := hg.comp_monotone hf"),
        ("mono_comp_anti", "(α β γ : Type) [Preorder α] [Preorder β] [Preorder γ] (g : β → γ) (f : α → β) (hg : Monotone g) (hf : Antitone f) : Antitone (g ∘ f) := hg.comp_antitone hf"),
        ("strict_mono_id", "(α : Type) [Preorder α] : StrictMono (@id α) := strictMono_id"),
        ("strict_mono_comp", "(α β γ : Type) [Preorder α] [Preorder β] [Preorder γ] (g : β → γ) (f : α → β) (hg : StrictMono g) (hf : StrictMono f) : StrictMono (g ∘ f) := hg.comp hf"),
        ("strict_anti_comp", "(α β γ : Type) [Preorder α] [Preorder β] [Preorder γ] (g : β → γ) (f : α → β) (hg : StrictAnti g) (hf : StrictAnti f) : StrictMono (g ∘ f) := hg.comp hf"),
        ("strict_mono_monotone", "(α β : Type) [LinearOrder α] [Preorder β] (f : α → β) (hf : StrictMono f) : Monotone f := hf.monotone"),
        ("strict_anti_antitone", "(α β : Type) [LinearOrder α] [Preorder β] (f : α → β) (hf : StrictAnti f) : Antitone f := hf.antitone"),
        ("strict_mono_inj", "(α β : Type) [LinearOrder α] [Preorder β] (f : α → β) (hf : StrictMono f) : Function.Injective f := hf.injective"),
        ("strict_anti_inj", "(α β : Type) [LinearOrder α] [Preorder β] (f : α → β) (hf : StrictAnti f) : Function.Injective f := hf.injective"),
        ("strict_mono_lt_iff", "(α β : Type) [LinearOrder α] [Preorder β] (f : α → β) (hf : StrictMono f) (a b : α) : f a < f b ↔ a < b := hf.lt_iff_lt"),
        ("strict_mono_le_iff", "(α β : Type) [LinearOrder α] [Preorder β] (f : α → β) (hf : StrictMono f) (a b : α) : f a ≤ f b ↔ a ≤ b := hf.le_iff_le"),
        ("mono_apply_le", "(α β : Type) [Preorder α] [Preorder β] (f : α → β) (hf : Monotone f) (a b : α) (h : a ≤ b) : f a ≤ f b := hf h"),
        ("anti_apply_le", "(α β : Type) [Preorder α] [Preorder β] (f : α → β) (hf : Antitone f) (a b : α) (h : a ≤ b) : f b ≤ f a := hf h"),
        ("nat_succ_strict_mono", ": StrictMono Nat.succ := fun _ _ h => Nat.succ_lt_succ h"),
        ("nat_add_left_mono", "(c : Nat) : Monotone (fun n : Nat => c + n) := fun _ _ h => Nat.add_le_add_left h c"),
        ("nat_add_right_mono", "(c : Nat) : Monotone (fun n : Nat => n + c) := fun _ _ h => Nat.add_le_add_right h c"),
        ("nat_mul_left_mono", "(c : Nat) : Monotone (fun n : Nat => c * n) := fun _ _ h => Nat.mul_le_mul_left c h"),
        ("fn_has_left_inv_iff", "(α β : Type) (f : α → β) (g : β → α) (h : ∀ x : α, g (f x) = x) : Function.LeftInverse g f := h"),
        ("fn_has_right_inv_iff", "(α β : Type) (f : α → β) (g : β → α) (h : ∀ y : β, f (g y) = y) : Function.RightInverse g f := h"),
        ("fn_semiconj_comp", "(α : Type) (f ga gb : α → α) (h1 : Function.Semiconj f ga gb) : ∀ x : α, f (ga x) = gb (f x) := h1"),
        ("fn_commute_symm", "(α : Type) (f g : α → α) (h : Function.Commute f g) : Function.Commute g f := h.symm"),
    ]
    for idx, (slug, sig) in enumerate(func_l2, start=1):
        decl = f"wp2_l2_fn_{idx:03d}_{slug}"
        add(f"wp2.l2.fn.{idx:03d}", "L2", ["construct", "function"], f"theorem {decl} {sig}", decl, ["application"], ["drop_hypothesis", "reverse_composition"])

    # 46..90: List, Membership, Option, and Predicate-Set Algebra (45)
    list_l2 = [
        ("list_length_nil", "(α : Type) : ([] : List α).length = 0 := List.length_nil"),
        ("list_length_cons", "(α : Type) (a : α) (l : List α) : (a :: l).length = l.length + 1 := List.length_cons"),
        ("list_length_append", "(α : Type) (l1 l2 : List α) : (l1 ++ l2).length = l1.length + l2.length := List.length_append"),
        ("list_length_reverse", "(α : Type) (l : List α) : l.reverse.length = l.length := List.length_reverse"),
        ("list_length_map", "(α β : Type) (f : α → β) (l : List α) : (l.map f).length = l.length := List.length_map f"),
        ("list_append_nil", "(α : Type) (l : List α) : l ++ [] = l := List.append_nil l"),
        ("list_nil_append", "(α : Type) (l : List α) : [] ++ l = l := List.nil_append l"),
        ("list_append_assoc", "(α : Type) (l1 l2 l3 : List α) : l1 ++ l2 ++ l3 = l1 ++ (l2 ++ l3) := List.append_assoc l1 l2 l3"),
        ("list_reverse_nil", "(α : Type) : ([] : List α).reverse = [] := List.reverse_nil"),
        ("list_reverse_reverse", "(α : Type) (l : List α) : l.reverse.reverse = l := List.reverse_reverse l"),
        ("list_reverse_append", "(α : Type) (l1 l2 : List α) : (l1 ++ l2).reverse = l2.reverse ++ l1.reverse := List.reverse_append"),
        ("list_map_nil", "(α β : Type) (f : α → β) : ([] : List α).map f = [] := List.map_nil"),
        ("list_map_cons", "(α β : Type) (f : α → β) (a : α) (l : List α) : (a :: l).map f = f a :: l.map f := List.map_cons"),
        ("list_map_append", "(α β : Type) (f : α → β) (l1 l2 : List α) : (l1 ++ l2).map f = l1.map f ++ l2.map f := List.map_append"),
        ("list_map_id", "(α : Type) (l : List α) : l.map id = l := List.map_id l"),
        ("list_map_map", "(α β γ : Type) (g : β → γ) (f : α → β) (l : List α) : (l.map f).map g = l.map (g ∘ f) := List.map_map"),
        ("list_mem_nil_iff", "(α : Type) (a : α) : a ∈ ([] : List α) ↔ False := List.mem_nil_iff a"),
        ("list_not_mem_nil", "(α : Type) (a : α) : a ∉ ([] : List α) := List.not_mem_nil"),
        ("list_mem_cons_self", "(α : Type) (a : α) (l : List α) : a ∈ a :: l := List.mem_cons_self"),
        ("list_mem_cons_of_mem", "(α : Type) (b a : α) (l : List α) (h : a ∈ l) : a ∈ b :: l := List.mem_cons_of_mem b h"),
        ("list_mem_cons_iff", "(α : Type) (a b : α) (l : List α) : a ∈ b :: l ↔ (a = b ∨ a ∈ l) := List.mem_cons"),
        ("list_mem_append_iff", "(α : Type) (a : α) (l1 l2 : List α) : a ∈ l1 ++ l2 ↔ (a ∈ l1 ∨ a ∈ l2) := List.mem_append"),
        ("list_mem_reverse_iff", "(α : Type) (a : α) (l : List α) : a ∈ l.reverse ↔ a ∈ l := List.mem_reverse"),
        ("list_mem_singleton_iff", "(α : Type) (a b : α) : a ∈ [b] ↔ a = b := List.mem_singleton"),
        ("list_mem_map_of_mem", "(α β : Type) (f : α → β) (a : α) (l : List α) (h : a ∈ l) : f a ∈ l.map f := List.mem_map_of_mem h"),
        ("list_replicate_zero", "(α : Type) (a : α) : List.replicate 0 a = [] := List.replicate_zero"),
        ("list_length_replicate", "(α : Type) (n : Nat) (a : α) : (List.replicate n a).length = n := List.length_replicate"),
        ("list_cons_ne_nil", "(α : Type) (a : α) (l : List α) : a :: l ≠ [] := List.cons_ne_nil a l"),
        ("list_head_cons", "(α : Type) (a : α) (l : List α) : (a :: l).head? = some a := rfl"),
        ("list_tail_cons", "(α : Type) (a : α) (l : List α) : (a :: l).tail = l := rfl"),
        ("option_map_none", "(α β : Type) (f : α → β) : (none : Option α).map f = none := rfl"),
        ("option_map_some", "(α β : Type) (f : α → β) (a : α) : (some a).map f = some (f a) := rfl"),
        ("option_isSome_some", "(α : Type) (a : α) : (some a).isSome = true := rfl"),
        ("option_isNone_none", "(α : Type) : (none : Option α).isNone = true := rfl"),
        ("option_getD_some", "(α : Type) (a d : α) : (some a).getD d = a := rfl"),
        ("option_getD_none", "(α : Type) (d : α) : (none : Option α).getD d = d := rfl"),
        ("pset_sub_refl", "(α : Type) (S : α → Prop) : ∀ x : α, S x → S x := fun _ h => h"),
        ("pset_sub_trans", "(α : Type) (A B C : α → Prop) (h1 : ∀ x : α, A x → B x) (h2 : ∀ x : α, B x → C x) : ∀ x : α, A x → C x := fun x hx => h2 x (h1 x hx)"),
        ("pset_inter_sub_l", "(α : Type) (A B : α → Prop) : ∀ x : α, (A x ∧ B x) → A x := fun _ h => h.1"),
        ("pset_inter_sub_r", "(α : Type) (A B : α → Prop) : ∀ x : α, (A x ∧ B x) → B x := fun _ h => h.2"),
        ("pset_sub_union_l", "(α : Type) (A B : α → Prop) : ∀ x : α, A x → (A x ∨ B x) := fun _ h => Or.inl h"),
        ("pset_sub_union_r", "(α : Type) (A B : α → Prop) : ∀ x : α, B x → (A x ∨ B x) := fun _ h => Or.inr h"),
        ("pset_compl_anti", "(α : Type) (A B : α → Prop) (h : ∀ x : α, A x → B x) : ∀ x : α, ¬ B x → ¬ A x := fun x hnb ha => hnb (h x ha)"),
        ("pset_disjoint_symm", "(α : Type) (A B : α → Prop) (h : ∀ x : α, ¬ (A x ∧ B x)) : ∀ x : α, ¬ (B x ∧ A x) := fun x ⟨hb, ha⟩ => h x ⟨ha, hb⟩"),
        ("pset_empty_sub", "(α : Type) (A : α → Prop) : ∀ x : α, False → A x := fun _ => False.elim"),
    ]
    for idx, (slug, sig) in enumerate(list_l2, start=1):
        decl = f"wp2_l2_col_{idx:03d}_{slug}"
        add(f"wp2.l2.col.{idx:03d}", "L2", ["collections", "list"], f"theorem {decl} {sig}", decl, ["application"], ["change_mem_to_subset", "drop_hypothesis"])

    # =========================================================================
    # L3: 50 Coercions, Subtypes, Fin, Sigma, Dependent Types, Structures
    # =========================================================================
    dep_l3 = [
        ("coe_nat_int_zero", ": ((0 : Nat) : Int) = 0 := rfl"),
        ("coe_nat_int_one", ": ((1 : Nat) : Int) = 1 := rfl"),
        ("coe_nat_int_add", "(a b : Nat) : ((a + b : Nat) : Int) = (a : Int) + (b : Int) := Int.natCast_add a b"),
        ("coe_nat_int_mul", "(a b : Nat) : ((a * b : Nat) : Int) = (a : Int) * (b : Int) := Int.natCast_mul a b"),
        ("coe_nat_int_nonneg", "(n : Nat) : (0 : Int) ≤ (n : Int) := Int.natCast_nonneg n"),
        ("coe_nat_int_inj", "(m n : Nat) (h : (m : Int) = (n : Int)) : m = n := Int.ofNat.inj h"),
        ("coe_nat_int_le_iff", "(m n : Nat) : (m : Int) ≤ (n : Int) ↔ m ≤ n := Int.ofNat_le"),
        ("coe_nat_int_lt_iff", "(m n : Nat) : (m : Int) < (n : Int) ↔ m < n := Int.ofNat_lt"),
        ("coe_nat_int_succ", "(n : Nat) : ((n + 1 : Nat) : Int) = (n : Int) + 1 := rfl"),
        ("coe_nat_int_ne_neg_succ", "(m n : Nat) : (m : Int) ≠ Int.negSucc n := fun h => Int.noConfusion h"),
        ("fin_val_lt_bound", "(n : Nat) (i : Fin n) : i.val < n := i.isLt"),
        ("fin_coe_lt_bound", "(n : Nat) (i : Fin n) : (i : Nat) < n := i.isLt"),
        ("fin_val_eq_of_eq", "(n : Nat) (i j : Fin n) (h : i = j) : (i : Nat) = (j : Nat) := congrArg Fin.val h"),
        ("fin_ext_val", "(n : Nat) (i j : Fin n) (h : i.val = j.val) : i = j := Fin.ext h"),
        ("fin_zero_val", "(n : Nat) : (⟨0, Nat.succ_pos n⟩ : Fin (n + 1)).val = 0 := rfl"),
        ("fin_le_bound", "(n : Nat) (i : Fin n) : (i : Nat) ≤ n := Nat.le_of_lt i.isLt"),
        ("fin_succ_val", "(n : Nat) (i : Fin n) : (i.succ : Nat) = (i : Nat) + 1 := rfl"),
        ("fin_castSucc_lt", "(n : Nat) (i : Fin n) : i.val < n + 1 := Nat.lt_succ_of_lt i.isLt"),
        ("subtype_property", "(α : Type) (P : α → Prop) (s : {x : α // P x}) : P s.val := s.property"),
        ("subtype_ext_eq", "(α : Type) (P : α → Prop) (s t : {x : α // P x}) (h : s.val = t.val) : s = t := Subtype.ext h"),
        ("subtype_val_inj", "(α : Type) (P : α → Prop) (s t : {x : α // P x}) (h : s = t) : s.val = t.val := congrArg Subtype.val h"),
        ("subtype_mk_val", "(α : Type) (P : α → Prop) (a : α) (ha : P a) : (⟨a, ha⟩ : {x : α // P x}).val = a := rfl"),
        ("subtype_pos_nat_ne_zero", "(s : {n : Nat // 0 < n}) : s.val ≠ 0 := Nat.ne_of_gt s.property"),
        ("subtype_pos_nat_ge_one", "(s : {n : Nat // 0 < n}) : 1 ≤ s.val := s.property"),
        ("subtype_even_lift", "(s : {n : Nat // ∃ k : Nat, n = 2 * k}) : ∃ k : Nat, s.val = 2 * k := s.property"),
        ("subtype_map_val", "(α β : Type) (P : α → Prop) (Q : β → Prop) (f : α → β) (hf : ∀ x : α, P x → Q (f x)) (s : {x : α // P x}) : (⟨f s.val, hf s.val s.property⟩ : {y : β // Q y}).val = f s.val := rfl"),
        ("sigma_fst_mk", "(α : Type) (β : α → Type) (a : α) (b : β a) : (⟨a, b⟩ : (x : α) × β x).1 = a := rfl"),
        ("sigma_snd_mk", "(α : Type) (β : α → Type) (a : α) (b : β a) : (⟨a, b⟩ : (x : α) × β x).2 = b := rfl"),
        ("sigma_eta", "(α : Type) (β : α → Type) (p : (x : α) × β x) : (⟨p.1, p.2⟩ : (x : α) × β x) = p := rfl"),
        ("psigma_fst_mk", "(α : Type) (β : α → Prop) (a : α) (b : β a) : (⟨a, b⟩ : PSigma β).1 = a := rfl"),
        ("dep_pi_const", "(α : Type) (β : α → Type) (f : (x : α) → β x) (a : α) : (fun x : α => f x) a = f a := rfl"),
        ("dep_pi_congr_fun", "(α : Type) (β : α → Type) (f g : (x : α) → β x) (h : f = g) (a : α) : f a = g a := congrFun h a"),
        ("dep_pi_comp", "(α : Type) (β : α → Type) (γ : (a : α) → β a → Type) (g : (a : α) → (b : β a) → γ a b) (f : (a : α) → β a) (a : α) : (fun x : α => g x (f x)) a = g a (f a) := rfl"),
        ("pprod_fst", "(P Q : Prop) (p : PProd P Q) : P := p.1"),
        ("pprod_snd", "(P Q : Prop) (p : PProd P Q) : Q := p.2"),
        ("plift_up_down", "(α : Type) (a : α) : (PLift.up a).down = a := rfl"),
        ("ulift_up_down", "(α : Type) (a : α) : (ULift.up a).down = a := rfl"),
        ("decide_eq_true_iff", "(P : Prop) [Decidable P] : decide P = true ↔ P := decide_eq_true_iff"),
        ("decide_eq_false_iff", "(P : Prop) [Decidable P] : decide P = false ↔ ¬ P := decide_eq_false_iff_not"),
        ("decidable_em", "(P : Prop) [Decidable P] : P ∨ ¬ P := Decidable.em P"),
        ("decidable_by_contradiction", "(P : Prop) [Decidable P] (h : ¬ P → False) : P := Decidable.byContradiction h"),
        ("inhabited_default_eq", "(α : Type) [Inhabited α] : (default : α) = default := rfl"),
        ("nonempty_of_inhabited", "(α : Type) [Inhabited α] : Nonempty α := ⟨default⟩"),
        ("nonempty_intro_elem", "(α : Type) (a : α) : Nonempty α := ⟨a⟩"),
        ("nonempty_map_fn", "(α β : Type) (f : α → β) (h : Nonempty α) : Nonempty β := let ⟨a⟩ := h; ⟨f a⟩"),
        ("subsingleton_all_eq", "(α : Type) [Subsingleton α] (a b : α) : a = b := Subsingleton.elim a b"),
        ("unique_eq_default", "(α : Type) [Unique α] (a : α) : a = default := Unique.eq_default a"),
        ("prod_lex_refl_eq", "(α β : Type) (p : α × β) : p.1 = p.1 ∧ p.2 = p.2 := ⟨rfl, rfl⟩"),
        ("sum_inl_inj", "(α β : Type) (a1 a2 : α) (h : (Sum.inl a1 : α ⊕ β) = Sum.inl a2) : a1 = a2 := Sum.inl.inj h"),
        ("sum_inr_ne_inl", "(α β : Type) (a : α) (b : β) : (Sum.inr b : α ⊕ β) ≠ Sum.inl a := by intro h; cases h"),
    ]
    for idx, (slug, sig) in enumerate(dep_l3, start=1):
        decl = f"wp2_l3_dep_{idx:03d}_{slug}"
        add(f"wp2.l3.dep.{idx:03d}", "L3", ["dependent", "coercion", "subtype"], f"theorem {decl} {sig}", decl, ["equality"], ["change_domain", "drop_hypothesis"])

    # =========================================================================
    # L4: 40 Pattern Matches, Conditionals (`ite`/`dite`), Recursion, Opaque
    # =========================================================================
    prog_l4_defs = [
        ("def", "wp2_l4_prog_001_nat_is_zero", "(n : Nat) : Bool := match n with | 0 => true | _ + 1 => false", ["match"]),
        ("theorem", "wp2_l4_prog_002_nat_is_zero_zero", ": wp2_l4_prog_001_nat_is_zero 0 = true := rfl", ["equality", "application"]),
        ("theorem", "wp2_l4_prog_003_nat_is_zero_succ", "(n : Nat) : wp2_l4_prog_001_nat_is_zero (n + 1) = false := rfl", ["equality", "application"]),
        ("def", "wp2_l4_prog_004_option_to_list", "(α : Type) (o : Option α) : List α := match o with | none => [] | some x => [x]", ["match"]),
        ("theorem", "wp2_l4_prog_005_option_to_list_none", "(α : Type) : wp2_l4_prog_004_option_to_list α none = [] := rfl", ["equality"]),
        ("theorem", "wp2_l4_prog_006_option_to_list_some", "(α : Type) (x : α) : wp2_l4_prog_004_option_to_list α (some x) = [x] := rfl", ["equality"]),
        ("def", "wp2_l4_prog_007_bool_cond_nat", "(b : Bool) (x y : Nat) : Nat := match b with | true => x | false => y", ["match"]),
        ("theorem", "wp2_l4_prog_008_bool_cond_true", "(x y : Nat) : wp2_l4_prog_007_bool_cond_nat true x y = x := rfl", ["equality"]),
        ("theorem", "wp2_l4_prog_009_bool_cond_false", "(x y : Nat) : wp2_l4_prog_007_bool_cond_nat false x y = y := rfl", ["equality"]),
        ("def", "wp2_l4_prog_010_sum_elim_same", "(α : Type) (s : α ⊕ α) : α := match s with | Sum.inl a => a | Sum.inr a => a", ["match"]),
        ("theorem", "wp2_l4_prog_011_sum_elim_inl", "(α : Type) (a : α) : wp2_l4_prog_010_sum_elim_same α (Sum.inl a) = a := rfl", ["equality"]),
        ("theorem", "wp2_l4_prog_012_sum_elim_inr", "(α : Type) (a : α) : wp2_l4_prog_010_sum_elim_same α (Sum.inr a) = a := rfl", ["equality"]),
        ("def", "wp2_l4_prog_013_list_head_default", "(α : Type) (d : α) (l : List α) : α := match l with | [] => d | x :: _ => x", ["match"]),
        ("theorem", "wp2_l4_prog_014_list_head_default_nil", "(α : Type) (d : α) : wp2_l4_prog_013_list_head_default α d [] = d := rfl", ["equality"]),
        ("theorem", "wp2_l4_prog_015_list_head_default_cons", "(α : Type) (d x : α) (xs : List α) : wp2_l4_prog_013_list_head_default α d (x :: xs) = x := rfl", ["equality"]),
        ("theorem", "wp2_l4_prog_016_ite_true", "(α : Type) (P : Prop) [Decidable P] (a b : α) (h : P) : (if P then a else b) = a := if_pos h", ["match", "equality", "hypothesis"]),
        ("theorem", "wp2_l4_prog_017_ite_false", "(α : Type) (P : Prop) [Decidable P] (a b : α) (h : ¬ P) : (if P then a else b) = b := if_neg h", ["match", "equality", "hypothesis"]),
        ("theorem", "wp2_l4_prog_018_ite_same", "(α : Type) (P : Prop) [Decidable P] (a : α) : (if P then a else a) = a := ite_self a", ["match", "equality"]),
        ("theorem", "wp2_l4_prog_019_dite_true", "(α : Type) (P : Prop) [Decidable P] (t : P → α) (e : ¬ P → α) (h : P) : (if hp : P then t hp else e hp) = t h := dif_pos h", ["match", "equality"]),
        ("theorem", "wp2_l4_prog_020_dite_false", "(α : Type) (P : Prop) [Decidable P] (t : P → α) (e : ¬ P → α) (h : ¬ P) : (if hp : P then t hp else e hp) = e h := dif_neg h", ["match", "equality"]),
        ("def", "wp2_l4_prog_021_nat_clamp_zero", "(n : Nat) : Nat := if n == 0 then 0 else n", ["match"]),
        ("theorem", "wp2_l4_prog_022_nat_clamp_zero_eq", "(n : Nat) : wp2_l4_prog_021_nat_clamp_zero n = n := by unfold wp2_l4_prog_021_nat_clamp_zero; split <;> simp_all", ["equality"]),
        ("def", "wp2_l4_prog_023_prod_swap_match", "(α β : Type) (p : α × β) : β × α := match p with | (a, b) => (b, a)", ["match", "tuple"]),
        ("theorem", "wp2_l4_prog_024_prod_swap_invol", "(α β : Type) (p : α × β) : wp2_l4_prog_023_prod_swap_match β α (wp2_l4_prog_023_prod_swap_match α β p) = p := rfl", ["equality"]),
        ("def", "wp2_l4_prog_025_nat_double_rec", ": Nat → Nat | 0 => 0 | n + 1 => wp2_l4_prog_025_nat_double_rec n + 2", ["match"]),
        ("theorem", "wp2_l4_prog_026_nat_double_rec_zero", ": wp2_l4_prog_025_nat_double_rec 0 = 0 := rfl", ["equality"]),
        ("theorem", "wp2_l4_prog_027_nat_double_rec_one", ": wp2_l4_prog_025_nat_double_rec 1 = 2 := rfl", ["equality"]),
        ("def", "wp2_l4_prog_028_list_sum_nat", ": List Nat → Nat | [] => 0 | x :: xs => x + wp2_l4_prog_028_list_sum_nat xs", ["match"]),
        ("theorem", "wp2_l4_prog_029_list_sum_nil", ": wp2_l4_prog_028_list_sum_nat [] = 0 := rfl", ["equality"]),
        ("theorem", "wp2_l4_prog_030_list_sum_singleton", "(x : Nat) : wp2_l4_prog_028_list_sum_nat [x] = x := Nat.add_zero x", ["equality"]),
        ("def", "wp2_l4_prog_031_bool_xor_match", "(a b : Bool) : Bool := match a, b with | true, false => true | false, true => true | _, _ => false", ["match"]),
        ("theorem", "wp2_l4_prog_032_bool_xor_self", "(b : Bool) : wp2_l4_prog_031_bool_xor_match b b = false := by cases b <;> rfl", ["equality"]),
        ("theorem", "wp2_l4_prog_033_bool_xor_comm", "(a b : Bool) : wp2_l4_prog_031_bool_xor_match a b = wp2_l4_prog_031_bool_xor_match b a := by cases a <;> cases b <;> rfl", ["equality"]),
        ("def", "wp2_l4_prog_034_option_bind_simple", "(α β : Type) (o : Option α) (f : α → Option β) : Option β := match o with | none => none | some a => f a", ["match"]),
        ("theorem", "wp2_l4_prog_035_option_bind_none", "(α β : Type) (f : α → Option β) : wp2_l4_prog_034_option_bind_simple α β none f = none := rfl", ["equality"]),
        ("theorem", "wp2_l4_prog_036_option_bind_some", "(α β : Type) (a : α) (f : α → Option β) : wp2_l4_prog_034_option_bind_simple α β (some a) f = f a := rfl", ["equality"]),
        ("theorem", "wp2_l4_prog_037_opaque_unary_congr", "(a b : Nat) (h : a = b) : wp2OpaqueUnary a = wp2OpaqueUnary b := congrArg wp2OpaqueUnary h", ["equality", "opaque_or_unregistered_constant"]),
        ("theorem", "wp2_l4_prog_038_opaque_binary_refl", "(a b : Nat) : wp2OpaqueBinary a b = wp2OpaqueBinary a b := rfl", ["equality", "opaque_or_unregistered_constant"]),
        ("theorem", "wp2_l4_prog_039_opaque_pred_imp", "(n : Nat) (h : wp2OpaquePred n) : wp2OpaquePred n := h", ["implication", "opaque_or_unregistered_constant"]),
        ("theorem", "wp2_l4_prog_040_quot_ind_eq", "(α : Type) (r : α → α → Prop) (x y : α) (h : x = y) : Quot.mk r x = Quot.mk r y := congrArg (Quot.mk r) h", ["equality", "opaque_or_unregistered_constant"]),
    ]
    for idx, (kw, decl, sig, feats) in enumerate(prog_l4_defs, start=1):
        tags = ["programs", "match"] + (["opaque", "fallback"] if "opaque" in decl or "quot" in decl else [])
        add(f"wp2.l4.prog.{idx:03d}", "L4", tags, f"{kw} {decl} {sig}", decl, feats, ["invent_terminology" if "opaque" in tags else "drop_hypothesis"])

    assert len(specs) == 450, f"Expected 450 WP2 fixtures, got {len(specs)}"
    return specs


def main() -> int:
    fixture_schema = json.loads((ROOT / "schemas/fixture.schema.json").read_text(encoding="utf-8"))
    validator = Draft202012Validator(fixture_schema)
    specs = build_specs()

    lean_lines = [
        "import Mathlib.Algebra.Group.Defs",
        "import Mathlib.Algebra.Group.Basic",
        "import Mathlib.Order.Basic",
        "import Mathlib.Order.MinMax",
        "import Mathlib.Order.Monotone.Basic",
        "import Mathlib.Logic.Function.Basic",
        "",
        "namespace Gloss.WP2Fixtures",
        "",
        "opaque wp2OpaqueUnary : Nat → Nat",
        "opaque wp2OpaqueBinary : Nat → Nat → Nat",
        "opaque wp2OpaquePred : Nat → Prop",
        "",
    ]

    manifest_decls: list[str] = []

    for idx, (fid, level, tags, src, decl, feats, muts) in enumerate(specs, start=1):
        full_decl = f"Gloss.WP2Fixtures.{decl}"
        manifest_decls.append(full_decl)
        fixture = {
            "fixture_id": fid,
            "lean": {
                "module": "Gloss.WP2Fixtures",
                "source": src,
                "declaration": full_decl,
            },
            "expectations": {
                "critical_features": feats,
                "canonical_text": None,
                "allowed_status": (
                    ["partial", "loss_accounted", "exact_structural"]
                    if "opaque" in tags
                    else ["exact_structural", "equivalent_conventional", "loss_accounted"]
                ),
                "forbidden_mutations": muts,
            },
            "tags": [level, "wp2", *tags],
            "provenance": {
                "author": "GCL-WP2",
                "date": ISSUED_DATE,
                "wp2_index": idx,
            },
        }
        validator.validate(fixture)
        subdir = ROOT / "examples/fixtures" / f"wp2_{level.lower()}"
        write_utf8(subdir / f"{fid.replace('.', '_')}.json", json.dumps(fixture, indent=2, ensure_ascii=False))
        lean_lines.append(src)
        lean_lines.append("")

    lean_lines.append("end Gloss.WP2Fixtures")
    write_utf8(ROOT / "scaffold/Gloss/WP2Fixtures.lean", "\n".join(lean_lines))

    # Also write a 505-declaration manifest combining all 55 WP0 seed fixtures + all 450 WP2 fixtures!
    seed_manifest_lines = [
        line.strip()
        for line in (ROOT / "examples/manifests/wp1_110_declarations.txt").read_text(encoding="utf-8").splitlines()
        if line.strip().startswith("Gloss.SeedFixtures.")
    ]
    all_505 = seed_manifest_lines + manifest_decls
    write_utf8(
        ROOT / "examples/manifests/wp2_505_fixture_declarations.txt",
        "# 505 Kernel-Checked GLOSS Fixture Declarations (55 WP0 Seed + 450 WP2 L0-L4)\n" + "\n".join(all_505),
    )

    print(f"Generated {len(specs)} WP2 fixtures, scaffold/Gloss/WP2Fixtures.lean, and 505-declaration manifest.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
