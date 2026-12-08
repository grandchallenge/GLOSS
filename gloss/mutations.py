"""12-family contrastive semantic mutation generator over `SemanticIR` (`WP8`, `docs/08` §Contrastive mutations)."""
from __future__ import annotations

import copy
from typing import Any

from gloss.ir import _alpha_canonical_signature, assert_ir_invariants

MUTATION_FAMILIES = (
    "drop_hypothesis",
    "reverse_implication",
    "swap_forall_exists",
    "move_binder_scope",
    "weaken_or_strengthen_relation",
    "reverse_relation",
    "reverse_composition",
    "change_mem_to_subset",
    "change_eq_to_iff_or_equiv",
    "drop_negation",
    "change_domain",
    "confuse_pointwise_uniform",
)


def _replace_child(parent: dict[str, Any], old_id: str, new_id: str) -> None:
    parent["children"] = [new_id if c == old_id else c for c in parent.get("children") or []]


def generate_mutations(ir: dict[str, Any]) -> list[dict[str, Any]]:
    """Generate all applicable semantic near-miss mutations for `ir`, recording mutated node ID and semantic effect."""
    assert_ir_invariants(ir)
    results: list[dict[str, Any]] = []

    def add_mut(mclass: str, target_nid: str, effect: str, mutated_ir: dict[str, Any]) -> None:
        assert_ir_invariants(mutated_ir)
        results.append(
            {
                "mutation_id": f"{ir['declaration']['name']}::{mclass}::{target_nid}",
                "mutation_class": mclass,
                "mutated_node_id": target_nid,
                "intended_semantic_effect": effect,
                "mutated_ir": mutated_ir,
            }
        )

    nodes = ir["nodes"]

    # 1. drop_hypothesis & 2. reverse_implication on first `implication` node
    for n in nodes:
        if n["kind"] == "implication" and len(n.get("children") or []) == 2:
            nid = n["id"]
            lhs_id, rhs_id = n["children"]

            # 1a. drop_hypothesis: replace `P -> Q` by `Q` at root or parent
            m_drop = copy.deepcopy(ir)
            if m_drop["root_node"] == nid:
                m_drop["root_node"] = rhs_id
                m_drop["declaration"]["type_node"] = rhs_id
            else:
                for pn in m_drop["nodes"]:
                    _replace_child(pn, nid, rhs_id)
            add_mut("drop_hypothesis", nid, "Deleted antecedent hypothesis P from P -> Q.", m_drop)

            # 2. reverse_implication: swap `[P, Q]` -> `[Q, P]` (only when hypothesis binder is not referenced in Q and P != Q)
            if not n.get("binder_ids") and _alpha_canonical_signature(ir, lhs_id) != _alpha_canonical_signature(ir, rhs_id):
                m_rev = copy.deepcopy(ir)
                for mn in m_rev["nodes"]:
                    if mn["id"] == nid:
                        mn["children"] = [rhs_id, lhs_id]
                add_mut("reverse_implication", nid, "Reversed implication direction P -> Q to Q -> P.", m_rev)
            break

    # 3. swap_forall_exists
    nmap_orig = {n["id"]: n for n in nodes}
    for n in nodes:
        if n["kind"] == "forall" and (n.get("payload") or {}).get("product_class") == "universal_quantifier":
            role = (n.get("payload") or {}).get("semantic_role")
            if role == "term_variable" and len(n.get("children") or []) == 2:
                nid = n["id"]
                m_swap = copy.deepcopy(ir)
                for mn in m_swap["nodes"]:
                    if mn["id"] == nid:
                        mn["kind"] = "exists"
                        mn["head_symbol"] = "Exists"
                add_mut("swap_forall_exists", nid, "Swapped universal quantifier (forall) to existential (exists).", m_swap)
                break

    # 12. confuse_pointwise_uniform (`forall x, exists y, P` -> `exists y, forall x, P`)
    for n in nodes:
        if n["kind"] == "forall" and (n.get("payload") or {}).get("product_class") == "universal_quantifier":
            role = (n.get("payload") or {}).get("semantic_role")
            if role == "term_variable" and len(n.get("children") or []) == 2:
                nid = n["id"]
                child_body = nmap_orig.get(n["children"][1], {})
                if child_body.get("kind") == "exists" and len(child_body.get("children") or []) == 2:
                    cid = child_body["id"]
                    outer_bids = set(n.get("binder_ids") or [])
                    inner_bids = child_body.get("binder_ids") or []
                    bmap = {b["id"]: b for b in ir["binders"]}
                    inner_deps = set(bmap.get(inner_bids[0], {}).get("dependency_ids") or []) if inner_bids else set()
                    if not (outer_bids & inner_deps):
                        m_unif = copy.deepcopy(ir)
                        m_nmap = {mn["id"]: mn for mn in m_unif["nodes"]}
                        outer_m = m_nmap[nid]
                        inner_m = m_nmap[cid]
                        outer_dom, inner_dom = outer_m["children"][0], inner_m["children"][0]
                        outer_b, inner_b = list(outer_m.get("binder_ids") or []), list(inner_m.get("binder_ids") or [])
                        outer_name = (outer_m.get("payload") or {}).get("binder_name", "x")
                        inner_name = (inner_m.get("payload") or {}).get("binder_name", "y")

                        outer_m["kind"] = "exists"
                        outer_m["head_symbol"] = "Exists"
                        outer_m["children"][0] = inner_dom
                        outer_m["type_node"] = inner_dom
                        outer_m["binder_ids"] = inner_b
                        outer_m["payload"]["binder_name"] = inner_name

                        inner_m["kind"] = "forall"
                        inner_m["head_symbol"] = None
                        inner_m["children"][0] = outer_dom
                        inner_m["type_node"] = outer_dom
                        inner_m["binder_ids"] = outer_b
                        inner_m["payload"] = {
                            "product_class": "universal_quantifier",
                            "binder_name": outer_name,
                            "semantic_role": "term_variable",
                        }
                        for mb in m_unif["binders"]:
                            if outer_b and mb["id"] == outer_b[0]:
                                mb["scope_node"] = cid
                            elif inner_b and mb["id"] == inner_b[0]:
                                mb["scope_node"] = nid
                        if outer_b and inner_b:
                            idx_o = next(i for i, b in enumerate(m_unif["binders"]) if b["id"] == outer_b[0])
                            idx_i = next(i for i, b in enumerate(m_unif["binders"]) if b["id"] == inner_b[0])
                            m_unif["binders"][idx_o], m_unif["binders"][idx_i] = (
                                m_unif["binders"][idx_i],
                                m_unif["binders"][idx_o],
                            )
                        add_mut(
                            "confuse_pointwise_uniform",
                            nid,
                            "Swapped pointwise forall-exists into uniform exists-forall.",
                            m_unif,
                        )
                        break

    # 4. move_binder_scope (distinct AST from confuse_pointwise_uniform: widen quantifier scope across `->` or `not`:
    # e.g. `(forall x : A, P x) -> Q` ==> `forall x : A, (P x -> Q)`, or `not (exists x : A, P x)` ==> `exists x : A, not (P x)`)
    for n in nodes:
        if n["kind"] == "implication" and not n.get("binder_ids") and len(n.get("children") or []) == 2:
            imp_id = n["id"]
            lhs_node = nmap_orig.get(n["children"][0], {})
            rhs_id = n["children"][1]
            if (
                lhs_node.get("kind") in {"forall", "exists"}
                and (
                    lhs_node.get("kind") == "exists"
                    or (
                        (lhs_node.get("payload") or {}).get("product_class") == "universal_quantifier"
                        and (lhs_node.get("payload") or {}).get("semantic_role") == "term_variable"
                    )
                )
                and len(lhs_node.get("children") or []) == 2
            ):
                q_id = lhs_node["id"]
                dom_id, q_body_id = lhs_node["children"]
                m_scope = copy.deepcopy(ir)
                m_nmap = {mn["id"]: mn for mn in m_scope["nodes"]}
                # Replace `imp_id` at parent/root with `q_id`, and make `imp_id` (`q_body -> rhs`) the body of `q_id`!
                if m_scope["root_node"] == imp_id:
                    m_scope["root_node"] = q_id
                    m_scope["declaration"]["type_node"] = q_id
                else:
                    for pn in m_scope["nodes"]:
                        if pn["id"] != q_id:
                            _replace_child(pn, imp_id, q_id)
                m_nmap[imp_id]["children"] = [q_body_id, rhs_id]
                m_nmap[q_id]["children"] = [dom_id, imp_id]
                add_mut(
                    "move_binder_scope",
                    q_id,
                    f"Widened {lhs_node['kind']} binder scope across implication boundary ((Q x -> R) vs Q x (.. -> R)).",
                    m_scope,
                )
                break
        elif n["kind"] == "not" and len(n.get("children") or []) == 1:
            not_id = n["id"]
            inner = nmap_orig.get(n["children"][0], {})
            if inner.get("kind") in {"forall", "exists"} and len(inner.get("children") or []) == 2:
                q_id = inner["id"]
                dom_id, q_body_id = inner["children"]
                m_scope = copy.deepcopy(ir)
                m_nmap = {mn["id"]: mn for mn in m_scope["nodes"]}
                if m_scope["root_node"] == not_id:
                    m_scope["root_node"] = q_id
                    m_scope["declaration"]["type_node"] = q_id
                else:
                    for pn in m_scope["nodes"]:
                        if pn["id"] != q_id:
                            _replace_child(pn, not_id, q_id)
                m_nmap[not_id]["children"] = [q_body_id]
                m_nmap[q_id]["children"] = [dom_id, not_id]
                add_mut(
                    "move_binder_scope",
                    q_id,
                    f"Moved {inner['kind']} binder outside negation scope boundary.",
                    m_scope,
                )
                break

    for n in nodes:
        if n["kind"] == "exists" and len(n.get("children") or []) == 2 and not any(r["mutation_class"] == "swap_forall_exists" for r in results):
            nid = n["id"]
            m_swap = copy.deepcopy(ir)
            for mn in m_swap["nodes"]:
                if mn["id"] == nid:
                    mn["kind"] = "forall"
                    mn["head_symbol"] = None
                    mn["payload"] = {
                        **(mn.get("payload") or {}),
                        "product_class": "universal_quantifier",
                        "semantic_role": "term_variable",
                    }
            add_mut("swap_forall_exists", nid, "Swapped existential quantifier (exists) to universal (forall).", m_swap)
            break

    # 5. weaken_or_strengthen_relation & 6. reverse_relation
    for n in nodes:
        if n["kind"] == "relation" and n.get("head_symbol") in {"LT.lt", "LE.le", "GT.gt", "GE.ge"} and len(n.get("children") or []) == 2:
            nid = n["id"]
            head = n["head_symbol"]
            flipped_strength = {
                "LT.lt": "LE.le",
                "LE.le": "LT.lt",
                "GT.gt": "GE.ge",
                "GE.ge": "GT.gt",
            }[head]
            m_str = copy.deepcopy(ir)
            for mn in m_str["nodes"]:
                if mn["id"] == nid:
                    mn["head_symbol"] = flipped_strength
            add_mut("weaken_or_strengthen_relation", nid, f"Changed order strictness {head} -> {flipped_strength}.", m_str)

            if _alpha_canonical_signature(ir, n["children"][0]) != _alpha_canonical_signature(ir, n["children"][1]):
                m_rev_rel = copy.deepcopy(ir)
                for mn in m_rev_rel["nodes"]:
                    if mn["id"] == nid:
                        mn["children"] = [mn["children"][1], mn["children"][0]]
                add_mut("reverse_relation", nid, f"Reversed order arguments on {head}.", m_rev_rel)
            break

    # 7. reverse_composition (on Function.comp, HSub.hSub, HDiv.hDiv, or HAppend.hAppend)
    for n in nodes:
        if (
            n["kind"] == "application"
            and n.get("head_symbol") in {"Function.comp", "HSub.hSub", "Sub.sub", "HDiv.hDiv", "Div.div", "HAppend.hAppend"}
            and len(n.get("children") or []) == 2
            and _alpha_canonical_signature(ir, n["children"][0]) != _alpha_canonical_signature(ir, n["children"][1])
        ):
            nid = n["id"]
            m_comp = copy.deepcopy(ir)
            for mn in m_comp["nodes"]:
                if mn["id"] == nid:
                    mn["children"] = [mn["children"][1], mn["children"][0]]
            add_mut("reverse_composition", nid, f"Reversed argument order of {n['head_symbol']}.", m_comp)
            break

    # 8. change_mem_to_subset (`membership` <-> `subset`)
    for n in nodes:
        if n["kind"] in {"membership", "subset"} and len(n.get("children") or []) == 2:
            nid = n["id"]
            new_kind = "subset" if n["kind"] == "membership" else "membership"
            new_head = "HasSubset.Subset" if new_kind == "subset" else "Membership.mem"
            m_mem = copy.deepcopy(ir)
            for mn in m_mem["nodes"]:
                if mn["id"] == nid:
                    mn["kind"] = new_kind
                    mn["head_symbol"] = new_head
            add_mut("change_mem_to_subset", nid, f"Changed {n['kind']} to {new_kind}.", m_mem)
            break

    # 9. change_eq_to_iff_or_equiv (`equality` <-> `iff`)
    for n in nodes:
        if n["kind"] in {"equality", "iff"} and len(n.get("children") or []) == 2:
            nid = n["id"]
            new_kind = "iff" if n["kind"] == "equality" else "equality"
            new_head = "Iff" if new_kind == "iff" else "Eq"
            m_eq = copy.deepcopy(ir)
            for mn in m_eq["nodes"]:
                if mn["id"] == nid:
                    mn["kind"] = new_kind
                    mn["head_symbol"] = new_head
            add_mut("change_eq_to_iff_or_equiv", nid, f"Changed {n['kind']} to {new_kind}.", m_eq)
            break

    # 10. drop_negation (`not(P)` -> `P` or `Ne` -> `equality`)
    for n in nodes:
        if n["kind"] == "not" and len(n.get("children") or []) == 1:
            nid = n["id"]
            inner_id = n["children"][0]
            m_neg = copy.deepcopy(ir)
            if m_neg["root_node"] == nid:
                m_neg["root_node"] = inner_id
                m_neg["declaration"]["type_node"] = inner_id
            else:
                for pn in m_neg["nodes"]:
                    _replace_child(pn, nid, inner_id)
            add_mut("drop_negation", nid, "Dropped logical negation operator.", m_neg)
            break
        if n["kind"] == "relation" and n.get("head_symbol") == "Ne" and len(n.get("children") or []) == 2:
            nid = n["id"]
            m_neg = copy.deepcopy(ir)
            for mn in m_neg["nodes"]:
                if mn["id"] == nid:
                    mn["kind"] = "equality"
                    mn["head_symbol"] = "Eq"
            add_mut("drop_negation", nid, "Dropped inequality negation (Ne -> Eq).", m_neg)
            break

    # 11. change_domain (`Nat` <-> `Int` on explicit binder carrier domain node)
    explicit_domain_ids = {
        b["type_node"]
        for b in (ir.get("binders") or [])
        if b.get("binder_kind") == "explicit" and b.get("type_node")
    }
    for n in nodes:
        if n["id"] in explicit_domain_ids and n["kind"] == "constant" and n.get("head_symbol") in {"Nat", "Int"}:
            nid = n["id"]
            new_ty = "Int" if n["head_symbol"] == "Nat" else "Nat"
            m_dom = copy.deepcopy(ir)
            for mn in m_dom["nodes"]:
                if mn["id"] == nid:
                    mn["head_symbol"] = new_ty
            add_mut("change_domain", nid, f"Changed carrier domain {n['head_symbol']} -> {new_ty}.", m_dom)
            break

    return results
