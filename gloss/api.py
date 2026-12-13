"""Versioned JSON API implementing the 7 normative GLOSS operations (`docs/10` §JSON API, `WP10`, hardened `WP11`)."""
from __future__ import annotations

from pathlib import Path
import tempfile
from typing import Any

from gloss import SCHEMA_VERSION, SUPPORTED_LEAN_VERSION, SUPPORTED_MATHLIB_VERSION, __version__
from gloss.config import (
    EXIT_COMPATIBILITY_MISMATCH,
    EXIT_DISALLOWED_PARTIAL,
    EXIT_EQUIVALENCE_FAILURE,
    EXIT_INVALID_CONFIG,
    EXIT_LEAN_FAILURE,
    EXIT_SCHEMA_FAILURE,
    EXIT_SUCCESS,
    ConfigError,
    resolve_config,
)
from gloss.ensemble import validate_candidate_rendering
from gloss.ir import are_irs_alpha_isomorphic, parse_semver, validate_ir_invariants
from gloss.lean_bridge import LeanExtractionError, extract_declaration_lean, extract_source_lean
from gloss.normalize import normalize_ir
from gloss.render import render_ir
from gloss.rules import RuleRegistry
from gloss.sandbox import SandboxError, enforce_ir_security_limits, enforce_path_within, enforce_trace_limits
from gloss.schemas import validate_instance
from gloss.trace import trace_lean_file

ROOT = Path(__file__).resolve().parents[1]

SUPPORTED_OPERATIONS = (
    "extractDeclaration",
    "renderIR",
    "compareIR",
    "validateRendering",
    "traceProof",
    "listRules",
    "explainNode",
)


def check_major_schema_compatibility(req_version: Any) -> tuple[bool, str]:
    if not isinstance(req_version, str):
        return False, "Missing or non-string schema_version on API request."
    try:
        major, _, _ = parse_semver(req_version)
    except ValueError as exc:
        return False, str(exc)
    expected_major, _, _ = parse_semver(SCHEMA_VERSION)
    if major != expected_major:
        return (
            False,
            f"Incompatible major schema_version {req_version!r} (expected major version {expected_major}.x.x).",
        )
    return True, "compatible"


