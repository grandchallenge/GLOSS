import Mathlib.Algebra.Group.Defs
import Mathlib.Algebra.Group.Basic
import Mathlib.Order.Basic
import Mathlib.Order.Monotone.Basic
import Mathlib.Logic.Function.Basic

namespace Gloss.SeedFixtures

theorem seed_binders_explicit_id (α : Type) (x : α) : x = x := rfl

theorem seed_binders_implicit_type {α : Type} (x : α) : x = x := rfl

theorem seed_binders_strict_implicit ⦃α : Type⦄ (x : α) : x = x := rfl

theorem seed_binders_inhabited_instance (α : Type) [Inhabited α] : default = (default : α) := rfl

theorem seed_binders_dependent_family (α : Type) (β : α → Type) (f : (x : α) → β x) (a : α) : f a = f a := rfl

theorem seed_binders_multi_grouped (α : Type) (x y : α) (h : x = y) : y = x := h.symm

theorem seed_quant_forall_simple (α : Type) (P : α → Prop) (h : ∀ x : α, P x) (a : α) : P a := h a

theorem seed_quant_exists_intro (α : Type) (P : α → Prop) (a : α) (h : P a) : ∃ x : α, P x := ⟨a, h⟩

theorem seed_quant_ef_to_fe (α β : Type) (R : α → β → Prop) : (∃ y : β, ∀ x : α, R x y) → (∀ x : α, ∃ y : β, R x y) := fun ⟨y, hy⟩ x => ⟨y, hy x⟩

theorem seed_quant_forall_and (α : Type) (P Q : α → Prop) : (∀ x : α, P x ∧ Q x) → (∀ x : α, P x) := fun h x => (h x).1

theorem seed_quant_exists_or (α : Type) (P Q : α → Prop) : (∃ x : α, P x) → (∃ x : α, P x ∨ Q x) := fun ⟨x, hx⟩ => ⟨x, Or.inl hx⟩

theorem seed_quant_nested_three (T : Nat → Nat → Nat → Prop) (h : ∀ ε : Nat, ∃ δ : Nat, ∀ x : Nat, T ε δ x) : ∀ ε : Nat, ∃ δ : Nat, ∀ x : Nat, T ε δ x := h

theorem seed_imp_identity (P : Prop) : P → P := fun h => h

theorem seed_imp_modus_ponens (P Q : Prop) (hp : P) (hpq : P → Q) : Q := hpq hp

theorem seed_imp_transitivity (P Q R : Prop) : (P → Q) → (Q → R) → (P → R) := fun hpq hqr hp => hqr (hpq hp)

theorem seed_imp_nested_left (P Q R : Prop) (h : (P → Q) → R) (hq : Q) : R := h (fun _ => hq)

theorem seed_imp_contrapositive (P Q : Prop) : (P → Q) → (¬ Q → ¬ P) := fun hpq hnq hp => hnq (hpq hp)

theorem seed_conn_and_comm (P Q : Prop) : P ∧ Q → Q ∧ P := fun ⟨hp, hq⟩ => ⟨hq, hp⟩

theorem seed_conn_and_assoc (P Q R : Prop) : (P ∧ Q) ∧ R ↔ P ∧ (Q ∧ R) := ⟨fun ⟨⟨hp, hq⟩, hr⟩ => ⟨hp, ⟨hq, hr⟩⟩, fun ⟨hp, ⟨hq, hr⟩⟩ => ⟨⟨hp, hq⟩, hr⟩⟩

theorem seed_conn_or_comm (P Q : Prop) : P ∨ Q → Q ∨ P := fun h => h.elim Or.inr Or.inl

theorem seed_conn_and_or_distrib (P Q R : Prop) : P ∧ (Q ∨ R) → (P ∧ Q) ∨ (P ∧ R) := fun ⟨hp, hqr⟩ => hqr.elim (fun hq => Or.inl ⟨hp, hq⟩) (fun hr => Or.inr ⟨hp, hr⟩)

theorem seed_conn_iff_refl (P : Prop) : P ↔ P := Iff.rfl

theorem seed_conn_iff_symm (P Q : Prop) (h : P ↔ Q) : Q ↔ P := h.symm

theorem seed_neg_noncontradiction (P : Prop) : ¬ (P ∧ ¬ P) := fun ⟨hp, hnp⟩ => hnp hp

theorem seed_neg_double_intro (P : Prop) : P → ¬ ¬ P := fun hp hnp => hnp hp

