from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from gloss.backtranslate import (
    ir_to_lean_expr,
    run_backtranslation_cycle,
    verify_semantic_cycle_batch,
)
from gloss.canonical_json import canonical_dumps
from gloss.eval import generate_report_from_manifest, run_benchmark_suite
from gloss.lean_bridge import extract_batch_cached
from gloss.mutations import MUTATION_FAMILIES, generate_mutations
from gloss.schemas import validate_instance
from gloss.trace import trace_lean_file

ROOT = Path(__file__).resolve().parents[1]


class GlossWP8WP9BacktranslationAndEvalTest(unittest.TestCase):
    def test_wp8_live_semantic_backtranslation_cycle_and_compile_only_vs_structural_mutations(self) -> None:
        manifest = ROOT / "examples/manifests/wp2_505_fixture_declarations.txt"
        by_name = {
            r["declaration"]["name"]: r
            for r in extract_batch_cached("Gloss.SeedFixtures,Gloss.WP2Fixtures", manifest, commit="cached")
        }

        # 1. Full `P -> IR(P) -> Canonical English E -> Lean Q -> IR(Q)` cycles verified at Levels 3-5 by Lean v4.32.0!
        cycle_targets = [
            "Gloss.SeedFixtures.seed_tc_group_eq_inv",
            "Gloss.SeedFixtures.seed_imp_transitivity",
            "Gloss.SeedFixtures.seed_conn_and_comm",
            "Gloss.SeedFixtures.seed_neg_de_morgan_or",
            "Gloss.SeedFixtures.seed_rel_nat_lt_le",
            "Gloss.SeedFixtures.seed_quant_forall_and",
        ]
        for decl in cycle_targets:
            res = run_backtranslation_cycle(by_name[decl], item_id=decl)
            self.assertTrue(
                res["semantically_verified"],
                f"Backtranslation failed semantic verification on {decl}: {res}",
            )
            self.assertGreaterEqual(res["strongest_level"], 3)

        # 2. Prove on live Lean v4.32.0 that compile-only filtering (Level 2) FALSELY ACCEPTS semantic mutations,
        # while GLOSS structural + kernel verification (Levels 3-5) REJECTS 100% of them!
        mutation_probe_decls = [
            "Gloss.SeedFixtures.seed_imp_transitivity",       # drop_hypothesis, reverse_implication
            "Gloss.SeedFixtures.seed_rel_nat_lt_le",          # weaken_or_strengthen_relation, reverse_relation, change_domain
            "Gloss.SeedFixtures.seed_quant_nested_three",     # swap_forall_exists, confuse_pointwise_uniform, move_binder_scope
            "Gloss.SeedFixtures.seed_neg_de_morgan_or",       # drop_negation, change_eq_to_iff_or_equiv
        ]
        batch_probes = []
        for decl in mutation_probe_decls:
            base_ir = by_name[decl]
            for mut in generate_mutations(base_ir):
                q_mut = ir_to_lean_expr(mut["mutated_ir"])
                batch_probes.append(
                    {
                        "item_id": mut["mutation_id"],
                        "ir_p": base_ir,
                        "english": f"mutated({mut['mutation_class']})",
                        "candidate_lean_q": q_mut,
                    }
                )

        verified_mutations = verify_semantic_cycle_batch(batch_probes)
        self.assertGreaterEqual(len(verified_mutations), 8)

        compile_only_false_accepts = sum(1 for r in verified_mutations if r["compile_only_accepted"])
        semantic_false_accepts = sum(1 for r in verified_mutations if r["semantically_verified"])

        # Crucial scientific result (`docs/08`, `docs/13` WP8):
        # Multiple semantic mutations STILL compile cleanly in Lean (`Level 2`), so compile-only filtering fails;
        # Structural + kernel checking (`Level >= 3`) achieves 0 false accepts!
        self.assertGreaterEqual(compile_only_false_accepts, 5)
        self.assertEqual(semantic_false_accepts, 0)

    def test_wp9_l0_l7_benchmark_harness_release_gates_and_manifest_report(self) -> None:
        manifest_path = ROOT / "examples/manifests/wp2_505_fixture_declarations.txt"
        irs = extract_batch_cached("Gloss.SeedFixtures,Gloss.WP2Fixtures", manifest_path, commit="cached")
        proof_trace = trace_lean_file(ROOT / "examples/lean/ProofTraceBenchmark.lean", declaration="GlossProofBenchmark")

        exp_manifest, results = run_benchmark_suite(irs, proof_trace, git_commit="7f09f3a82980", seed=20260716)
        self.assertEqual(validate_instance(exp_manifest, "experiment_manifest"), [])
        self.assertEqual(exp_manifest["status"], "success")
        self.assertTrue(results["release_gates"]["all_release_gates_passed"], f"Gates failed: {results['release_gates']}")

        # Verify all 12 mutation families were generated and rejected at 100%
        for mc in MUTATION_FAMILIES:
            self.assertGreaterEqual(results["mutation_breakdown"][mc]["count"], 1, f"Mutation class {mc} had 0 cases")
            self.assertEqual(results["mutation_breakdown"][mc]["rejection_rate"], 1.0)

        # Verify generated report matches schema & committed benchmark report structure without mutating tracked files during tests
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            tmp_man = tdir / "wp9_benchmark.manifest.json"
            tmp_rep = tdir / "BENCHMARK_REPORT.md"
            tmp_man.write_bytes(canonical_dumps(exp_manifest, pretty=True).encode("utf-8"))
            report_md = generate_report_from_manifest(exp_manifest)
            tmp_rep.write_bytes(report_md.encode("utf-8"))
            self.assertIn("Canonical Critical-Node Recall", report_md)
            self.assertIn("PASS", report_md)

        committed_man = json.loads((ROOT / "examples/outputs/wp9_benchmark.manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(validate_instance(committed_man, "experiment_manifest"), [])
        self.assertEqual(committed_man["status"], "success")


if __name__ == "__main__":
    unittest.main()