def handle_api_request(
    request: dict[str, Any],
    *,
    rule_registry: RuleRegistry | None = None,
    allowed_roots: tuple[Path, ...] | None = None,
    limits: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Execute one of the 7 versioned JSON API operations with full schema, path, and graph-limit enforcement."""
    if not isinstance(request, dict):
        return _err("E200_INVALID_REQUEST", "Request must be a JSON object.", EXIT_INVALID_CONFIG)

    ok_ver, ver_msg = check_major_schema_compatibility(request.get("schema_version"))
    if not ok_ver:
        return _err("E700_INCOMPATIBLE_SCHEMA_MAJOR", ver_msg, EXIT_COMPATIBILITY_MISMATCH)

    op = request.get("operation")
    if op not in SUPPORTED_OPERATIONS:
        return _err(
            "E201_UNKNOWN_OPERATION",
            f"Unknown operation {op!r}; supported operations: {list(SUPPORTED_OPERATIONS)}",
            EXIT_INVALID_CONFIG,
        )
    params = request.get("params") or {}
    if not isinstance(params, dict):
        return _err("E200_INVALID_PARAMS", "'params' must be a JSON object.", EXIT_INVALID_CONFIG)

    try:
        base_cfg = resolve_config(cli_overrides={"limits": limits} if limits else None)
    except ConfigError as exc:
        return _err("E200_INVALID_CONFIG", str(exc), EXIT_INVALID_CONFIG)
    eff_limits = base_cfg["limits"]
    roots = allowed_roots or (ROOT, Path(tempfile.gettempdir()))
    reg = rule_registry or RuleRegistry.load_directory()

    def _validate_api_ir(ir_obj: Any, label: str = "ir") -> dict[str, Any] | None:
        if not isinstance(ir_obj, dict):
            return _err("E400_INVALID_IR", f"Operation requires '{label}' JSON object.", EXIT_SCHEMA_FAILURE)
        ok_ir_ver, ir_ver_msg = check_major_schema_compatibility(ir_obj.get("schema_version"))
        if not ok_ir_ver:
            return _err("E700_INCOMPATIBLE_IR_MAJOR", ir_ver_msg, EXIT_COMPATIBILITY_MISMATCH)
        schema_errs = validate_instance(ir_obj, "semantic_ir")
        if schema_errs:
            return _err("E400_IR_VALIDATION_FAILED", "; ".join(schema_errs), EXIT_SCHEMA_FAILURE)
        try:
            enforce_ir_security_limits(ir_obj, limits=eff_limits)
        except SandboxError as exc:
            return _err(exc.code, str(exc), EXIT_SCHEMA_FAILURE)
        inv_errs = validate_ir_invariants(ir_obj)
        if inv_errs:
            return _err("E400_IR_VALIDATION_FAILED", "; ".join(inv_errs), EXIT_SCHEMA_FAILURE)
        return None

    if op == "extractDeclaration":
        declaration = params.get("declaration")
        module = params.get("module")
        lean_file = params.get("file")
        profile = params.get("profile", "surface_preserving")
        commit = params.get("commit", "api")
        if not declaration or (not module and not lean_file):
            return _err(
                "E200_MISSING_EXTRACT_ARGS",
                "extractDeclaration requires 'declaration' and either 'module' or 'file'.",
                EXIT_INVALID_CONFIG,
            )
        try:
            if lean_file:
                safe_path = enforce_path_within(Path(str(lean_file)), roots)
                ir = extract_source_lean(safe_path, str(declaration), profile=str(profile), commit=str(commit))
            else:
                ir = extract_declaration_lean(str(module), str(declaration), profile=str(profile), commit=str(commit))
            enforce_ir_security_limits(ir, limits=eff_limits)
            return _ok(op, {"ir": ir})
        except SandboxError as exc:
            code_exit = EXIT_INVALID_CONFIG if exc.code == "E916_PATH_TRAVERSAL" else EXIT_SCHEMA_FAILURE
            return _err(exc.code, str(exc), code_exit)
        except LeanExtractionError as exc:
            return _err("E120_LEAN_EXTRACTION_FAILED", str(exc), EXIT_LEAN_FAILURE)

    if op == "renderIR":
        ir = params.get("ir")
        err_resp = _validate_api_ir(ir, "ir")
        if err_resp is not None:
            return err_resp
        try:
            cfg = resolve_config(
                cli_overrides={
                    "mode": params.get("mode", "canonical"),
                    "speech_verbosity": params.get("speech_verbosity", "standard"),
                    "disallow_partial": bool(params.get("disallow_partial", False)),
                    "limits": eff_limits,
                }
            )
        except ConfigError as exc:
            return _err("E200_INVALID_RENDER_CONFIG", str(exc), EXIT_INVALID_CONFIG)

        rendering = render_ir(
            ir,
            mode=cfg["mode"],
            speech_verbosity=cfg["speech_verbosity"],
            rule_registry=reg if params.get("use_rules", True) else None,
        )
        if cfg["disallow_partial"] and rendering["faithfulness_status"] == "partial":
            return _err(
                "E500_DISALLOWED_PARTIAL_RENDERING",
                "Rendering produced partial faithfulness status while disallow_partial=True.",
                EXIT_DISALLOWED_PARTIAL,
                result={"rendering": rendering},
            )
        return _ok(op, {"rendering": rendering, "config_hash": cfg["config_hash"]})

    if op == "compareIR":
        ir_a = params.get("ir_a")
        ir_b = params.get("ir_b")
        profile = params.get("profile", "logical_core")
        for candidate, lbl in ((ir_a, "ir_a"), (ir_b, "ir_b")):
            err_resp = _validate_api_ir(candidate, lbl)
            if err_resp is not None:
                return err_resp
        norm_a = normalize_ir(ir_a, str(profile))
        norm_b = normalize_ir(ir_b, str(profile))
        iso = are_irs_alpha_isomorphic(norm_a, norm_b)
        payload = {
            "alpha_isomorphic": iso,
            "profile": profile,
            "strongest_structural_level": 3 if iso else 2,
            "level_label": "normalized_ir_alpha_isomorphic" if iso else "not_structurally_equivalent",
        }
        if params.get("require_equivalent", False) and not iso:
            return _err(
                "E600_EQUIVALENCE_MISMATCH",
                "Normalized SemanticIR structures are not alpha-isomorphic.",
                EXIT_EQUIVALENCE_FAILURE,
                result=payload,
            )
        return _ok(op, payload)

    if op == "validateRendering":
        ir = params.get("ir")
        rendering = params.get("rendering")
        err_resp = _validate_api_ir(ir, "ir")
        if err_resp is not None:
            return err_resp
        if not isinstance(rendering, dict):
            return _err("E400_MISSING_ARTIFACTS", "validateRendering requires 'rendering' object.", EXIT_SCHEMA_FAILURE)
        ok_r_ver, r_ver_msg = check_major_schema_compatibility(rendering.get("schema_version"))
        if not ok_r_ver:
            return _err("E700_INCOMPATIBLE_RENDERING_MAJOR", r_ver_msg, EXIT_COMPATIBILITY_MISMATCH)
        rend_errs = validate_instance(rendering, "rendering")
        if rend_errs:
            return _err("E400_SCHEMA_INVALID", "; ".join(rend_errs), EXIT_SCHEMA_FAILURE)
        sem_check = validate_candidate_rendering(ir, rendering)
        return _ok(
            op,
            {
                "schema_valid": True,
                "semantically_valid": sem_check["passed"],
                "reasons": sem_check["reasons"],
                "faithfulness_status": rendering["faithfulness_status"],
            },
        )

    if op == "traceProof":
        lean_file = params.get("file")
        declaration = params.get("declaration", "InlineProof")
        granularity = params.get("granularity", "significant_steps")
        if not lean_file:
            return _err("E200_MISSING_TRACE_FILE", "traceProof requires 'file'.", EXIT_INVALID_CONFIG)
        try:
            safe_path = enforce_path_within(Path(str(lean_file)), roots)
            tr = trace_lean_file(safe_path, declaration=str(declaration), granularity=str(granularity))
            enforce_trace_limits(tr, limits=eff_limits)
            return _ok(op, {"proof_trace": tr})
        except SandboxError as exc:
            code_exit = EXIT_INVALID_CONFIG if exc.code == "E916_PATH_TRAVERSAL" else EXIT_SCHEMA_FAILURE
            return _err(exc.code, str(exc), code_exit)
        except Exception as exc:
            return _err("E180_PROOF_TRACE_FAILED", str(exc), EXIT_LEAN_FAILURE)

    if op == "listRules":
        status_filter = params.get("status")
        class_filter = params.get("class") or params.get("domain")
        matched_rules = reg.list_rules(status=status_filter, rule_class=class_filter)
        rules_out = [
            {
                "rule_id": r["rule_id"],
                "version": r["version"],
                "status": r["status"],
                "class": r["class"],
                "head": (r.get("match") or {}).get("head"),
            }
            for r in matched_rules
        ]
        return _ok(
            op,
            {
                "registry_hash": reg.registry_hash,
                "count": len(rules_out),
                "rules": rules_out,
            },
        )

    # op == "explainNode"
    ir = params.get("ir")
    node_id = params.get("node_id")
    rendering = params.get("rendering")
    if not isinstance(node_id, str):
        return _err("E200_MISSING_EXPLAIN_ARGS", "explainNode requires 'ir' and 'node_id'.", EXIT_INVALID_CONFIG)
    err_resp = _validate_api_ir(ir, "ir")
    if err_resp is not None:
        return err_resp
    node_map = {n["id"]: n for n in ir.get("nodes") or []}
    if node_id not in node_map:
        return _err("E404_NODE_NOT_FOUND", f"Node {node_id!r} does not exist in SemanticIR.", EXIT_INVALID_CONFIG)
    node = node_map[node_id]
    span_map = {sp["id"]: sp for sp in ir.get("spans") or []}
    spans = [span_map[sid] for sid in (node.get("span_ids") or []) if sid in span_map]

    art = rendering if isinstance(rendering, dict) else render_ir(ir, mode="canonical", rule_registry=reg)
    aligned_clauses = [c for c in art.get("clauses") or [] if node_id in (c.get("node_ids") or [])]
    loss_status = "covered" if node_id in (art.get("loss", {}).get("covered") or []) else "other"
    loss_detail = None
    for bucket in ("compressed", "elided", "unrendered"):
        for entry in art.get("loss", {}).get(bucket) or []:
            if entry["node_id"] == node_id:
                loss_status = bucket
                loss_detail = entry
                break

    return _ok(
        op,
        {
            "node": node,
            "spans": spans,
            "loss_status": loss_status,
            "loss_detail": loss_detail,
            "aligned_clauses": aligned_clauses,
        },
    )


def _ok(operation: str, result: dict[str, Any]) -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "gloss_version": __version__,
        "toolchain": {
            "lean_version": SUPPORTED_LEAN_VERSION,
            "mathlib_version": SUPPORTED_MATHLIB_VERSION,
        },
        "operation": operation,
        "ok": True,
        "exit_code": EXIT_SUCCESS,
        "error": None,
        "result": result,
    }


def _err(
    code: str,
    message: str,
    exit_code: int,
    *,
    result: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "gloss_version": __version__,
        "toolchain": {
            "lean_version": SUPPORTED_LEAN_VERSION,
            "mathlib_version": SUPPORTED_MATHLIB_VERSION,
        },
        "ok": False,
        "exit_code": exit_code,
        "error": {"code": code, "message": message},
        "result": result,
    }
