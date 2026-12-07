from __future__ import annotations

import json
from pathlib import Path
import unittest
import yaml

from gloss.canonical_json import canonical_dumps, canonical_sha256
from gloss.schemas import validate_instance
from scripts.gcl_component_routing import validate as validate_routing

ROOT = Path(__file__).resolve().parents[1]


class GlossWP0FoundationsTest(unittest.TestCase):
    def test_canonical_json_determinism_and_key_order(self) -> None:
        a = {"b": 1, "a": [3, {"z": True, "m": "alpha"}]}
        b = {"a": [3, {"m": "alpha", "z": True}], "b": 1}
        self.assertEqual(canonical_dumps(a), canonical_dumps(b))
        self.assertEqual(canonical_sha256(a), canonical_sha256(b))

    def test_component_routing_owns_all_tests(self) -> None:
        summary = validate_routing(ROOT)
        self.assertEqual(summary["contract_id"], "GCL-CIR-001")
        self.assertGreaterEqual(summary["components"], 2)
        self.assertEqual(summary["legacy_tests"], 0)

    def test_wp0_seed_fixtures_exceed_minimum_and_cover_categories(self) -> None:
        fixture_paths = sorted((ROOT / "examples/fixtures").glob("*.json"))
        self.assertGreaterEqual(len(fixture_paths), 56)
        all_tags: set[str] = set()
        for fp in fixture_paths:
            payload = json.loads(fp.read_text(encoding="utf-8"))
            self.assertEqual(validate_instance(payload, "fixture"), [])
            all_tags.update(payload["tags"])
        required_categories = {
            "binders",
            "quantifier",
            "alternation",
            "implication",
            "conjunction",
            "disjunction",
            "negation",
            "equality",
            "relations",
            "typeclass",
            "coercion",
            "lambda",
            "let",
            "application",
            "opaque",
        }
        self.assertTrue(required_categories.issubset(all_tags), f"Missing tags: {required_categories - all_tags}")

    def test_required_adrs_and_work_packages_validate(self) -> None:
        adrs = sorted((ROOT / "governance/decisions").glob("ADR-*.json"))
        self.assertEqual(len(adrs), 8)
        for adr in adrs:
            data = json.loads(adr.read_text(encoding="utf-8"))
            self.assertEqual(validate_instance(data, "decision_record"), [])

        wps = sorted((ROOT / "governance/work_packages").glob("WP*.yaml"))
        self.assertEqual(len(wps), 13)
        for wp in wps:
            data = yaml.safe_load(wp.read_text(encoding="utf-8"))
            self.assertEqual(validate_instance(data, "work_package"), [])


if __name__ == "__main__":
    unittest.main()
