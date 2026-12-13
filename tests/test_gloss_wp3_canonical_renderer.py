from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from gloss.canonical_json import canonical_dumps
from gloss.lean_bridge import LeanExtractionError, extract_batch_cached, extract_source_lean, render_ir_lean
from gloss.normalize import normalize_ir
from gloss.render import render_ir
from gloss.schemas import validate_instance

ROOT = Path(__file__).resolve().parents[1]


class GlossWP3CanonicalRendererTest(unittest.TestCase):
    def test_505_declarations_render_total_with_995_plus_coverage_and_zero_critical_omissions(self) -> None:
        manifest = ROOT / "examples/manifests/wp2_505_fixture_declarations.txt"
        records = extract_batch_cached("Gloss.SeedFixtures,Gloss.WP2Fixtures", manifest, commit="cached")
        self.assertEqual(len(records), 505)

        l0_l1_exact_coverages: list[float] = []
        opaque_count = 0

        for ir in records:
            has_opaque = any(n["kind"] == "opaque_lean_expr" for n in ir["nodes"])
            art_can = render_ir(ir, mode="canonical")
            art_spk = render_ir(ir, mode="spoken", speech_verbosity="standard")

            self.assertEqual(validate_instance(art_can, "rendering"), [])
            self.assertEqual(validate_instance(art_spk, "rendering"), [])
            self.assertIsNotNone(art_spk["speech"])
            self.assertTrue(art_spk["speech"]["ssml"].startswith('<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis"'))
            self.assertTrue(art_spk["speech"]["ssml"].endswith("</speak>"))

            # Determinism check
            self.assertEqual(canonical_dumps(art_can), canonical_dumps(render_ir(ir, mode="canonical")))

            decl_name = ir["declaration"]["name"]
            is_l0_l1 = any(tag in decl_name for tag in ("seed_", "wp2_l0_", "wp2_l1_")) and not has_opaque

            if has_opaque:
                opaque_count += 1
                self.assertEqual(art_can["faithfulness_status"], "partial")
                self.assertGreaterEqual(len(art_can["loss"]["unrendered"]), 1)
                self.assertTrue(any(w["code"] == "W310_OPAQUE_NODE_UNRENDERED" for w in art_can["warnings"]))
            else:
                # Zero unreported critical or material omissions across all non-opaque declarations!
                self.assertEqual(art_can["loss"]["unrendered"], [], f"Unexpected unrendered node in {decl_name}")
                self.assertEqual(art_can["faithfulness_status"], "exact_structural")
                self.assertEqual(art_can["loss"]["exact_coverage"], 1.0)
                if is_l0_l1:
                    l0_l1_exact_coverages.append(art_can["loss"]["exact_coverage"])

        self.assertGreaterEqual(opaque_count, 5)
        self.assertGreaterEqual(len(l0_l1_exact_coverages), 300)
        mean_l0_l1_cov = sum(l0_l1_exact_coverages) / len(l0_l1_exact_coverages)
        self.assertGreaterEqual(mean_l0_l1_cov, 0.995)

    def test_normative_docs05_group_inverse_golden_example_and_lean_cli_render(self) -> None:
        ir = json.loads((ROOT / "examples/outputs/seed_tc_group_eq_inv.ir.json").read_text(encoding="utf-8"))
        art = render_ir(ir, mode="canonical")
        self.assertEqual(
            art["text"],
            "Let alpha be a type equipped with a group structure. "
            "Let x and y be elements of alpha. "
            "Assume that x times y equals 1. "
            "Then x equals the inverse of y.",
        )
        self.assertEqual(len(art["clauses"]), 4)
        self.assertEqual(art["faithfulness_status"], "exact_structural")
        self.assertEqual(art["loss"]["exact_coverage"], 1.0)

        # Spoken mode disambiguates multiplication vs inverse and builds SSML across all 4 verbosity tiers
        for tier in ("compact", "standard", "expanded", "debug"):
            spk = render_ir(ir, mode="spoken", speech_verbosity=tier)
            self.assertIn("multiplied by", spk["text"])
            self.assertIn("the multiplicative inverse of y", spk["text"])
            self.assertEqual(spk["speech"]["verbosity"], tier)

        # Native Lean CLI `lake exe gloss render` produces valid RenderingArtifact offline
        lean_art = render_ir_lean(ROOT / "examples/outputs/seed_tc_group_eq_inv.ir.json", mode="canonical", fmt="json")
        assert isinstance(lean_art, dict)
        self.assertEqual(validate_instance(lean_art, "rendering"), [])
        self.assertEqual(lean_art["faithfulness_status"], "exact_structural")
        self.assertEqual(lean_art["loss"]["exact_coverage"], 1.0)

        lean_spk = render_ir_lean(ROOT / "examples/outputs/seed_tc_group_eq_inv.ir.json", mode="spoken", fmt="json")
        assert isinstance(lean_spk, dict)
        self.assertIsNotNone(lean_spk["speech"])

    def test_adversarial_scope_grouping_case_collision_and_mode_contracts(self) -> None:
        manifest = ROOT / "examples/manifests/wp2_505_fixture_declarations.txt"
        by_name = {
            r["declaration"]["name"]: r
            for r in extract_batch_cached("Gloss.SeedFixtures,Gloss.WP2Fixtures", manifest, commit="cached")
        }

        # 1. Mixed connective grouping: `P ∧ (Q ∨ R) → (P ∧ Q) ∨ (P ∧ R)`
        distrib_art = render_ir(by_name["Gloss.SeedFixtures.seed_conn_and_or_distrib"], mode="canonical")
        self.assertIn("either Q or R", distrib_art["text"])
        self.assertIn("both P and Q", distrib_art["text"])

        # 2. Left-nested implication grouping: `(P → Q) → R`
        nested_imp_art = render_ir(by_name["Gloss.SeedFixtures.seed_imp_nested_left"], mode="canonical")
        self.assertIn("if (if P, then Q), then R", nested_imp_art["text"])

        # 3. Quantifier alternation scope punctuation: `∀ ε, ∃ δ, ∀ x`
        alt_art = render_ir(by_name["Gloss.SeedFixtures.seed_quant_nested_three"], mode="canonical")
        self.assertIn("there exists a delta of type Nat such that, for every x of type Nat", alt_art["text"])

        # 4. Mathematical mode compresses benign embedding coercions with explicit LossEntry
        coe_norm = normalize_ir(by_name["Gloss.SeedFixtures.seed_coe_nat_cast_add"], "mathematical_standard")
        math_art = render_ir(coe_norm, mode="mathematical")
        self.assertGreaterEqual(len(math_art["loss"]["compressed"]), 1)
        self.assertEqual(math_art["faithfulness_status"], "equivalent_conventional")
        self.assertEqual(math_art["loss"]["effective_coverage"], 1.0)
        self.assertLess(math_art["loss"]["exact_coverage"], 1.0)

        # 5. Summary mode elides hypotheses into `loss.elided` -> `loss_accounted`
        sum_art = render_ir(by_name["Gloss.SeedFixtures.seed_tc_group_eq_inv"], mode="summary")
        self.assertEqual(sum_art["faithfulness_status"], "loss_accounted")
        self.assertGreaterEqual(len(sum_art["loss"]["elided"]), 1)

        # 6. Pedagogical mode explanatory `definition_expansion` clauses never inflate formal coverage
        ped_art = render_ir(by_name["Gloss.SeedFixtures.seed_app_id_injective"], mode="pedagogical")
        exp_clauses = [c for c in ped_art["clauses"] if c["kind"] == "definition_expansion"]
        self.assertGreaterEqual(len(exp_clauses), 1)
        self.assertEqual(exp_clauses[0]["node_ids"], [])

        # 7. Spoken case-collision disambiguation (`p` vs `P`) & disallow-partial exit code 5
        src = "theorem case_collide (P : Nat → Prop) (p : Nat) (h : P p) : P p := h\n"
        with tempfile.TemporaryDirectory() as tmp:
            lf = Path(tmp) / "CaseCollide.lean"
            lf.write_text(src, encoding="utf-8")
            cc_ir = extract_source_lean(lf, "case_collide", commit="wp3-test")
            cc_spk = render_ir(cc_ir, mode="spoken")
            self.assertIn("capital P", cc_spk["text"])
            self.assertIn("lowercase p", cc_spk["text"])

            # Check exit code 5 when `--disallow-partial` is passed on an opaque IR
            op_ir = by_name["Gloss.SeedFixtures.seed_opaque_mystery_refl"]
            op_path = Path(tmp) / "opaque.ir.json"
            op_path.write_text(canonical_dumps(op_ir, pretty=True), encoding="utf-8")
            with self.assertRaises(LeanExtractionError) as ctx:
                render_ir_lean(op_path, mode="canonical", disallow_partial=True)
            self.assertEqual(ctx.exception.exit_code, 5)


if __name__ == "__main__":
    unittest.main()
