"""SemanticIR v1 graph model, structural invariants, alpha-isomorphism, binder DAG, and schema migration."""
from __future__ import annotations

import copy
import re
from typing import Any

from gloss.canonical_json import canonical_sha256
from gloss.schemas import assert_valid

NODE_ID_RE = re.compile(r"^n_[A-Za-z0-9_-]+$")
VALID_PROFILES = {
    "surface_preserving",
    "logical_core",
    "mathematical_standard",
    "backtranslation_strict",
}


class SchemaMigrationError(ValueError):
    """Raised with exit-code 7 semantics when an incompatible major schema version is supplied."""

    exit_code = 7


class SemanticIRInvariantError(ValueError):
    """Raised when a SemanticIR graph violates structural, binder-DAG, or metavariable invariants."""


def parse_semver(ver: str) -> tuple[int, int, int]:
    parts = str(ver).split(".")
    if len(parts) != 3 or not all(p.isdigit() for p in parts):
        raise ValueError(f"Malformed semantic version: {ver!r}")
    return int(parts[0]), int(parts[1]), int(parts[2])


def migrate_semantic_ir(payload: dict[str, Any], target_version: str = "1.0.0") -> dict[str, Any]:
    """Migrate compatible 1.x SemanticIR payloads to `target_version`; reject unknown major versions."""
    ver = str(payload.get("schema_version", ""))
    parts = ver.split(".")
    if len(parts) != 3 or not all(p.isdigit() for p in parts):
        raise SchemaMigrationError(f"E160_INVALID_SCHEMA_VERSION: malformed schema_version {ver!r}")
    major = int(parts[0])
    if major != 1:
        raise SchemaMigrationError(
            f"E160_INCOMPATIBLE_SCHEMA_MAJOR: unsupported SemanticIR major version {major} ({ver})"
        )
    migrated = copy.deepcopy(payload)
    migrated.setdefault("spans", [])
    migrated.setdefault("normalization", [])
    migrated.setdefault("warnings", [])
    migrated.setdefault("proof_trace_ref", None)
    for node in migrated.get("nodes", []):
        node.setdefault("binder_ids", [])
        node.setdefault("span_ids", [])
        node.setdefault("payload", {})
        node.setdefault("type_node", None)
        node.setdefault("head_symbol", None)
    migrated["schema_version"] = target_version
    assert_valid(migrated, "semantic_ir", "migrate_semantic_ir")
    return migrated


def validate_ir_invariants(ir: dict[str, Any]) -> list[str]:
    """Verify structural invariants beyond JSON Schema syntax."""
    assert_valid(ir, "semantic_ir", "SemanticIR schema")
    issues: list[str] = []

    if ir.get("normalization_profile") not in VALID_PROFILES:
        issues.append(f"unknown normalization_profile: {ir.get('normalization_profile')!r}")

    nodes = ir.get("nodes", [])
    node_map: dict[str, dict[str, Any]] = {}
    for n in nodes:
        nid = n["id"]
        if not NODE_ID_RE.fullmatch(nid):
            issues.append(f"invalid node id format: {nid}")
        if nid in node_map:
            issues.append(f"duplicate node id: {nid}")
        node_map[nid] = n

    root = ir.get("root_node")
    if root not in node_map:
        issues.append(f"root_node {root!r} missing from nodes")
    decl_ty = ir.get("declaration", {}).get("type_node")
    if decl_ty not in node_map:
        issues.append(f"declaration.type_node {decl_ty!r} missing from nodes")
    decl_val = ir.get("declaration", {}).get("value_node")
    if decl_val is not None and decl_val not in node_map:
        issues.append(f"declaration.value_node {decl_val!r} missing from nodes")

    # Check unresolved metavariables may never enter accepted artifacts
    for w in ir.get("warnings", []):
        if str(w.get("code", "")).startswith("E110"):
            issues.append(f"unresolved metavariable diagnostic present: {w}")
    for n in nodes:
        if n["kind"] == "opaque_lean_expr" and n.get("payload", {}).get("reason_code") == "unresolved_metavariable":
            issues.append(f"unresolved metavariable node present: {n['id']}")
        for cid in n.get("children", []):
            if cid not in node_map:
                issues.append(f"node {n['id']} references missing child {cid}")
        if n.get("type_node") is not None and n["type_node"] not in node_map:
            issues.append(f"node {n['id']} references missing type_node {n['type_node']}")

    # Node graph cycle check from root_node
    active: set[str] = set()
    visited: set[str] = set()

    def dfs_node(nid: str) -> None:
        if nid in active:
            issues.append(f"cycle in SemanticIR node graph at {nid}")
            return
        if nid in visited or nid not in node_map:
            return
        active.add(nid)
        for cid in node_map[nid].get("children", []):
            dfs_node(cid)
        active.remove(nid)
        visited.add(nid)

    if isinstance(root, str):
        dfs_node(root)

    # Binder dependency DAG acyclicity & scoping check
    seen_binders: set[str] = set()
    binder_ids_all = {b["id"] for b in ir.get("binders", [])}
    for b in ir.get("binders", []):
        bid = b["id"]
        if b["type_node"] not in node_map:
            issues.append(f"binder {bid} references missing type_node {b['type_node']}")
        if b.get("scope_node") is not None and b["scope_node"] not in node_map:
            issues.append(f"binder {bid} references missing scope_node {b['scope_node']}")
        for dep in b.get("dependency_ids", []):
            if dep not in binder_ids_all:
                issues.append(f"binder {bid} depends on non-existent binder {dep}")
            elif dep not in seen_binders:
                issues.append(f"E140: binder {bid} depends on forward or cyclic binder {dep}")
        seen_binders.add(bid)

    return issues