theorem seed_neg_de_morgan_or (P Q : Prop) : ¬ (P ∨ Q) ↔ (¬ P ∧ ¬ Q) := ⟨fun h => ⟨fun hp => h (Or.inl hp), fun hq => h (Or.inr hq)⟩, fun ⟨hnp, hnq⟩ h => h.elim hnp hnq⟩

theorem seed_neg_not_exists (α : Type) (P : α → Prop) : (¬ ∃ x : α, P x) ↔ (∀ x : α, ¬ P x) := ⟨fun h x hx => h ⟨x, hx⟩, fun h ⟨x, hx⟩ => h x hx⟩

theorem seed_rel_eq_trans (α : Type) (a b c : α) (h1 : a = b) (h2 : b = c) : a = c := h1.trans h2

theorem seed_rel_ne_symm (α : Type) (a b : α) (h : a ≠ b) : b ≠ a := Ne.symm h

theorem seed_rel_nat_le_refl (n : Nat) : n ≤ n := Nat.le_refl n

theorem seed_rel_nat_lt_le (a b c : Nat) (h1 : a < b) (h2 : b ≤ c) : a < c := Nat.lt_of_lt_of_le h1 h2

theorem seed_rel_nat_zero_le (n : Nat) : 0 ≤ n := Nat.zero_le n

theorem seed_rel_list_mem (α : Type) (a x : α) (h : x ∈ [a]) : x = a := List.mem_singleton.mp h

theorem seed_rel_pred_subset (α : Type) (s t : α → Prop) (h : ∀ x : α, s x → t x) (a : α) (ha : s a) : t a := h a ha

theorem seed_tc_add_zero (α : Type) [AddZeroClass α] (x : α) : x + 0 = x := add_zero x

theorem seed_tc_group_inv (α : Type) [Group α] (x : α) : x * x⁻¹ = 1 := mul_inv_cancel x

theorem seed_tc_group_eq_inv {α : Type} [Group α] (x y : α) (h : x * y = 1) : x = y⁻¹ := eq_inv_of_mul_eq_one_left h

theorem seed_tc_comm_monoid (α : Type) [CommMonoid α] (a b : α) : a * b = b * a := mul_comm a b

theorem seed_tc_linear_order (α : Type) [LinearOrder α] (a b : α) : a ≤ b ∨ b ≤ a := le_total a b

theorem seed_coe_nat_to_int (n : Nat) : ((n : Int) + 0) = (n : Int) := Int.add_zero (n : Int)

theorem seed_coe_nat_cast_add (m n : Nat) : ((m + n : Nat) : Int) = (m : Int) + (n : Int) := Int.natCast_add m n

theorem seed_coe_subtype_prop (x : {n : Nat // 0 < n}) : 0 < x.1 := x.2

theorem seed_coe_fin_lt (n : Nat) (i : Fin n) : (i : Nat) < n := i.isLt

def seed_term_const_fn (α β : Type) : α → β → α := fun a _ => a

def seed_term_comp (α β γ : Type) (g : β → γ) (f : α → β) : α → γ := fun x => g (f x)

theorem seed_term_let_double (n : Nat) : (let y := n + n; y) = n + n := rfl

def seed_term_let_quad (n : Nat) : Nat := let d := n + n; d + d

theorem seed_term_prod_fst (α β : Type) (p : α × β) : (p.1, p.2) = p := rfl

def seed_term_option_default (α : Type) (d : α) (o : Option α) : α := match o with | none => d | some x => x

theorem seed_app_id_injective (α : Type) : Function.Injective (fun x : α => x) := fun _ _ h => h

theorem seed_app_id_surjective (α : Type) : Function.Surjective (fun x : α => x) := fun y => ⟨y, rfl⟩

theorem seed_app_comp_injective {α β γ : Type} (g : β → γ) (f : α → β) (hg : Function.Injective g) (hf : Function.Injective f) : Function.Injective (g ∘ f) := hg.comp hf

theorem seed_app_monotone_id (α : Type) [Preorder α] : Monotone (fun x : α => x) := fun _ _ h => h

opaque seedOpaqueMysteryOp : Nat → Nat
theorem seed_opaque_mystery_refl (n : Nat) : seedOpaqueMysteryOp n = seedOpaqueMysteryOp n := rfl

theorem seed_opaque_quot_mk_eq (α : Type) (r : α → α → Prop) (a : α) : Quot.mk r a = Quot.mk r a := rfl

end Gloss.SeedFixtures
