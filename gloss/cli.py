"""Authoritative GLOSS Python CLI with normative exit codes (0, 2-8), .gloss.toml config precedence, security guards, and offline operation (`WP10`, `WP11`)."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import tempfile
from typing import Any

from gloss import SCHEMA_VERSION, SUPPORTED_LEAN_VERSION, SUPPORTED_MATHLIB_VERSION, __version__
from gloss.api import ROOT, check_major_schema_compatibility, handle_api_request
from gloss.canonical_json import canonical_dumps, canonical_sha256
from gloss.config import (
    EXIT_COMPATIBILITY_MISMATCH,
    EXIT_DISALLOWED_PARTIAL,
    EXIT_EQUIVALENCE_FAILURE,
    EXIT_INTERNAL_ERROR,
    EXIT_INVALID_CONFIG,
    EXIT_LEAN_FAILURE,
    EXIT_SCHEMA_FAILURE,
    EXIT_SUCCESS,
    ConfigError,
    ContentAddressedCache,
    StructuredLogger,
    resolve_config,
)
from gloss.eval import generate_report_from_manifest
from gloss.ir import are_irs_alpha_isomorphic, validate_ir_invariants
from gloss.lean_bridge import (
    LeanExtractionError,
    extract_batch_lean,
    extract_declaration_lean,
    extract_source_lean,
)
from gloss.normalize import normalize_ir
from gloss.render import render_ir
from gloss.rules import RuleRegistry
from gloss.sandbox import SandboxError, enforce_ir_security_limits, enforce_path_within, enforce_trace_limits
from gloss.schemas import validate_instance
from gloss.trace import trace_lean_file


class _CLIArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise ConfigError(message)


def build_parser() -> argparse.ArgumentParser:
    p = _CLIArgumentParser(prog="gloss", description="GLOSS Formal-to-Natural Semantic Compiler CLI")
    p.add_argument("--config", type=Path, default=None, help="Path to .gloss.toml configuration file")
    p.add_argument("--log-level", default=None, help="Log level (debug|info|warning|error)")
    p.add_argument("--deterministic", action="store_true", default=None, help="Enforce deterministic execution")
    p.add_argument("--no-network", action="store_true", default=True, help="Enforce offline execution (default)")
    p.add_argument("--toolchain", action="store_true", help="Print pinned toolchain report JSON and exit 0")
    p.add_argument(
        "--fail-on-warning",
        action="append",
        default=[],
        help="Warning code(s) that trigger fail-closed exit code 5",
    )
    p.add_argument("--metrics-output", type=Path, default=None, help="Write structured telemetry metrics JSON")
    p.add_argument("--cache-dir", type=Path, default=None, help="Override content-addressed cache directory")

    sub = p.add_subparsers(dest="subcommand")

    p_ext = sub.add_parser("extract", help="Extract SemanticIR from module or source file")
    p_ext.add_argument("--module", default=None)
    p_ext.add_argument("--file", type=Path, default=None)
    p_ext.add_argument("--declaration", required=True)
    p_ext.add_argument("--profile", default=None)
    p_ext.add_argument("--commit", default="local")
    p_ext.add_argument("--include-value", action="store_true")
    p_ext.add_argument("--output", type=Path, default=None)

    p_ren = sub.add_parser("render", help="Render a SemanticIR JSON file")
    p_ren.add_argument("--input", type=Path, required=True)
    p_ren.add_argument("--mode", default=None)
    p_ren.add_argument("--format", choices=["json", "text", "ssml"], default="json")
    p_ren.add_argument("--verbosity", default=None)
    p_ren.add_argument("--disallow-partial", action="store_true", default=None)
    p_ren.add_argument("--no-rules", action="store_true")
    p_ren.add_argument("--output", type=Path, default=None)

    p_bat = sub.add_parser("batch", help="Batch-extract declarations from a manifest")
    p_bat.add_argument("--module", required=True)
    p_bat.add_argument("--manifest", type=Path, required=True)
    p_bat.add_argument("--output", type=Path, required=True)
    p_bat.add_argument("--profile", default=None)
    p_bat.add_argument("--commit", default="local")
    p_bat.add_argument("--jobs", type=int, default=1)

    p_cmp = sub.add_parser("compare", help="Compare two SemanticIR JSON files for normalized alpha-isomorphism")
    p_cmp.add_argument("--ir-a", type=Path, required=True)
    p_cmp.add_argument("--ir-b", type=Path, required=True)
    p_cmp.add_argument("--profile", default="logical_core")

    p_val = sub.add_parser("validate", help="Validate SemanticIR or RenderingArtifact JSON against schema and invariants")
    p_val.add_argument("--ir", type=Path, default=None)
    p_val.add_argument("--rendering", type=Path, default=None)

    p_tr = sub.add_parser("trace", help="Extract and narrate tactic proof transitions from Lean source")
    p_tr.add_argument("--file", type=Path, required=True)
    p_tr.add_argument("--declaration", default="InlineProof")
    p_tr.add_argument("--granularity", choices=["significant_steps", "all_steps"], default="significant_steps")
    p_tr.add_argument("--output", type=Path, default=None)

    p_rul = sub.add_parser("rules", help="List and audit governed construct rendering rules")
    p_rul.add_argument("--status", default=None)
    p_rul.add_argument("--domain", default=None)

    p_exp = sub.add_parser("explain", help="Explain a specific node_id in a SemanticIR")
    p_exp.add_argument("--ir", type=Path, required=True)
    p_exp.add_argument("--node-id", required=True)

    p_api = sub.add_parser("api", help="Execute a versioned JSON API request file")
    p_api.add_argument("--request", type=Path, required=True)
    p_api.add_argument("--output", type=Path, default=None)

    p_ev = sub.add_parser("eval", help="Regenerate benchmark report from an ExperimentManifest JSON")
    p_ev.add_argument("--manifest-json", type=Path, required=True)
    p_ev.add_argument("--report-output", type=Path, default=None)

    p_spk = sub.add_parser("speak", help="Synthesize offline WAV audio from a SemanticIR via local Piper neural TTS or SAPI SSML")
    p_spk.add_argument("--input", type=Path, required=True)
    p_spk.add_argument("--verbosity", default=None)
    p_spk.add_argument("--engine", choices=["auto", "piper", "sapi"], default="auto")
    p_spk.add_argument("--voice-model", type=Path, default=None)
    p_spk.add_argument("--output", type=Path, required=True)

    return p


def _emit_output(text: str, out_path: Path | None, stdout, allowed_roots: tuple[Path, ...]) -> None:
    if out_path is not None:
        safe_out = enforce_path_within(out_path, allowed_roots)
        safe_out.parent.mkdir(parents=True, exist_ok=True)
        safe_out.write_bytes((text.rstrip("\n") + "\n").encode("utf-8"))
    else:
        print(text, file=stdout)


def _load_json_checked(path: Path, *, max_bytes: int, allowed_roots: tuple[Path, ...]) -> dict[str, Any]:
    safe_path = enforce_path_within(path, allowed_roots)
    if not safe_path.exists():
        raise ConfigError(f"Input file does not exist: {safe_path}")
    fsize = safe_path.stat().st_size
    if fsize > max_bytes:
        raise SandboxError("E910_OVERSIZED_ARTIFACT", f"Input file {safe_path} ({fsize} bytes) exceeds limit {max_bytes} bytes.")
    try:
        data = json.loads(safe_path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise ValueError(f"Malformed JSON in {safe_path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"Expected JSON object in {safe_path}")
    return data


def _check_ir_full(ir: dict[str, Any], limits: dict[str, Any], err_stream) -> int | None:
    ok_ver, ver_msg = check_major_schema_compatibility(ir.get("schema_version"))
    if not ok_ver:
        print(f"E700_INCOMPATIBLE_SCHEMA_MAJOR: {ver_msg}", file=err_stream)
        return EXIT_COMPATIBILITY_MISMATCH
    errs = validate_instance(ir, "semantic_ir")
    if errs:
        print(f"E400_IR_SCHEMA_FAILURE: {'; '.join(errs)}", file=err_stream)
        return EXIT_SCHEMA_FAILURE
    try:
        enforce_ir_security_limits(ir, limits=limits)
    except SandboxError as exc:
        print(str(exc), file=err_stream)
        return EXIT_SCHEMA_FAILURE
    inv_errs = validate_ir_invariants(ir)
    if inv_errs:
        print(f"E400_IR_INVARIANT_FAILURE: {'; '.join(inv_errs)}", file=err_stream)
        return EXIT_SCHEMA_FAILURE
    return None


def run_cli(
    argv: list[str] | None = None,
    *,
    project_root: Path | None = None,
    stdout=None,
    stderr=None,
) -> int:
    """Execute CLI command and return normative exit code (`0, 2..8`)."""
    out_stream = stdout or sys.stdout
    err_stream = stderr or sys.stderr
    logger = StructuredLogger()

    try:
        parser = build_parser()
        ns = parser.parse_args(argv)

        if ns.toolchain:
            report = {
                "schema_version": SCHEMA_VERSION,
                "gloss_version": __version__,
                "supported_lean_version": SUPPORTED_LEAN_VERSION,
                "supported_mathlib_version": SUPPORTED_MATHLIB_VERSION,
            }
            print(canonical_dumps(report, pretty=True).strip(), file=out_stream)
            return EXIT_SUCCESS

        if not ns.subcommand:
            raise ConfigError("A subcommand (or --toolchain) is required.")

        cli_overrides: dict[str, Any] = {}
        if ns.log_level is not None:
            cli_overrides["log_level"] = ns.log_level
        if ns.deterministic is not None:
            cli_overrides["deterministic"] = ns.deterministic
        if ns.fail_on_warning:
            cli_overrides["fail_on_warning_codes"] = list(ns.fail_on_warning)
        if ns.cache_dir is not None:
            cli_overrides["cache_dir"] = str(ns.cache_dir)
        if getattr(ns, "mode", None) is not None:
            cli_overrides["mode"] = ns.mode
        if getattr(ns, "profile", None) is not None:
            cli_overrides["profile"] = ns.profile
        if getattr(ns, "verbosity", None) is not None:
            cli_overrides["speech_verbosity"] = ns.verbosity
        if getattr(ns, "disallow_partial", None) is not None:
            cli_overrides["disallow_partial"] = ns.disallow_partial

        cfg = resolve_config(
            cli_overrides=cli_overrides,
            config_path=ns.config,
            project_root=project_root,
        )
        eff_limits = cfg["limits"]
        max_bytes = int(eff_limits["max_artifact_bytes"])
        allowed_roots = tuple(
            dict.fromkeys(
                p.resolve()
                for p in [project_root or Path.cwd(), ROOT, Path(tempfile.gettempdir())]
            )
        )
        cache = ContentAddressedCache(Path(cfg["cache_dir"]), enabled=bool(cfg["cache_enabled"]))

        cmd = ns.subcommand
        exit_code = EXIT_SUCCESS

        if cmd == "extract":
            if not ns.module and not ns.file:
                raise ConfigError("extract requires either --module or --file")
            stop = logger.measure()
            try:
                if ns.file is not None:
                    safe_file = enforce_path_within(ns.file, allowed_roots)
                    raw_ir = extract_source_lean(safe_file, ns.declaration, profile="surface_preserving", commit=ns.commit)
                else:
                    raw_ir = extract_declaration_lean(
                        ns.module,
                        ns.declaration,
                        profile="surface_preserving",
                        commit=ns.commit,
                        include_value=bool(ns.include_value),
                    )
                enforce_ir_security_limits(raw_ir, limits=eff_limits)
                ir = normalize_ir(raw_ir, cfg["profile"])
            except SandboxError as exc:
                print(str(exc), file=err_stream)
                return EXIT_INVALID_CONFIG if exc.code == "E916_PATH_TRAVERSAL" else EXIT_SCHEMA_FAILURE
            except LeanExtractionError as exc:
                print(f"E300_LEAN_EXTRACTION_ERROR: {exc}", file=err_stream)
                return EXIT_LEAN_FAILURE
            logger.metrics["extraction_count"] += 1
            logger.record(
                severity="info",
                component="cli.extract",
                event_code="EXTRACT_OK",
                declaration=ns.declaration,
                duration_ms=stop(),
            )
            _emit_output(canonical_dumps(ir, pretty=True).strip(), ns.output, out_stream, allowed_roots)
            exit_code = EXIT_SUCCESS

        elif cmd == "render":
            try:
                ir = _load_json_checked(ns.input, max_bytes=max_bytes, allowed_roots=allowed_roots)
            except SandboxError as exc:
                print(str(exc), file=err_stream)
                return EXIT_INVALID_CONFIG if exc.code == "E916_PATH_TRAVERSAL" else EXIT_SCHEMA_FAILURE
            except ConfigError:
                raise
            except ValueError as exc:
                print(f"E400_MALFORMED_JSON: {exc}", file=err_stream)
                return EXIT_SCHEMA_FAILURE

            ir_err_code = _check_ir_full(ir, eff_limits, err_stream)
            if ir_err_code is not None:
                logger.metrics["schema_failures"] += 1
                return ir_err_code

            reg = None if ns.no_rules else RuleRegistry.load_directory()
            reg_hash = reg.registry_hash if reg is not None else "sha256:no-rules"
            ir_hash = canonical_sha256(ir)
            cache_key = cache.make_key(
                ir_hash=ir_hash,
                renderer_version=__version__,
                registry_hash=reg_hash,
                mode=cfg["mode"],
                config_hash=cfg["config_hash"],
            )

            stop = logger.measure()
            cached = cache.get(cache_key)
            if cached is not None:
                art = cached
            else:
                art = render_ir(
                    ir,
                    mode=cfg["mode"],
                    speech_verbosity=cfg["speech_verbosity"],
                    rule_registry=reg,
                )
                art.setdefault("provenance", {})["config_hash"] = cfg["config_hash"]
                cache.put(cache_key, art)

            logger.metrics["rendering_count"] += 1
            logger.metrics["cache_hits"] = cache.hits
            logger.metrics["cache_misses"] = cache.misses
            logger.metrics["corrupt_cache_evictions"] = cache.corrupt_evictions
            logger.metrics["unrendered_node_count"] += len(art["loss"]["unrendered"])
            logger.record(
                severity="info",
                component="cli.render",
                event_code="RENDER_OK",
                declaration=ir["declaration"]["name"],
                duration_ms=stop(),
            )

            if cfg["disallow_partial"] and art["faithfulness_status"] == "partial":
                print("E500_DISALLOWED_PARTIAL: partial rendering disallowed by configuration.", file=err_stream)
                return EXIT_DISALLOWED_PARTIAL

            fail_codes = set(cfg.get("fail_on_warning_codes") or [])
            if fail_codes:
                hit_warnings = [w["code"] for w in (art.get("warnings") or []) if w.get("code") in fail_codes]
                if hit_warnings:
                    print(f"E501_FAIL_ON_WARNING: triggered warning codes {hit_warnings}", file=err_stream)
                    return EXIT_DISALLOWED_PARTIAL

            if ns.format == "text":
                _emit_output(art["text"], ns.output, out_stream, allowed_roots)
            elif ns.format == "ssml":
                ssml = (art.get("speech") or {}).get("ssml") or art["text"]
                _emit_output(ssml, ns.output, out_stream, allowed_roots)
            else:
                _emit_output(canonical_dumps(art, pretty=True).strip(), ns.output, out_stream, allowed_roots)

        elif cmd == "batch":
            try:
                safe_manifest = enforce_path_within(ns.manifest, allowed_roots)
                safe_out = enforce_path_within(ns.output, allowed_roots)
                extract_batch_lean(ns.module, safe_manifest, safe_out, profile=cfg["profile"], commit=ns.commit)
            except SandboxError as exc:
                print(str(exc), file=err_stream)
                return EXIT_INVALID_CONFIG
            except LeanExtractionError as exc:
                print(f"E300_BATCH_EXTRACTION_ERROR: {exc}", file=err_stream)
                return EXIT_LEAN_FAILURE

        elif cmd == "compare":
            try:
                ir_a = _load_json_checked(ns.ir_a, max_bytes=max_bytes, allowed_roots=allowed_roots)
                ir_b = _load_json_checked(ns.ir_b, max_bytes=max_bytes, allowed_roots=allowed_roots)
            except SandboxError as exc:
                print(str(exc), file=err_stream)
                return EXIT_INVALID_CONFIG if exc.code == "E916_PATH_TRAVERSAL" else EXIT_SCHEMA_FAILURE
            except ConfigError:
                raise
            except ValueError as exc:
                print(f"E400_MALFORMED_JSON: {exc}", file=err_stream)
                return EXIT_SCHEMA_FAILURE

            for candidate_ir in (ir_a, ir_b):
                ir_err_code = _check_ir_full(candidate_ir, eff_limits, err_stream)
                if ir_err_code is not None:
                    return ir_err_code

            iso = are_irs_alpha_isomorphic(normalize_ir(ir_a, ns.profile), normalize_ir(ir_b, ns.profile))
            res = {"alpha_isomorphic": iso, "profile": ns.profile}
            print(canonical_dumps(res, pretty=True).strip(), file=out_stream)
            if not iso:
                return EXIT_EQUIVALENCE_FAILURE

        elif cmd == "validate":
            if ns.ir is None and ns.rendering is None:
                raise ConfigError("validate requires --ir and/or --rendering")
            if ns.ir is not None:
                try:
                    ir_obj = _load_json_checked(ns.ir, max_bytes=max_bytes, allowed_roots=allowed_roots)
                except SandboxError as exc:
                    print(str(exc), file=err_stream)
                    return EXIT_INVALID_CONFIG if exc.code == "E916_PATH_TRAVERSAL" else EXIT_SCHEMA_FAILURE
                except ValueError as exc:
                    print(f"E400_MALFORMED_JSON: {exc}", file=err_stream)
                    return EXIT_SCHEMA_FAILURE
                ir_err_code = _check_ir_full(ir_obj, eff_limits, err_stream)
                if ir_err_code is not None:
                    return ir_err_code
            if ns.rendering is not None:
                try:
                    r_obj = _load_json_checked(ns.rendering, max_bytes=max_bytes, allowed_roots=allowed_roots)
                except SandboxError as exc:
                    print(str(exc), file=err_stream)
                    return EXIT_INVALID_CONFIG if exc.code == "E916_PATH_TRAVERSAL" else EXIT_SCHEMA_FAILURE
                except ValueError as exc:
                    print(f"E400_MALFORMED_JSON: {exc}", file=err_stream)
                    return EXIT_SCHEMA_FAILURE
                ok_v, v_msg = check_major_schema_compatibility(r_obj.get("schema_version"))
                if not ok_v:
                    print(f"E700_INCOMPATIBLE_MAJOR: {v_msg}", file=err_stream)
                    return EXIT_COMPATIBILITY_MISMATCH
                errs = validate_instance(r_obj, "rendering")
                if errs:
                    print(f"E400_INVALID_RENDERING: {'; '.join(errs)}", file=err_stream)
                    return EXIT_SCHEMA_FAILURE
            print(canonical_dumps({"valid": True}, pretty=False).strip(), file=out_stream)

        elif cmd == "trace":
            try:
                safe_file = enforce_path_within(ns.file, allowed_roots)
                tr = trace_lean_file(safe_file, declaration=ns.declaration, granularity=ns.granularity)
                enforce_trace_limits(tr, limits=eff_limits)
            except SandboxError as exc:
                print(str(exc), file=err_stream)
                return EXIT_INVALID_CONFIG if exc.code == "E916_PATH_TRAVERSAL" else EXIT_SCHEMA_FAILURE
            except LeanExtractionError as exc:
                print(f"E300_TRACE_FAILURE: {exc}", file=err_stream)
                return EXIT_LEAN_FAILURE
            _emit_output(canonical_dumps(tr, pretty=True).strip(), ns.output, out_stream, allowed_roots)

        elif cmd == "rules":
            resp = handle_api_request(
                {
                    "schema_version": SCHEMA_VERSION,
                    "operation": "listRules",
                    "params": {"status": ns.status, "domain": ns.domain},
                },
                allowed_roots=allowed_roots,
                limits=eff_limits,
            )
            print(canonical_dumps(resp["result"], pretty=True).strip(), file=out_stream)

        elif cmd == "explain":
            try:
                ir_obj = _load_json_checked(ns.ir, max_bytes=max_bytes, allowed_roots=allowed_roots)
            except SandboxError as exc:
                print(str(exc), file=err_stream)
                return EXIT_INVALID_CONFIG if exc.code == "E916_PATH_TRAVERSAL" else EXIT_SCHEMA_FAILURE
            resp = handle_api_request(
                {
                    "schema_version": SCHEMA_VERSION,
                    "operation": "explainNode",
                    "params": {"ir": ir_obj, "node_id": ns.node_id},
                },
                allowed_roots=allowed_roots,
                limits=eff_limits,
            )
            if not resp["ok"]:
                print(resp["error"]["message"], file=err_stream)
                return int(resp["exit_code"])
            print(canonical_dumps(resp["result"], pretty=True).strip(), file=out_stream)

        elif cmd == "api":
            try:
                req = _load_json_checked(ns.request, max_bytes=max_bytes, allowed_roots=allowed_roots)
            except SandboxError as exc:
                print(str(exc), file=err_stream)
                return EXIT_INVALID_CONFIG if exc.code == "E916_PATH_TRAVERSAL" else EXIT_SCHEMA_FAILURE
            resp = handle_api_request(req, allowed_roots=allowed_roots, limits=eff_limits)
            _emit_output(canonical_dumps(resp, pretty=True).strip(), ns.output, out_stream, allowed_roots)
            exit_code = int(resp["exit_code"])

        elif cmd == "eval":
            try:
                man = _load_json_checked(ns.manifest_json, max_bytes=max_bytes, allowed_roots=allowed_roots)
            except SandboxError as exc:
                print(str(exc), file=err_stream)
                return EXIT_INVALID_CONFIG if exc.code == "E916_PATH_TRAVERSAL" else EXIT_SCHEMA_FAILURE
            errs = validate_instance(man, "experiment_manifest")
            if errs:
                print(f"E400_INVALID_MANIFEST: {'; '.join(errs)}", file=err_stream)
                return EXIT_SCHEMA_FAILURE
            report_md = generate_report_from_manifest(man)
            _emit_output(report_md, ns.report_output, out_stream, allowed_roots)

        elif cmd == "speak":
            from gloss.audio import synthesize_audio

            try:
                ir = _load_json_checked(ns.input, max_bytes=max_bytes, allowed_roots=allowed_roots)
                safe_wav = enforce_path_within(ns.output, allowed_roots)
                safe_voice = enforce_path_within(ns.voice_model, allowed_roots) if ns.voice_model else None
            except SandboxError as exc:
                print(str(exc), file=err_stream)
                return EXIT_INVALID_CONFIG if exc.code == "E916_PATH_TRAVERSAL" else EXIT_SCHEMA_FAILURE
            except ValueError as exc:
                print(f"E400_MALFORMED_JSON: {exc}", file=err_stream)
                return EXIT_SCHEMA_FAILURE

            ir_err_code = _check_ir_full(ir, eff_limits, err_stream)
            if ir_err_code is not None:
                return ir_err_code

            reg = RuleRegistry.load_directory()
            art = render_ir(ir, mode="spoken", speech_verbosity=cfg["speech_verbosity"], rule_registry=reg)
            meta = synthesize_audio(art, safe_wav, engine=ns.engine, voice_model=safe_voice)
            print(canonical_dumps(meta, pretty=True).strip(), file=out_stream)

        if ns.metrics_output is not None:
            safe_metrics = enforce_path_within(ns.metrics_output, allowed_roots)
            safe_metrics.parent.mkdir(parents=True, exist_ok=True)
            payload = {"metrics": logger.metrics, "events": logger.events}
            safe_metrics.write_bytes(canonical_dumps(payload, pretty=True).encode("utf-8"))

        return exit_code

    except SandboxError as exc:
        print(str(exc), file=err_stream)
        return EXIT_INVALID_CONFIG if exc.code == "E916_PATH_TRAVERSAL" else EXIT_SCHEMA_FAILURE
    except ConfigError as exc:
        print(f"E200_CONFIG_ERROR: {exc}", file=err_stream)
        return EXIT_INVALID_CONFIG
    except Exception as exc:
        print(f"E800_INTERNAL_ERROR: {exc}", file=err_stream)
        return EXIT_INTERNAL_ERROR


def main() -> None:
    raise SystemExit(run_cli())


if __name__ == "__main__":
    main()
