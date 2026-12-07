-- WP5 Curated Multi-Tactic Proof-State Narration Benchmark (18 Tactic Families)
namespace GlossProofBenchmark

-- 1. intro & exact
theorem bench_01_intro_exact (P Q : Prop) : P → Q → P := by
  intro hp
  intro _hq
  exact hp

-- 2. constructor & exact
theorem bench_02_constructor (P Q : Prop) (hp : P) (hq : Q) : P ∧ Q := by
  constructor
  exact hp
  exact hq

-- 3. left & right disjunction selection
theorem bench_03_left_disj (P Q : Prop) (hp : P) : P ∨ Q := by
  left
  exact hp

theorem bench_04_right_disj (P Q : Prop) (hq : Q) : P ∨ Q := by
  right
  exact hq

-- 4. apply backward chaining
theorem bench_05_apply_chain (P Q R : Prop) (hpq : P → Q) (hqr : Q → R) (hp : P) : R := by
  apply hqr
  apply hpq
  exact hp

-- 5. refine with subgoals
theorem bench_06_refine_pair (P Q : Prop) (hp : P) (hq : Q) : P ∧ Q := by
  refine ⟨?_, ?_⟩
  exact hp
  exact hq

-- 6. exists / witness instantiation
theorem bench_07_exists_witness (n : Nat) : ∃ k : Nat, k = n := by
  exists n

-- 7. rw / equational rewriting & rfl
theorem bench_08_rw_symm_trans (α : Type) (a b c : α) (h1 : a = b) (h2 : b = c) : a = c := by
  rw [h1]
  rw [h2]

-- 8. simp equational simplification
theorem bench_09_simp_arith (n : Nat) : n + 0 + 0 = n := by
  simp

-- 9. subst variable elimination
theorem bench_10_subst_eq (a b : Nat) (P : Nat → Prop) (hab : a = b) (ha : P a) : P b := by
  subst hab
  exact ha

-- 10. cases on disjunction & Bool
theorem bench_11_cases_or (P Q : Prop) (h : P ∨ Q) : Q ∨ P := by
  cases h with
  | inl hp =>
    right
    exact hp
  | inr hq =>
    left
    exact hq

-- 11. induction on Nat
theorem bench_12_induction_nat (n : Nat) : 0 + n = n := by
  induction n with
  | zero =>
    rfl
  | succ k ih =>
    rw [Nat.add_succ]
    rw [ih]

-- 12. have intermediate claim
theorem bench_13_have_lemma (P Q R : Prop) (hp : P) (hpq : P → Q) (hqr : Q → R) : R := by
  have hq : Q := hpq hp
  exact hqr hq

-- 13. suffices reduction
theorem bench_14_suffices (P Q : Prop) (hp : P) (hpq : P → Q) : Q := by
  suffices h : Q from h
  exact hpq hp

-- 14. show / change definitional restatement
theorem bench_15_show_change (n : Nat) : (fun x : Nat => x) n = n := by
  change n = n
  rfl

-- 15. unfold definition & rfl
def doubleNat (n : Nat) : Nat := n + n

theorem bench_16_unfold_def (n : Nat) : doubleNat n = n + n := by
  unfold doubleNat
  rfl

-- 16. omega linear arithmetic solver
theorem bench_17_omega_linear (a b : Nat) (h : a < b) : a + 1 ≤ b := by
  omega

-- 17. decide finite decision procedure
theorem bench_18_decide_ground : 3 + 4 = 7 ∧ 2 < 5 := by
  decide

end GlossProofBenchmark
