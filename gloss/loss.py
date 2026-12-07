"""Deterministic node-level loss accounting and faithfulness status assignment (`docs/02`)."""
from __future__ import annotations

from typing import Any

IMPORTANCE_WEIGHTS: dict[str, float] = {
    "critical": 4.0,
    "material": 2.0,
    "presentational": 0.0,
    "implementation": 0.0,
}


def find_inferred_only_nodes(ir: dict[str, Any]) -> set[str]:
    """Identify nodes reachable ONLY via implicit `equality.type_node` / `coercion.type_node`,
    not via any explicit `children`, `declaration.type_node`, `declaration.value_node`, or `binder.type_node`.
    """
    node_map = {n["id"]: n for n in ir.get("nodes", [])}
    primary_reachable: set[str] = set()

    def walk_primary(nid: str | None) -> None:
        if not nid or nid in primary_reachable or nid not in node_map:
            return
        primary_reachable.add(nid)
        node = node_map[nid]
        for cid in node.get("children") or []:
            walk_primary(cid)

    walk_primary(ir.get("root_node"))
    decl = ir.get("declaration") or {}
    walk_primary(decl.get("type_node"))
    walk_primary(decl.get("value_node"))
    for b in ir.get("binders") or []:
        scope = b.get("scope_node")
        if scope is None or scope in primary_reachable:
            walk_primary(b.get("type_node"))

    all_ids = set(node_map.keys())
    return all_ids - primary_reachable


def compute_loss_and_status(
    ir: dict[str, Any],
    clauses: list[dict[str, Any]],
    *,
    compressed_entries: list[dict[str, Any]] | None = None,
    elided_entries: list[dict[str, Any]] | None = None,
    explicit_unrendered: list[dict[str, Any]] | None = None,
    mode: str = "canonical",
    is_unverified_learned: bool = False,
) -> tuple[dict[str, Any], str, float]:
    """Compute schema-compliant `LossReport`, `faithfulness_status`, and `unaccounted_loss`."""
    nodes = ir.get("nodes") or []
    node_map = {n["id"]: n for n in nodes}
    inferred_only = find_inferred_only_nodes(ir)

    # Formal coverage comes strictly from `kind == "formal"` clauses (`docs/01`, `docs/02`)
    formal_covered_raw: set[str] = set()
    for cl in clauses:
        if cl.get("kind") == "formal":
            for nid in cl.get("node_ids") or []:
                if nid in node_map:
                    formal_covered_raw.add(nid)

    comp_map: dict[str, dict[str, Any]] = {}
    for entry in compressed_entries or []:
        nid = entry["node_id"]
        if nid in node_map:
            comp_map[nid] = entry

    elid_map: dict[str, dict[str, Any]] = {}
    for entry in elided_entries or []:
        nid = entry["node_id"]
        if nid in node_map and nid not in comp_map:
            elid_map[nid] = entry

    unrend_map: dict[str, dict[str, Any]] = {}
    for entry in explicit_unrendered or []:
        nid = entry["node_id"]
        if nid in node_map:
            unrend_map[nid] = entry

    # Opaque nodes can NEVER count as formally covered (`docs/03` §Opaque fallback)
    for n in nodes:
        nid = n["id"]
        if n["kind"] == "opaque_lean_expr":
            formal_covered_raw.discard(nid)
            comp_map.pop(nid, None)
            elid_map.pop(nid, None)
            if nid not in unrend_map:
                reason_code = (n.get("payload") or {}).get("reason_code", "opaque_lean_expr")
                unrend_map[nid] = {
                    "node_id": nid,
                    "reason_code": str(reason_code),
                    "reason": "Opaque Lean expression quoted verbatim without guessed semantics.",
                    "rule_id": None,
                }

    # Inferred-only implicit type nodes not explicitly verbalized are recorded as policy-elided
    for nid in sorted(inferred_only):
        if nid not in formal_covered_raw and nid not in comp_map and nid not in elid_map and nid not in unrend_map:
            elid_map[nid] = {
                "node_id": nid,
                "reason_code": "inferred_implicit_type",
                "reason": "Uniquely recoverable implicit type parameter inferred by Lean unification.",
                "rule_id": None,
            }

    # Partition remaining nodes cleanly (`covered`, `compressed`, `elided`, `unrendered`)
    covered_final: list[str] = []
    for n in nodes:
        nid = n["id"]
        if nid in unrend_map:
            formal_covered_raw.discard(nid)
            comp_map.pop(nid, None)
            elid_map.pop(nid, None)
        elif nid in comp_map:
            formal_covered_raw.discard(nid)
            elid_map.pop(nid, None)
        elif nid in elid_map:
            formal_covered_raw.discard(nid)
        elif nid in formal_covered_raw:
            covered_final.append(nid)
        else:
            # Any primary material/critical node left out becomes explicitly unrendered!
            if IMPORTANCE_WEIGHTS.get(n.get("importance", "material"), 0.0) > 0.0:
                unrend_map[nid] = {
                    "node_id": nid,
                    "reason_code": "unaligned_material_node",
                    "reason": f"Node {nid} ({n['kind']}) was not aligned to any formal clause.",
                    "rule_id": None,
                }

    # Weighted coverage metrics over primary material + critical nodes
    total_weight = 0.0
    covered_weight = 0.0
    compressed_weight = 0.0
    unrendered_weight = 0.0
    has_unrendered_critical = False
    has_unrendered_material = False
    has_elided_primary_material = False
    has_compressed_primary_material = False

    covered_set = set(covered_final)
    for n in nodes:
        nid = n["id"]
        if nid in inferred_only:
            continue
        imp = n.get("importance", "material")
        w = IMPORTANCE_WEIGHTS.get(imp, 0.0)
        if w <= 0.0:
            continue
        total_weight += w
        if nid in covered_set:
            covered_weight += w
        elif nid in comp_map:
            compressed_weight += w
            has_compressed_primary_material = True
        elif nid in elid_map:
            has_elided_primary_material = True
        elif nid in unrend_map:
            unrendered_weight += w
            has_unrendered_material = True
            if imp == "critical":
                has_unrendered_critical = True

    if total_weight == 0.0:
        exact_cov = 1.0
        effective_cov = 1.0
        unaccounted = 0.0
    else:
        exact_cov = round(covered_weight / total_weight, 6)
        effective_cov = round((covered_weight + compressed_weight) / total_weight, 6)
        unaccounted = round(unrendered_weight / total_weight, 6)

    # Faithfulness status lattice (`docs/02` lines 8-16): renderer cannot self-assign stronger than validators permit!
    if is_unverified_learned:
        status = "unsafe_unverified"
    elif has_unrendered_critical or has_unrendered_material or unrend_map:
        status = "partial"
    elif mode == "summary" or has_elided_primary_material:
        status = "loss_accounted"
    elif has_compressed_primary_material:
        status = "equivalent_conventional"
    else:
        status = "exact_structural"

    loss_report = {
        "covered": covered_final,
        "compressed": [comp_map[k] for k in sorted(comp_map)],
        "elided": [elid_map[k] for k in sorted(elid_map)],
        "unrendered": [unrend_map[k] for k in sorted(unrend_map)],
        "exact_coverage": exact_cov,
        "effective_coverage": effective_cov,
    }
    return loss_report, status, unaccounted
