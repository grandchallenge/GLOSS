from __future__ import annotations

import copy
import json
from pathlib import Path
import tempfile
import unittest

from gloss.canonical_json import canonical_dumps
from gloss.ir import (
    SchemaMigrationError,
    are_irs_alpha_isomorphic,
    assert_ir_invariants,
    can_reorder_binders,
    migrate_semantic_ir,
)
from gloss.lean_bridge import extract_batch_lean, extract_declaration_lean, extract_source_lean
from gloss.normalize import normalize_ir
from gloss.schemas import validate_instance

ROOT = Path(__file__).resolve().parents[1]


class GlossWP2SemanticIRTest(unittest.TestCase):
    def test_506_fixtures_present_and_505_extracted_irs_satisfy_invariants_and_idempotence(self) -> None:
        fixture_files = sorted((ROOT / "examples/fixtures").rglob("*.json"))
        self.assertGreaterEqual(len(fixture_files), 506)

        manifest = ROOT / "examples/manifests/wp2_505_fixture_declarations.txt"
        with tempfile.TemporaryDirectory() as tmp:
            out_jsonl = Path(tmp) / "wp2_505.jsonl"
            records = extract_batch_lean(
                "Gloss.SeedFixtures,Gloss.WP2Fixtures",
                manifest,
                out_jsonl,
                profile="surface_preserving",
                commit="wp2-test",
                timeout_sec=240.0,
            )
            self.assertEqual(len(records), 505)

            # Check graph invariants & 4-profile idempotence across ALL 505 extracted IRs (2,020 profile runs!)
            profiles = ("surface_preserving", "logical_core", "mathematical_standard", "backtranslation_strict")
            saw_ne_rewrite = False
            saw_ge_rewrite = False
            saw_gt_rewrite = False
            saw_imp_false_rewrite = False
            saw_coe_tag = False

            for ir in records:
                assert_ir_invariants(ir)
                # Serialization round-trip stability
                roundtrip = json.loads(canonical_dumps(ir))
                self.assertEqual(canonical_dumps(ir), canonical_dumps(roundtrip))

                for prof in profiles:
                    n1 = normalize_ir(ir, prof)
                    n2 = normalize_ir(n1, prof)
                    # Strict idempotence!
                    self.assertEqual(canonical_dumps(n1), canonical_dumps(n2))
                    for ev in n1["normalization"]:
                        rid = ev["rule_id"]
                        if rid == "norm.ne_to_not_eq":
                            saw_ne_rewrite = True
                        elif rid == "norm.ge_to_le":
                            saw_ge_rewrite = True
                        elif rid == "norm.gt_to_lt":
                            saw_gt_rewrite = True
                        elif rid == "norm.imp_false_to_not":
                            saw_imp_false_rewrite = True
                        elif rid == "norm.tag_compressible_coercion":
                            saw_coe_tag = True

            self.assertTrue(saw_ne_rewrite)
            self.assertTrue(saw_ge_rewrite)
            self.assertTrue(saw_gt_rewrite)
            self.assertTrue(saw_imp_false_rewrite)
            self.assertTrue(saw_coe_tag)

    def test_lean_python_normalizer_parity(self) -> None:
        targets = [
            "Gloss.SeedFixtures.seed_rel_ne_symm",
            "Gloss.WP2Fixtures.wp2_l1_ord_001_nat_ge_refl",
            "Gloss.WP2Fixtures.wp2_l1_ord_003_nat_gt_zero_succ",
            "Gloss.SeedFixtures.seed_coe_nat_cast_add",
        ]
        for decl in targets:
            raw_ir = extract_declaration_lean(
                "Gloss.SeedFixtures,Gloss.WP2Fixtures",
                decl,
                profile="surface_preserving",
                commit="parity",
            )
            for prof in ("logical_core", "mathematical_standard", "backtranslation_strict"):
                lean_norm = extract_declaration_lean(
                    "Gloss.SeedFixtures,Gloss.WP2Fixtures",
                    decl,
                    profile=prof,
                    commit="parity",
                )
                py_norm = normalize_ir(raw_ir, prof)
                self.assertEqual(canonical_dumps(lean_norm), canonical_dumps(py_norm), f"Parity mismatch on {decl} / {prof}")

    def test_alpha_isomorphism_and_binder_reordering_constraints(self) -> None:
        src1 = "theorem t_alpha (α : Type) (R : α → α → Prop) : ∀ u : α, ∃ v : α, R u v → R u v := fun u => ⟨u, id⟩\n"
        src2 = "theorem t_alpha (β : Type) (S : β → β → Prop) : ∀ x : β, ∃ y : β, S x y → S x y := fun x => ⟨x, id⟩\n"
        src_diff = "theorem t_alpha (α : Type) (R : α → α → Prop) : ∃ v : α, ∀ u : α, R u v → R u v := sorry\n"
        with tempfile.TemporaryDirectory() as tmp:
            f1 = Path(tmp) / "A1.lean"
            f2 = Path(tmp) / "A2.lean"
            f3 = Path(tmp) / "A3.lean"
            f1.write_text(src1, encoding="utf-8")
            f2.write_text(src2, encoding="utf-8")
            f3.write_text(src_diff, encoding="utf-8")

            ir1 = extract_source_lean(f1, "t_alpha", commit="alpha")
            ir2 = extract_source_lean(f2, "t_alpha", commit="alpha")
            ir3 = extract_source_lean(f3, "t_alpha", commit="alpha")

            self.assertTrue(are_irs_alpha_isomorphic(ir1, ir2))
            self.assertFalse(are_irs_alpha_isomorphic(ir1, ir3))

            # Binder reorder check: `R : α → α → Prop` depends on `α`, and `∃ v` cannot swap across `∀ u`!
            bids = [b["id"] for b in ir1["binders"]]
            self.assertEqual(len(bids), 4)  # α, R, u, v
            ok_same, _ = can_reorder_binders(ir1, bids)
            self.assertTrue(ok_same)

            # Swapping R before α violates dependency!
            ok_dep, reason_dep = can_reorder_binders(ir1, [bids[1], bids[0], bids[2], bids[3]])
            self.assertFalse(ok_dep)
            self.assertIn("dependency violation", reason_dep)

            # Swapping existential v before universal u violates quantifier polarity boundary!
            ok_pol, reason_pol = can_reorder_binders(ir1, [bids[0], bids[1], bids[3], bids[2]])
            self.assertFalse(ok_pol)
            self.assertIn("quantifier/implication boundary", reason_pol)

    def test_schema_migration_harness(self) -> None:
        sample = json.loads((ROOT / "examples/outputs/seed_tc_group_eq_inv.ir.json").read_text(encoding="utf-8"))
        patch_copy = copy.deepcopy(sample)
        patch_copy["schema_version"] = "1.2.4"
        migrated = migrate_semantic_ir(patch_copy, target_version="1.0.0")
        self.assertEqual(migrated["schema_version"], "1.0.0")
        self.assertEqual(validate_instance(migrated, "semantic_ir"), [])

        bad_major = copy.deepcopy(sample)
        bad_major["schema_version"] = "2.0.0"
        with self.assertRaises(SchemaMigrationError) as ctx:
            migrate_semantic_ir(bad_major)
        self.assertEqual(ctx.exception.exit_code, 7)


if __name__ == "__main__":
    unittest.main()
