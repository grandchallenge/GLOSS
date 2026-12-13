from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

from gloss.lean_bridge import (
    LeanExtractionError,
    extract_batch_lean,
    extract_declaration_lean,
    extract_source_lean,
    run_gloss_lean,
)
from gloss.schemas import validate_instance

ROOT = Path(__file__).resolve().parents[1]


class GlossWP1ExtractionTest(unittest.TestCase):
    def test_batch_110_declarations_dual_process_determinism_and_schema(self) -> None:
        manifest = ROOT / "examples/manifests/wp1_110_declarations.txt"
        with tempfile.TemporaryDirectory() as tmp:
            out1 = Path(tmp) / "run1.jsonl"
            out2 = Path(tmp) / "run2.jsonl"
            recs1 = extract_batch_lean("Gloss.SeedFixtures", manifest, out1, commit="wp1-test")
            recs2 = extract_batch_lean("Gloss.SeedFixtures", manifest, out2, commit="wp1-test")
            self.assertEqual(len(recs1), 110)
            self.assertEqual(len(recs2), 110)
            # Byte-identical determinism across two clean OS invocations
            self.assertEqual(out1.read_bytes(), out2.read_bytes())

            # Verify opaque fallback on opaque seed fixtures
            by_name = {r["declaration"]["name"]: r for r in recs1}
            opaque_ir = by_name["Gloss.SeedFixtures.seed_opaque_mystery_refl"]
            opaque_kinds = {n["kind"] for n in opaque_ir["nodes"]}
            self.assertIn("opaque_lean_expr", opaque_kinds)

            quot_ir = by_name["Gloss.SeedFixtures.seed_opaque_quot_mk_eq"]
            self.assertIn("opaque_lean_expr", {n["kind"] for n in quot_ir["nodes"]})

            # Verify Membership.mem argument order: `x ∈ [a]` has element `x` BEFORE collection `[a]`
            mem_ir = by_name["Gloss.SeedFixtures.seed_rel_list_mem"]
            mem_nodes = [n for n in mem_ir["nodes"] if n["kind"] == "membership"]
            self.assertEqual(len(mem_nodes), 1)
            node_by_id = {n["id"]: n for n in mem_ir["nodes"]}
            elem_node = node_by_id[mem_nodes[0]["children"][0]]
            coll_node = node_by_id[mem_nodes[0]["children"][1]]
            self.assertEqual(elem_node["kind"], "variable")
            self.assertEqual(elem_node["payload"]["display_name"], "x")
            self.assertIn(coll_node["kind"], {"constructor", "application"})

    def test_source_infotree_extraction_aligns_byte_spans_and_matches_alpha_invariance(self) -> None:
        src_x = "theorem alpha_test (α : Type) (P : α → Prop) : ∀ x : α, P x → P x := fun x hx => hx\n"
        src_y = "theorem alpha_test (α : Type) (P : α → Prop) :   ∀ y : α,   P y → P y := fun y hy => hy\n"
        with tempfile.TemporaryDirectory() as tmp:
            fx = Path(tmp) / "AlphaX.lean"
            fy = Path(tmp) / "AlphaY.lean"
            fx.write_text(src_x, encoding="utf-8")
            fy.write_text(src_y, encoding="utf-8")

            ir_x = extract_source_lean(fx, "alpha_test", commit="wp1-test")
            ir_y = extract_source_lean(fy, "alpha_test", commit="wp1-test")
            self.assertEqual(validate_instance(ir_x, "semantic_ir"), [])
            self.assertEqual(validate_instance(ir_y, "semantic_ir"), [])

            # InfoTree path records exact byte spans
            exact_spans = [s for s in ir_x["spans"] if s["provenance"] == "original" and s["start_byte"] is not None]
            self.assertGreaterEqual(len(exact_spans), 1)

            # Node IDs are invariant under alpha-renaming (`x` -> `y`) and whitespace changes!
            ids_x = [n["id"] for n in ir_x["nodes"]]
            ids_y = [n["id"] for n in ir_y["nodes"]]
            self.assertEqual(ids_x, ids_y)

    def test_error_codes_and_exit_statuses(self) -> None:
        # Invalid CLI flag -> exit code 2
        bad_cli = run_gloss_lean(["extract", "--unknown-flag"])
        self.assertEqual(bad_cli.returncode, 2)

        # Missing declaration -> exit code 3 with E100
        with self.assertRaises(LeanExtractionError) as ctx:
            extract_declaration_lean("Gloss.SeedFixtures", "Gloss.SeedFixtures.does_not_exist")
        self.assertEqual(ctx.exception.exit_code, 3)
        self.assertIn("E100_DECLARATION_NOT_FOUND", ctx.exception.stderr)


if __name__ == "__main__":
    unittest.main()
