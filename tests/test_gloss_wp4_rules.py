from __future__ import annotations

import copy
from pathlib import Path
import unittest

from gloss.lean_bridge import extract_batch_cached
from gloss.render import render_ir
from gloss.rules import (
    RuleCollisionError,
    RuleLintError,
    RulePromotionError,
    RuleRegistry,
    mine_construct_candidates,
    promote_candidate_rule,
)
from gloss.schemas import validate_instance

ROOT = Path(__file__).resolve().parents[1]


class GlossWP4RuleRegistryTest(unittest.TestCase):
    def test_105_governed_rules_load_validate_and_pass_collision_scan(self) -> None:
        reg = RuleRegistry.load_directory()
        self.assertGreaterEqual(len(reg.active_rules), 105)
        self.assertTrue(reg.registry_hash.startswith("sha256:"))
        for rule in reg.all_rules:
            self.assertEqual(validate_instance(rule, "rule"), [])

    def test_registry_improves_concision_without_reducing_critical_coverage(self) -> None:
        reg = RuleRegistry.load_directory()
        manifest = ROOT / "examples/manifests/wp2_505_fixture_declarations.txt"
        records = extract_batch_cached("Gloss.SeedFixtures,Gloss.WP2Fixtures", manifest, commit="cached")

        # Filter L2 construct declarations (`wp2_l2_fn_*`, `seed_app_*`)
        construct_irs = [
            ir
            for ir in records
            if "wp2_l2_fn_" in ir["declaration"]["name"] or "seed_app_" in ir["declaration"]["name"]
        ]
        self.assertGreaterEqual(len(construct_irs), 45)

        total_tokens_without_reg = 0
        total_tokens_with_reg = 0
        matched_decls = 0

        for ir in construct_irs:
            base_art = render_ir(ir, mode="mathematical", rule_registry=None)
            reg_art = render_ir(ir, mode="mathematical", rule_registry=reg)

            self.assertEqual(validate_instance(reg_art, "rendering"), [])
            # Zero loss in effective/critical coverage!
            self.assertEqual(reg_art["loss"]["unrendered"], [])
            self.assertEqual(reg_art["loss"]["effective_coverage"], 1.0)

            base_toks = len(base_art["text"].split())
            reg_toks = len(reg_art["text"].split())
            total_tokens_without_reg += base_toks
            total_tokens_with_reg += reg_toks
            if base_art["text"] != reg_art["text"]:
                matched_decls += 1

        self.assertGreaterEqual(matched_decls, 30)
        # Concision improves (`total_tokens_with_reg < total_tokens_without_reg`)!
        self.assertLess(total_tokens_with_reg, total_tokens_without_reg)

    def test_collision_detection_lint_and_governed_promotion_workflow(self) -> None:
        reg = RuleRegistry.load_directory()
        sample = copy.deepcopy(reg.active_rules[0])

        # 1. Duplicate head + kind + arity + specificity -> RuleCollisionError
        colliding = copy.deepcopy(sample)
        colliding["rule_id"] = "collision.test.duplicate_head"
        with self.assertRaises(RuleCollisionError):
            RuleRegistry([*reg.active_rules, colliding])

        # 2. Stricter type_constraint overrides generic construct ONLY when type constraint matches (never across unrelated types!)
        inj_rule = next(r for r in reg.active_rules if r["match"]["head"] == "Function.Injective")
        stricter = copy.deepcopy(inj_rule)
        stricter["rule_id"] = "specialized.nat.injective"
        stricter["match"]["type_constraints"] = ["Nat -> Nat"]
        stricter["renderings"]["mathematical"] = "{f} is a Nat-to-Nat injection"
        reg_with_override = RuleRegistry([*reg.active_rules, stricter])
        self.assertEqual(len(reg_with_override.active_rules), len(reg.active_rules) + 1)

        # Fail-closed without type context: constrained rule must NOT match a bare node without IR type context
        bare_inj_node = {"id": "n_test", "kind": "application", "head_symbol": "Function.Injective", "children": ["n_f"]}
        matched_bare = reg_with_override.match_rule(bare_inj_node)
        self.assertIsNotNone(matched_bare)
        self.assertNotEqual(matched_bare["rule_id"], "specialized.nat.injective")

        # Missing Adversary review in approved rule fails static lint_rule
        no_adv = copy.deepcopy(sample)
        no_adv["rule_id"] = "missing.adversary.review"
        no_adv["review"] = ["Formalist", "Grammarian", "Verifier", "Steward"]
        with self.assertRaises(RuleLintError):
            RuleRegistry([no_adv])

        # 3. Deprecated rule without replacement_rule_id fails lint
        bad_dep = copy.deepcopy(sample)
        bad_dep["rule_id"] = "deprecated.no.tombstone"
        bad_dep["status"] = "deprecated"
        bad_dep["replacement_rule_id"] = None
        with self.assertRaises(RuleLintError):
            RuleRegistry([bad_dep])

        # 4. Governed promotion: model proposer cannot self-promote; Steward with full Council succeeds
        candidate = {
            "rule_id": "mined.list.filter_pred",
            "version": "1.0.0",
            "status": "candidate",
            "class": "construct",
            "match": {
                "head": "List.filter",
                "node_kind": "application",
                "type_constraints": [],
                "slots": ["pred", "xs"],
                "preconditions": [],
            },
            "renderings": {
                "canonical": "the elements of {xs} satisfying boolean filter {pred}",
                "spoken": "filter {xs} by {pred}",
                "mathematical": "filter({pred}, {xs})",
            },
            "loss_policy": {
                "classification": "exact",
                "covered_slots": ["pred", "xs"],
                "compressed_slots": [],
                "elided_slots": [],
            },
            "fixtures": {"positive": ["filter_pos"], "negative": ["map_neg"]},
            "provenance": {"proposer": "anti-unification-miner", "evidence": ["wp2-corpus"], "corpus_build": "v1"},
            "compatibility": {"lean_min": "v4.32.0", "lean_max": "v4.33.x"},
            "review": [],
            "replacement_rule_id": None,
        }
        with self.assertRaises(RulePromotionError):
            promote_candidate_rule(
                candidate,
                reg,
                council_reviews=["Formalist", "Grammarian"],
                approver_role="anti-unification-miner",
            )

        promoted = promote_candidate_rule(
            candidate,
            reg,
            council_reviews=["Formalist", "Grammarian", "Adversary", "Verifier"],
            approver_role="Steward",
        )
        self.assertEqual(promoted["status"], "approved")

    def test_structural_anti_unification_candidate_mining(self) -> None:
        reg = RuleRegistry.load_directory()
        manifest = ROOT / "examples/manifests/wp2_505_fixture_declarations.txt"
        records = extract_batch_cached("Gloss.SeedFixtures,Gloss.WP2Fixtures", manifest, commit="cached")
        candidates = mine_construct_candidates(records, existing_registry=reg, min_support=3)
        self.assertGreaterEqual(len(candidates), 10)
        heads = {c["head"] for c in candidates}
        self.assertIn("Function.Injective", heads)
        self.assertIn("Monotone", heads)


if __name__ == "__main__":
    unittest.main()
