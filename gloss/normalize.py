"""Python 4-profile idempotent SemanticIR normalizer maintaining exact parity with Gloss.Normalize."""
from __future__ import annotations

import copy
from typing import Any

from gloss.ir import VALID_PROFILES, assert_ir_invariants


def _has_rule_event(events: list[dict[str, Any]], rule_id: str, target_id: str) -> bool:
    return any(
        ev.get("rule_id") == rule_id
        and (target_id in ev.get("before_nodes", []) or target_id in ev.get("after_nodes", []))
        for ev in events
    )


def _apply_logical_core(
    nodes: list[dict[str, Any]],
    events0: list[dict[str, Any]],
    *,
    rewrite_ne: bool,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    node_map = {n["id"]: n for n in nodes}
    out_nodes: list[dict[str, Any]] = []
    extra_nodes: list[dict[str, Any]] = []
    events = list(events0)

    for raw_n in nodes:
        n = copy.deepcopy(raw_n)
        payload = dict(n.get("payload") or {})
        children = list(n.get("children") or [])

        # 1. GE.ge(a, b) -> LE.le(b, a)
        if n["kind"] == "relation" and n.get("head_symbol") == "GE.ge" and len(children) == 2:
            n["head_symbol"] = "LE.le"
            n["children"] = [children[1], children[0]]
            payload["normalized_from"] = "GE.ge"
            n["payload"] = payload
            out_nodes.append(n)
            if not _has_rule_event(events, "norm.ge_to_le", n["id"]):
                events.append(
                    {
                        "rule_id": "norm.ge_to_le",
                        "before_nodes": [n["id"]],
                        "after_nodes": [n["id"]],
                        "justification": "definitional",
                    }
                )

        # 2. GT.gt(a, b) -> LT.lt(b, a)
        elif n["kind"] == "relation" and n.get("head_symbol") == "GT.gt" and len(children) == 2:
            n["head_symbol"] = "LT.lt"
            n["children"] = [children[1], children[0]]
            payload["normalized_from"] = "GT.gt"
            n["payload"] = payload
            out_nodes.append(n)
            if not _has_rule_event(events, "norm.gt_to_lt", n["id"]):
                events.append(
                    {
                        "rule_id": "norm.gt_to_lt",
                        "before_nodes": [n["id"]],
                        "after_nodes": [n["id"]],
                        "justification": "definitional",
                    }
                )

        # 3. Ne(a, b) -> not(equality(a, b))
        elif rewrite_ne and n["kind"] == "relation" and n.get("head_symbol") == "Ne" and len(children) == 2:
            eq_id = f"{n['id']}_eq"
            if eq_id not in node_map:
                extra_nodes.append(
                    {
                        "id": eq_id,
                        "kind": "equality",
                        "children": children,
                        "type_node": None,
                        "head_symbol": "Eq",
                        "binder_ids": [],
                        "span_ids": list(n.get("span_ids") or []),
                        "importance": "critical",
                        "payload": {"synthesized_by": "norm.ne_to_not_eq"},
                    }
                )
            n["kind"] = "not"
            n["head_symbol"] = "Not"
            n["children"] = [eq_id]
            payload["normalized_from"] = "Ne"
            n["payload"] = payload
            out_nodes.append(n)
            if not _has_rule_event(events, "norm.ne_to_not_eq", n["id"]):
                events.append(
                    {
                        "rule_id": "norm.ne_to_not_eq",
                        "before_nodes": [n["id"]],
                        "after_nodes": [n["id"], eq_id],
                        "justification": "definitional",
                    }
                )

        # 4. P -> False => not(P)
        elif n["kind"] == "implication" and len(children) == 2:
            rhs_id = children[1]
            rhs_node = node_map.get(rhs_id)
            if rhs_node and rhs_node["kind"] == "constant" and rhs_node.get("head_symbol") == "False":
                n["kind"] = "not"
                n["head_symbol"] = "Not"
                n["children"] = [children[0]]
                payload["normalized_from"] = "imp_false"
                n["payload"] = payload
                out_nodes.append(n)
                if not _has_rule_event(events, "norm.imp_false_to_not", n["id"]):
                    events.append(
                        {
                            "rule_id": "norm.imp_false_to_not",
                            "before_nodes": [n["id"], rhs_id],
                            "after_nodes": [n["id"]],
                            "justification": "definitional",
                        }
                    )
            else:
                out_nodes.append(n)
        else:
            out_nodes.append(n)

    return out_nodes + extra_nodes, events


def _apply_mathematical_standard(
    nodes: list[dict[str, Any]],
    events0: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    out_nodes: list[dict[str, Any]] = []
    events = list(events0)
    for raw_n in nodes:
        n = copy.deepcopy(raw_n)
        if n["kind"] == "coercion":
            payload = dict(n.get("payload") or {})
            already = "coercion_policy" in payload
            payload["coercion_policy"] = "compressible_embedding"
            n["payload"] = payload
            if not already and not _has_rule_event(events, "norm.tag_compressible_coercion", n["id"]):
                events.append(
                    {
                        "rule_id": "norm.tag_compressible_coercion",
                        "before_nodes": [n["id"]],
                        "after_nodes": [n["id"]],
                        "justification": "presentational",
                    }
                )
        out_nodes.append(n)
    return out_nodes, events


def normalize_ir(ir: dict[str, Any], profile: str = "surface_preserving") -> dict[str, Any]:
    """Normalize a SemanticIR dictionary under one of the 4 terminating, idempotent profiles."""
    if profile not in VALID_PROFILES:
        raise ValueError(f"E201_INVALID_PROFILE: unknown profile {profile!r}")
    out = copy.deepcopy(ir)
    out["normalization_profile"] = profile
    nodes = list(out.get("nodes") or [])
    events = list(out.get("normalization") or [])

    if profile == "surface_preserving":
        pass
    elif profile == "backtranslation_strict":
        nodes, events = _apply_logical_core(nodes, events, rewrite_ne=False)
    elif profile == "logical_core":
        nodes, events = _apply_logical_core(nodes, events, rewrite_ne=True)
    elif profile == "mathematical_standard":
        nodes, events = _apply_logical_core(nodes, events, rewrite_ne=True)
        nodes, events = _apply_mathematical_standard(nodes, events)

    out["nodes"] = nodes
    out["normalization"] = events
    assert_ir_invariants(out)
    return out
