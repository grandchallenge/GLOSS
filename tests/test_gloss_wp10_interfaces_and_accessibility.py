from __future__ import annotations

import copy
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from gloss import SCHEMA_VERSION
from gloss.api import SUPPORTED_OPERATIONS, handle_api_request
from gloss.canonical_json import canonical_dumps
from gloss.cli import run_cli
from gloss.config import (
    EXIT_COMPATIBILITY_MISMATCH,
    EXIT_DISALLOWED_PARTIAL,
    EXIT_EQUIVALENCE_FAILURE,
    EXIT_INTERNAL_ERROR,
    EXIT_INVALID_CONFIG,
    EXIT_LEAN_FAILURE,
    EXIT_SCHEMA_FAILURE,
    EXIT_SUCCESS,
    resolve_config,
)
from gloss.lean_bridge import SCAFFOLD_DIR, _get_cached_lake_env, extract_batch_cached
from gloss.render import render_ir

ROOT = Path(__file__).resolve().parents[1]


class GlossWP10InterfacesAndAccessibilityTest(unittest.TestCase):
    def test_config_precedence_cli_over_project_toml_over_user_over_defaults(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            user_cfg = tdir / "user.toml"
            user_cfg.write_text('mode = "summary"\nspeech_verbosity = "compact"\n', encoding="utf-8")
            proj_dir = tdir / "proj"
            proj_dir.mkdir()
            (proj_dir / ".gloss.toml").write_text(
                '[gloss]\nmode = "mathematical"\ndisallow_partial = true\n',
                encoding="utf-8",
            )

            # Without CLI override, project .gloss.toml wins over user.toml, while user.toml wins over default
            cfg1 = resolve_config(project_root=proj_dir, user_config_path=user_cfg)
            self.assertEqual(cfg1["mode"], "mathematical")
            self.assertEqual(cfg1["speech_verbosity"], "compact")
            self.assertTrue(cfg1["disallow_partial"])
            self.assertTrue(cfg1["config_hash"].startswith("sha256:"))

            # With CLI override, CLI wins over project .gloss.toml
            cfg2 = resolve_config(
                cli_overrides={"mode": "spoken"},
                project_root=proj_dir,
                user_config_path=user_cfg,
            )
            self.assertEqual(cfg2["mode"], "spoken")
            self.assertNotEqual(cfg1["config_hash"], cfg2["config_hash"])

    def test_cli_normative_exit_codes_cache_and_privacy_safe_telemetry(self) -> None:
        manifest = ROOT / "examples/manifests/wp2_505_fixture_declarations.txt"
        irs = extract_batch_cached("Gloss.SeedFixtures,Gloss.WP2Fixtures", manifest, commit="cached")
        by_name = {r["declaration"]["name"]: r for r in irs}
        group_ir = by_name["Gloss.SeedFixtures.seed_tc_group_eq_inv"]
        other_ir = by_name["Gloss.SeedFixtures.seed_imp_transitivity"]
        opaque_ir = by_name["Gloss.SeedFixtures.seed_opaque_mystery_refl"]

        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            cache_dir = tdir / "cache"
            metrics_path = tdir / "metrics.json"
            ir_path = tdir / "group.ir.json"
            other_path = tdir / "other.ir.json"
            opaque_path = tdir / "opaque.ir.json"
            bad_schema_path = tdir / "bad_schema.ir.json"
            major_mismatch_path = tdir / "v2.ir.json"

            ir_path.write_text(canonical_dumps(group_ir, pretty=True), encoding="utf-8")
            other_path.write_text(canonical_dumps(other_ir, pretty=True), encoding="utf-8")
            opaque_path.write_text(canonical_dumps(opaque_ir, pretty=True), encoding="utf-8")
            bad_schema_path.write_text('{"schema_version": "1.0.0", "invalid": true}', encoding="utf-8")
            v2_ir = copy.deepcopy(group_ir)
            v2_ir["schema_version"] = "2.0.0"
            major_mismatch_path.write_text(canonical_dumps(v2_ir, pretty=True), encoding="utf-8")

            # Exit 0: --toolchain
            out0, err0 = io.StringIO(), io.StringIO()
            self.assertEqual(run_cli(["--toolchain"], stdout=out0, stderr=err0), EXIT_SUCCESS)
            self.assertIn("v4.32.0", out0.getvalue())

            # Exit 0: offline render + cache populate + telemetry privacy check
            out_r1, err_r1 = io.StringIO(), io.StringIO()
            code_r1 = run_cli(
                [
                    "--no-network",
                    "--cache-dir",
                    str(cache_dir),
                    "--metrics-output",
                    str(metrics_path),
                    "render",
                    "--input",
                    str(ir_path),
                    "--mode",
                    "spoken",
                    "--format",
                    "ssml",
                ],
                stdout=out_r1,
                stderr=err_r1,
            )
            self.assertEqual(code_r1, EXIT_SUCCESS)
            self.assertIn('xmlns="http://www.w3.org/2001/10/synthesis"', out_r1.getvalue())
            self.assertIn('<say-as interpret-as="characters">', out_r1.getvalue())
            self.assertIn('<emphasis level="moderate">', out_r1.getvalue())
            metrics_raw = metrics_path.read_text(encoding="utf-8")
            # Telemetry must exclude generated English prose (`docs/10` §Logs and metrics)
            self.assertNotIn("equipped with a group structure", metrics_raw)

            # Second render hits content-addressed cache
            out_r2 = io.StringIO()
            self.assertEqual(
                run_cli(
                    [
                        "--cache-dir",
                        str(cache_dir),
                        "--metrics-output",
                        str(metrics_path),
                        "render",
                        "--input",
                        str(ir_path),
                        "--mode",
                        "spoken",
                        "--format",
                        "text",
                    ],
                    stdout=out_r2,
                    stderr=io.StringIO(),
                ),
                EXIT_SUCCESS,
            )
            m2 = json.loads(metrics_path.read_text(encoding="utf-8"))
            self.assertEqual(m2["metrics"]["cache_hits"], 1)

            # Exit 2: invalid configuration
            self.assertEqual(
                run_cli(["render", "--input", str(ir_path), "--mode", "nonexistent_mode"], stdout=io.StringIO(), stderr=io.StringIO()),
                EXIT_INVALID_CONFIG,
            )

            # Exit 3: Lean environment/elaboration failure
            self.assertEqual(
                run_cli(
                    ["extract", "--module", "Gloss.SeedFixtures", "--declaration", "Gloss.SeedFixtures.does_not_exist"],
                    stdout=io.StringIO(),
                    stderr=io.StringIO(),
                ),
                EXIT_LEAN_FAILURE,
            )

            # Exit 4: schema validation failure
            self.assertEqual(
                run_cli(["render", "--input", str(bad_schema_path)], stdout=io.StringIO(), stderr=io.StringIO()),
                EXIT_SCHEMA_FAILURE,
            )

            # Exit 5: disallowed partial rendering on opaque declaration
            self.assertEqual(
                run_cli(
                    ["render", "--input", str(opaque_path), "--disallow-partial"],
                    stdout=io.StringIO(),
                    stderr=io.StringIO(),
                ),
                EXIT_DISALLOWED_PARTIAL,
            )

            # Exit 6: equivalence failure on non-isomorphic IRs
            self.assertEqual(
                run_cli(
                    ["compare", "--ir-a", str(ir_path), "--ir-b", str(other_path)],
                    stdout=io.StringIO(),
                    stderr=io.StringIO(),
                ),
                EXIT_EQUIVALENCE_FAILURE,
            )

            # Exit 7: incompatible major schema version
            self.assertEqual(
                run_cli(["render", "--input", str(major_mismatch_path)], stdout=io.StringIO(), stderr=io.StringIO()),
                EXIT_COMPATIBILITY_MISMATCH,
            )

            # Exit 8: unexpected internal fault handling
            from unittest.mock import patch

            with patch("gloss.cli.render_ir", side_effect=RuntimeError("synthetic internal fault")):
                self.assertEqual(
                    run_cli(
                        ["--cache-dir", str(tdir / "empty_cache"), "render", "--input", str(ir_path)],
                        stdout=io.StringIO(),
                        stderr=io.StringIO(),
                    ),
                    EXIT_INTERNAL_ERROR,
                )

    def test_all_7_versioned_json_api_operations_and_major_version_rejection(self) -> None:
        self.assertEqual(len(SUPPORTED_OPERATIONS), 7)
        manifest = ROOT / "examples/manifests/wp2_505_fixture_declarations.txt"
        irs = extract_batch_cached("Gloss.SeedFixtures,Gloss.WP2Fixtures", manifest, commit="cached")
        by_name = {r["declaration"]["name"]: r for r in irs}
        sample_ir = by_name["Gloss.SeedFixtures.seed_tc_group_eq_inv"]
        sample_rendering = render_ir(sample_ir, mode="canonical")

        # 0. Reject unknown major versions (2.0.0, 0.9.0) across API boundary
        for bad_ver in ("2.0.0", "0.9.0"):
            rej = handle_api_request({"schema_version": bad_ver, "operation": "listRules", "params": {}})
            self.assertFalse(rej["ok"])
            self.assertEqual(rej["exit_code"], EXIT_COMPATIBILITY_MISMATCH)

        # 1. extractDeclaration
        r1 = handle_api_request(
            {
                "schema_version": SCHEMA_VERSION,
                "operation": "extractDeclaration",
                "params": {"module": "Gloss.SeedFixtures", "declaration": "Gloss.SeedFixtures.seed_imp_identity"},
            }
        )
        self.assertTrue(r1["ok"])
        self.assertEqual(r1["result"]["ir"]["declaration"]["name"], "Gloss.SeedFixtures.seed_imp_identity")

        # 2. renderIR
        r2 = handle_api_request(
            {
                "schema_version": SCHEMA_VERSION,
                "operation": "renderIR",
                "params": {"ir": sample_ir, "mode": "canonical"},
            }
        )
        self.assertTrue(r2["ok"])
        self.assertEqual(r2["result"]["rendering"]["faithfulness_status"], "exact_structural")

        # 3. compareIR
        r3 = handle_api_request(
            {
                "schema_version": SCHEMA_VERSION,
                "operation": "compareIR",
                "params": {"ir_a": sample_ir, "ir_b": copy.deepcopy(sample_ir)},
            }
        )
        self.assertTrue(r3["ok"])
        self.assertTrue(r3["result"]["alpha_isomorphic"])

        # 4. validateRendering
        r4 = handle_api_request(
            {
                "schema_version": SCHEMA_VERSION,
                "operation": "validateRendering",
                "params": {"ir": sample_ir, "rendering": sample_rendering},
            }
        )
        self.assertTrue(r4["ok"])
        self.assertTrue(r4["result"]["semantically_valid"])

        # 5. traceProof
        r5 = handle_api_request(
            {
                "schema_version": SCHEMA_VERSION,
                "operation": "traceProof",
                "params": {"file": str(ROOT / "examples/lean/CommandsSmoke.lean"), "declaration": "smoke_modus_ponens"},
            }
        )
        self.assertTrue(r5["ok"])
        self.assertGreaterEqual(len(r5["result"]["proof_trace"]["steps"]), 2)

        # 6. listRules
        r6 = handle_api_request(
            {
                "schema_version": SCHEMA_VERSION,
                "operation": "listRules",
                "params": {"status": "approved"},
            }
        )
        self.assertTrue(r6["ok"])
        self.assertGreaterEqual(r6["result"]["count"], 100)

        # 7. explainNode
        root_nid = sample_ir["root_node"]
        r7 = handle_api_request(
            {
                "schema_version": SCHEMA_VERSION,
                "operation": "explainNode",
                "params": {"ir": sample_ir, "node_id": root_nid, "rendering": sample_rendering},
            }
        )
        self.assertTrue(r7["ok"])
        self.assertEqual(r7["result"]["node"]["id"], root_nid)

    def test_accessible_ui_and_live_lean_hash_gloss_commands(self) -> None:
        html = (ROOT / "ui/inspector.html").read_text(encoding="utf-8")
        # Verify ARIA live regions, semantic landmarks, keyboard navigation, and non-colour status badges
        for required_marker in (
            'aria-live="polite"',
            'role="listbox"',
            'aria-selected',
            'ArrowDown',
            'ArrowUp',
            '[COMPRESSED]',
            '[ELIDED]',
            '[UNRENDERED - PARTIAL]',
            'Copy SSML',
            'read-aloud-btn',
            'speechSynthesis',
            'Non-Authoritative Interpretation',
        ):
            self.assertIn(required_marker, html)

        pkg = json.loads((ROOT / "ui/vscode-gloss/package.json").read_text(encoding="utf-8"))
        cmd_ids = {c["command"] for c in pkg["contributes"]["commands"]}
        self.assertIn("gloss.openInspector", cmd_ids)
        self.assertIn("gloss.renderCanonicalOffline", cmd_ids)

        # Verify live Lean `#gloss`, `#gloss!`, and `#gloss_trace` commands elaborate cleanly
        env = dict(_get_cached_lake_env() or {})
        cmd = ["lean", str((ROOT / "examples/lean/CommandsSmoke.lean").resolve())] if env else [
            "lake",
            "env",
            "lean",
            str((ROOT / "examples/lean/CommandsSmoke.lean").resolve()),
        ]
        proc = subprocess.run(
            cmd,
            cwd=SCAFFOLD_DIR,
            env=env or None,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=180.0,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, f"#gloss smoke test failed: {proc.stderr}\n{proc.stdout}")
        combined = proc.stdout + "\n" + proc.stderr
        self.assertIn("GLOSS canonical (#gloss)", combined)
        self.assertIn("GLOSS canonical-explicit (#gloss!)", combined)
        self.assertIn("GLOSS proof-trace (#gloss_trace)", combined)
        self.assertIn("GLOSS_RENDERING_JSON:", combined)


if __name__ == "__main__":
    unittest.main()
