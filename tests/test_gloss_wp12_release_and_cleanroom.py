from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
import yaml

from gloss import SCHEMA_VERSION, SUPPORTED_LEAN_VERSION, SUPPORTED_MATHLIB_VERSION, __version__
from gloss.cli import run_cli
from gloss.config import EXIT_SUCCESS

ROOT = Path(__file__).resolve().parents[1]


class GlossWP12ReleaseAndCleanroomTest(unittest.TestCase):
    def test_cross_package_version_and_pin_consistency(self) -> None:
        version_txt = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
        self.assertEqual(version_txt, "1.0.0")
        self.assertEqual(__version__, "1.0.0")
        self.assertEqual(SCHEMA_VERSION, "1.0.0")
        self.assertEqual(SUPPORTED_LEAN_VERSION, "v4.32.0")
        self.assertEqual(SUPPORTED_MATHLIB_VERSION, "v4.32.0")

        vscode_pkg = json.loads((ROOT / "ui/vscode-gloss/package.json").read_text(encoding="utf-8"))
        self.assertEqual(vscode_pkg["version"], "1.0.0")

        sbom = json.loads((ROOT / "docs/SBOM.cdx.json").read_text(encoding="utf-8"))
        self.assertEqual(sbom["metadata"]["component"]["version"], "1.0.0")

        lean_compat_src = (ROOT / "scaffold/Gloss/Compat.lean").read_text(encoding="utf-8")
        self.assertIn('def packageVersion : String := "1.0.0"', lean_compat_src)
        self.assertIn('def schemaVersion : String := "1.0.0"', lean_compat_src)

    def test_all_13_work_packages_complete_and_staffing_reviews_compliant(self) -> None:
        wp_files = sorted((ROOT / "governance/work_packages").glob("WP*.yaml"))
        self.assertEqual(len(wp_files), 13)
        for wpath in wp_files:
            wdata = yaml.safe_load(wpath.read_text(encoding="utf-8"))
            self.assertEqual(wdata["status"], "complete", f"{wpath.name} is not marked complete")
            self.assertEqual(wdata["unresolved_obligations"], [], f"{wpath.name} has unresolved obligations")
            self.assertGreaterEqual(len(wdata["evidence"]), 1, f"{wpath.name} lacks evidence links")
            for ev_rel in wdata["evidence"]:
                self.assertTrue((ROOT / ev_rel).exists(), f"{wpath.name} cites missing evidence path {ev_rel}")

        rev_files = sorted((ROOT / "governance/reviews").glob("WP*.agent_review.yaml"))
        self.assertEqual(len(rev_files), 13)
        for rpath in rev_files:
            rdata = yaml.safe_load(rpath.read_text(encoding="utf-8"))
            self.assertEqual(rdata["status"], "approved", f"{rpath.name} is not approved")
            self.assertEqual(rdata["unresolved_obligations"], [], f"{rpath.name} has unresolved obligations")
            for entry in rdata["reviews"]:
                self.assertEqual(entry["decision"], "approved", f"Unapproved slot in {rpath.name}: {entry}")
                if entry["role"] in {"Adversary", "Referee"}:
                    self.assertIn(
                        "mode=non_authoring_read_only",
                        entry.get("notes", ""),
                        f"{rpath.name} {entry['role']} pass must declare mode=non_authoring_read_only per GCL-AGENT-STAFFING-001",
                    )

    def test_release_checklist_reports_and_manifest_sha256_integrity(self) -> None:
        for req_doc in (
            "RELEASE_REPORT.md",
            "docs/RESEARCH_REPORT.md",
            "docs/MIGRATION_GUIDE.md",
            "docs/COMPATIBILITY_REPORT.md",
            "docs/BENCHMARK_REPORT.md",
            "docs/ANNOTATION_GUIDE.md",
            "docs/DATASET_CARD.md",
            "docs/MODEL_CARD.md",
            "docs/SBOM.cdx.json",
            "MANIFEST.sha256",
        ):
            self.assertTrue((ROOT / req_doc).exists(), f"Missing release artifact {req_doc}")

        checklist = (ROOT / "governance/RELEASE_CHECKLIST.md").read_text(encoding="utf-8")
        self.assertNotIn("- [ ]", checklist, "Unchecked items remain in governance/RELEASE_CHECKLIST.md")

        # Verify every checksum recorded in MANIFEST.sha256 matches the exact disk bytes
        lines = [ln.strip() for ln in (ROOT / "MANIFEST.sha256").read_text(encoding="utf-8").splitlines() if ln.strip()]
        self.assertGreaterEqual(len(lines), 800)
        for ln in lines:
            expected_sha, rel_path = ln.split("  ", 1)
            target = ROOT / rel_path
            self.assertTrue(target.exists(), f"MANIFEST.sha256 references missing file {rel_path}")
            actual_sha = hashlib.sha256(target.read_bytes()).hexdigest()
            self.assertEqual(actual_sha, expected_sha, f"SHA-256 mismatch on {rel_path}")

    def test_cleanroom_end_to_end_offline_reproduction_pipeline(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gloss_cleanroom_") as tmp:
            tdir = Path(tmp)
            ir_out = tdir / "cleanroom.ir.json"
            rend_out = tdir / "cleanroom.rendering.json"
            rep_out = tdir / "cleanroom_report.md"

            # 1. Offline extract
            self.assertEqual(
                run_cli(
                    [
                        "--no-network",
                        "--cache-dir",
                        str(tdir / "cache"),
                        "extract",
                        "--module",
                        "Gloss.SeedFixtures",
                        "--declaration",
                        "Gloss.SeedFixtures.seed_tc_group_eq_inv",
                        "--output",
                        str(ir_out),
                    ],
                    stdout=io.StringIO(),
                    stderr=io.StringIO(),
                ),
                EXIT_SUCCESS,
            )

            # 2. Offline render
            self.assertEqual(
                run_cli(
                    [
                        "--no-network",
                        "--cache-dir",
                        str(tdir / "cache"),
                        "render",
                        "--input",
                        str(ir_out),
                        "--mode",
                        "canonical",
                        "--output",
                        str(rend_out),
                    ],
                    stdout=io.StringIO(),
                    stderr=io.StringIO(),
                ),
                EXIT_SUCCESS,
            )

            # 3. Offline validate both SemanticIR and RenderingArtifact
            self.assertEqual(
                run_cli(
                    ["--no-network", "validate", "--ir", str(ir_out), "--rendering", str(rend_out)],
                    stdout=io.StringIO(),
                    stderr=io.StringIO(),
                ),
                EXIT_SUCCESS,
            )

            # 4. Offline regenerate benchmark report from ExperimentManifest
            self.assertEqual(
                run_cli(
                    [
                        "--no-network",
                        "eval",
                        "--manifest-json",
                        str(ROOT / "examples/outputs/wp9_benchmark.manifest.json"),
                        "--report-output",
                        str(rep_out),
                    ],
                    stdout=io.StringIO(),
                    stderr=io.StringIO(),
                ),
                EXIT_SUCCESS,
            )
            self.assertEqual(
                rep_out.read_text(encoding="utf-8").strip(),
                (ROOT / "docs/BENCHMARK_REPORT.md").read_text(encoding="utf-8").strip(),
            )


if __name__ == "__main__":
    unittest.main()