def assert_ir_invariants(ir: dict[str, Any]) -> None:
    issues = validate_ir_invariants(ir)
    if issues:
        raise SemanticIRInvariantError("; ".join(issues))


def ir_content_hash(ir: dict[str, Any]) -> str:
    """Compute deterministic content hash of a SemanticIR artifact."""
    return canonical_sha256(ir)


def _alpha_canonical_signature(ir: dict[str, Any], root_id: str | None = None) -> Any:
    """Build a binder-name-independent De Bruijn structural tree signature for alpha-isomorphism checks."""
    node_map = {n["id"]: n for n in ir["nodes"]}
    binder_map = {b["id"]: b for b in ir["binders"]}
    start = root_id or ir["root_node"]

    def walk(nid: str, env_binders: dict[str, int]) -> Any:
        node = node_map[nid]
        kind = node["kind"]
        head = node.get("head_symbol")
        payload = node.get("payload") or {}

        if kind == "variable":
            bid = payload.get("binder_id") or (node.get("binder_ids")[0] if node.get("binder_ids") else None)
            if bid and bid in env_binders:
                return ("bound_var", env_binders[bid])
            if "binder_depth" in payload:
                return ("bound_var", int(payload["binder_depth"]))
            return ("free_var", payload.get("display_name"))

        if kind == "literal":
            return ("literal", payload.get("literal_kind"), payload.get("value"))

        if kind == "sort":
            return ("sort", payload.get("sort_family", "Type"))

        next_env = dict(env_binders)
        binder_sigs = []
        for bid in node.get("binder_ids") or []:
            b = binder_map.get(bid, {})
            idx = len(next_env)
            next_env[bid] = idx
            binder_sigs.append((b.get("binder_kind"), b.get("semantic_role")))

        child_sigs = tuple(walk(cid, next_env) for cid in node.get("children", []))
        prod_cls = payload.get("product_class")
        effective_head = None if payload.get("higher_order") else head
        return (kind, effective_head, prod_cls, tuple(binder_sigs), child_sigs)

    return walk(start, {})


def are_irs_alpha_isomorphic(ir_a: dict[str, Any], ir_b: dict[str, Any]) -> bool:
    """Return True iff `ir_a` and `ir_b` have isomorphic semantic structure up to bound-variable renaming."""
    if _alpha_canonical_signature(ir_a) != _alpha_canonical_signature(ir_b):
        return False
    val_a = (ir_a.get("declaration") or {}).get("value_node")
    val_b = (ir_b.get("declaration") or {}).get("value_node")
    if (val_a is None) != (val_b is None):
        return False
    if val_a is not None and val_b is not None:
        return _alpha_canonical_signature(ir_a, val_a) == _alpha_canonical_signature(ir_b, val_b)
    return True


def can_reorder_binders(ir: dict[str, Any], proposed_binder_ids: list[str]) -> tuple[bool, str]:
    """Check whether a binder permutation preserves dependencies, quantifier polarity, and implication boundaries."""
    binders = ir.get("binders", [])
    current_ids = [b["id"] for b in binders]
    if sorted(current_ids) != sorted(proposed_binder_ids) or len(proposed_binder_ids) != len(set(proposed_binder_ids)):
        return False, "proposed order is not a permutation of binders"

    bmap = {b["id"]: b for b in binders}
    nmap = {n["id"]: n for n in ir.get("nodes", [])}
    pos_old = {bid: i for i, bid in enumerate(current_ids)}
    pos_new = {bid: i for i, bid in enumerate(proposed_binder_ids)}

    # 1. Dependency partial order check
    for b in binders:
        bid = b["id"]
        for dep in b.get("dependency_ids", []):
            if pos_new[dep] >= pos_new[bid]:
                return False, f"dependency violation: {bid} moved before dependency {dep}"

    # 2. Polarity / quantifier alternation & implication boundary check
    def binder_block_class(bid: str) -> str:
        b = bmap[bid]
        scope_id = b.get("scope_node")
        scope_node = nmap.get(scope_id, {}) if scope_id else {}
        skind = scope_node.get("kind", "")
        if skind == "exists":
            return "exists"
        if skind == "implication" or b.get("semantic_role") == "hypothesis":
            return "hypothesis"
        if skind == "lambda":
            return "lambda"
        if skind == "let":
            return "let"
        return f"forall:{b.get('semantic_role')}"

    for i in range(len(current_ids)):
        for j in range(i + 1, len(current_ids)):
            bi, bj = current_ids[i], current_ids[j]
            if pos_new[bi] > pos_new[bj]:
                # Relative order swapped: permitted ONLY within identical quantifier/role block!
                ci, cj = binder_block_class(bi), binder_block_class(bj)
                if ci != cj or ci in {"exists", "hypothesis", "let", "lambda"}:
                    if ci != cj:
                        return False, f"illegal swap across quantifier/implication boundary: {bi} ({ci}) vs {bj} ({cj})"
                    if ci in {"hypothesis", "let", "lambda"}:
                        return False, f"order-sensitive {ci} binders cannot swap: {bi} vs {bj}"

    return True, "valid"
