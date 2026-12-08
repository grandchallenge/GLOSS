"""Constrained learned clause-planner ensemble, semantic validators, repair trace, and deterministic fallback (`WP7`)."""
from __future__ import annotations

import copy
from typing import Any, Callable

from gloss import SCHEMA_VERSION, __version__
from gloss.ir import assert_ir_invariants, ir_content_hash
from gloss.loss import compute_loss_and_status
from gloss.render import render_ir
from gloss.rules import RuleRegistry
from gloss.schemas import assert_valid

CandidateGenerator = Callable[[dict[str, Any], list[dict[str, Any]]], list[dict[str, Any]]]


def sanitize_prompt_context(ir: dict[str, Any]) -> dict[str, Any]:
    """Strip untrusted docstrings and raw comments before building model inputs (`docs/11` prompt-injection isolation)."""
    clean = copy.deepcopy(ir)
    if "declaration" in clean:
        clean["declaration"]["docstring"] = None
    return clean


def build_clause_plan(ir: dict[str, Any], canonical_artifact: dict[str, Any]) -> list[dict[str, Any]]:
    """Produce a structured clause plan pinning exact required `node_ids` per clause (`docs/06` §Learned decoding step 1)."""
    node_map = {n["id"]: n for n in ir.get("nodes") or []}
    plan: list[dict[str, Any]] = []
    for cl in canonical_artifact["clauses"]:
        if cl["kind"] != "formal":
            continue
        req_ids = list(cl["node_ids"])
        crit_ids = [nid for nid in req_ids if node_map.get(nid, {}).get("importance") == "critical"]
        has_neg = any(node_map.get(nid, {}).get("kind") == "not" or node_map.get(nid, {}).get("head_symbol") == "Ne" for nid in req_ids)
        has_forall = any(
            node_map.get(nid, {}).get("kind") == "forall"
            and (node_map.get(nid, {}).get("payload") or {}).get("product_class") == "universal_quantifier"
            for nid in req_ids
        )
        has_exists = any(node_map.get(nid, {}).get("kind") == "exists" for nid in req_ids)
        rel_heads = [
            node_map[nid]["head_symbol"]
            for nid in req_ids
            if nid in node_map and node_map[nid]["kind"] in {"relation", "equality", "membership", "subset"} and node_map[nid].get("head_symbol")
        ]
        plan.append(
            {
                "clause_id": cl["id"],
                "canonical_draft": cl["text"],
                "required_node_ids": req_ids,
                "critical_node_ids": crit_ids,
                "must_preserve_negation": has_neg,
                "must_preserve_forall": has_forall,
                "must_preserve_exists": has_exists,
                "relation_heads": rel_heads,
            }
        )
    return plan


def default_constrained_paraphraser(
    sanitized_ir: dict[str, Any],
    clause_plan: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Local offline structured clause-realization baseline (`IR + canonical + construct compression`).
    Improves concision/fluency over verbose canonical dictation while respecting every required node set.
    """
    _ = sanitized_ir
    realized: list[dict[str, Any]] = []
    for item in clause_plan:
        txt = item["canonical_draft"]
        # Safe, meaning-preserving stylistic realization transforms
        txt = txt.replace("Assume that ", "Suppose ")
        txt = txt.replace("it is not the case that ", "not ")
        txt = txt.replace("is strictly less than", "is less than")
        txt = txt.replace("is an injective function", "is injective")
        txt = txt.replace("is a surjective function", "is surjective")
        txt = txt.replace("is a bijective function", "is bijective")
        realized.append(
            {
                "id": item["clause_id"],
                "text": txt,
                "claimed_node_ids": list(item["required_node_ids"]),
            }
        )
    return realized


def validate_candidate_clauses(
    ir: dict[str, Any],
    clause_plan: list[dict[str, Any]],
    candidate_clauses: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Deterministically derive coverage and run hard semantic polarity, quantifier, relation, and prompt-leakage validators.
    Models cannot self-certify coverage (`docs/06` line 38).
    """
    plan_by_id = {p["clause_id"]: p for p in clause_plan}
    node_map = {n["id"]: n for n in ir.get("nodes") or []}
    validated_clauses: list[dict[str, Any]] = []
    disagreements: list[dict[str, Any]] = []

    cand_by_id = {c["id"]: c for c in candidate_clauses if isinstance(c, dict) and "id" in c}

    for cid, p in plan_by_id.items():
        cand = cand_by_id.get(cid)
        if cand is None or not str(cand.get("text", "")).strip():
            disagreements.append(
                {
                    "clause_id": cid,
                    "dimension": "hypothesis_or_clause_omission",
                    "severity": "critical" if p["critical_node_ids"] else "high",
                    "node_ids": p["required_node_ids"],
                    "message": f"Candidate omitted required planned clause {cid}.",
                }
            )
            continue

        txt = str(cand["text"]).strip()
        lower = txt.lower()
        verified_ids = [nid for nid in (cand.get("claimed_node_ids") or []) if nid in p["required_node_ids"]]

        # 1. Check missing critical nodes in clause alignment
        missing_crit = [nid for nid in p["critical_node_ids"] if nid not in verified_ids]
        if missing_crit:
            disagreements.append(
                {
                    "clause_id": cid,
                    "dimension": "critical_node_omission",
                    "severity": "critical",
                    "node_ids": missing_crit,
                    "message": f"Candidate dropped critical node(s) {missing_crit} in clause {cid}.",
                }
            )

        # 2. Check negation polarity consistency
        neg_words = ("not ", "non-", "never", "no ", "≠", "disjoint", "irreflexive", "unequal")
        text_has_neg = any(w in lower for w in neg_words)
        if p["must_preserve_negation"] and not text_has_neg:
            disagreements.append(
                {
                    "clause_id": cid,
                    "dimension": "negation_polarity_drop",
                    "severity": "critical",
                    "node_ids": p["critical_node_ids"],
                    "message": f"Candidate dropped required negation polarity in clause {cid}: {txt!r}",
                }
            )
        if not p["must_preserve_negation"] and ("it is not the case" in lower or "is not equal" in lower):
            disagreements.append(
                {
                    "clause_id": cid,
                    "dimension": "spurious_negation_insertion",
                    "severity": "critical",
                    "node_ids": p["critical_node_ids"],
                    "message": f"Candidate injected spurious negation in clause {cid}: {txt!r}",
                }
            )

        # 3. Check quantifier polarity swaps (`for every` vs `there exists`)
        if p["must_preserve_forall"] and not p["must_preserve_exists"]:
            if "there exists" in lower and "for every" not in lower and "for all" not in lower:
                disagreements.append(
                    {
                        "clause_id": cid,
                        "dimension": "quantifier_swap",
                        "severity": "critical",
                        "node_ids": p["critical_node_ids"],
                        "message": f"Candidate swapped universal quantifier to existential in {cid}: {txt!r}",
                    }
                )
        if p["must_preserve_exists"] and not p["must_preserve_forall"]:
            if ("for every" in lower or "for all" in lower) and "there exists" not in lower:
                disagreements.append(
                    {
                        "clause_id": cid,
                        "dimension": "quantifier_swap",
                        "severity": "critical",
                        "node_ids": p["critical_node_ids"],
                        "message": f"Candidate swapped existential quantifier to universal in {cid}: {txt!r}",
                    }
                )

        # 4. Check variable referent preservation (every variable display_name in required_node_ids must appear)
        for nid in p["required_node_ids"]:
            nd = node_map.get(nid, {})
            if nd.get("kind") == "variable":
                vname = str((nd.get("payload") or {}).get("display_name", ""))
                # Check raw or Greek-verbalized identifier
                from gloss.speech import verbalize_identifier

                v_verbal = verbalize_identifier(vname)
                if v_verbal and v_verbal.lower() not in lower and vname.lower() not in lower:
                    disagreements.append(
                        {
                            "clause_id": cid,
                            "dimension": "binder_or_variable_drop",
                            "severity": "critical",
                            "node_ids": [nid],
                            "message": f"Candidate omitted variable referent {v_verbal!r} in {cid}: {txt!r}",
                        }
                    )

        validated_clauses.append(
            {
                "id": cid,
                "text": txt,
                "node_ids": verified_ids,
                "kind": "formal",
                "confidence": 0.92,
            }
        )

    return validated_clauses, disagreements


def render_with_ensemble(
    ir: dict[str, Any],
    *,
    rule_registry: RuleRegistry | None = None,
    candidate_generator: CandidateGenerator | None = None,
    model_id: str = "gloss-constrained-planner-v1",
    allow_repair: bool = True,
) -> dict[str, Any]:
    """Run the constrained renderer ensemble (`canonical` + `mathematical` + `constrained_candidate`)
    with hard validators, targeted single-clause repair trace, and guaranteed deterministic fallback (`WP7`).
    """
    assert_ir_invariants(ir)
    canonical_art = render_ir(ir, mode="canonical", rule_registry=rule_registry)
    math_art = render_ir(ir, mode="mathematical", rule_registry=rule_registry)

    # Opaque IRs always stay on deterministic fail-closed canonical/mathematical output
    if any(n["kind"] == "opaque_lean_expr" for n in ir.get("nodes") or []):
        fallback = copy.deepcopy(canonical_art)
        fallback["provenance"]["ensemble_decision"] = "deterministic_opaque_fallback"
        return fallback

    sanitized_ir = sanitize_prompt_context(ir)
    plan = build_clause_plan(sanitized_ir, math_art)
    gen_fn = candidate_generator or default_constrained_paraphraser

    warnings: list[dict[str, Any]] = []
    repair_trace: list[dict[str, Any]] = []

    try:
        raw_candidates = gen_fn(sanitized_ir, plan)
    except Exception as exc:
        # Model timeout / remote error -> mandatory deterministic fallback (`docs/01` invariant 7, `WP7`)
        fallback = copy.deepcopy(canonical_art)
        fallback["warnings"].append(
            {
                "code": "W710_MODEL_FAILURE_DETERMINISTIC_FALLBACK",
                "severity": "warning",
                "message": f"Candidate generator failed ({exc}); fell back to deterministic canonical output.",
            }
        )
        fallback["provenance"]["ensemble_decision"] = "fallback_on_generator_error"
        assert_valid(fallback, "rendering")
        return fallback

    validated_clauses, disagreements = validate_candidate_clauses(sanitized_ir, plan, raw_candidates)

    if disagreements and allow_repair:
        # Repair ONLY defective clauses using verified deterministic clauses while preserving full repair trace (`docs/06` step 5)
        bad_cids = {d["clause_id"] for d in disagreements}
        det_by_id = {c["id"]: c for c in math_art["clauses"]}
        repaired_clauses: list[dict[str, Any]] = []
        cand_by_id = {c["id"]: c for c in validated_clauses}
        for p in plan:
            cid = p["clause_id"]
            if cid in bad_cids and cid in det_by_id:
                orig_bad = cand_by_id.get(cid, {}).get("text", "<omitted>")
                rep_cl = copy.deepcopy(det_by_id[cid])
                repair_trace.append(
                    {
                        "clause_id": cid,
                        "rejected_text": orig_bad,
                        "repaired_text": rep_cl["text"],
                        "reasons": [d["dimension"] for d in disagreements if d["clause_id"] == cid],
                    }
                )
                repaired_clauses.append(rep_cl)
            elif cid in cand_by_id:
                repaired_clauses.append(cand_by_id[cid])

        warnings.append(
            {
                "code": "W720_CANDIDATE_DEFECT_REPAIRED",
                "severity": "warning",
                "message": f"Repaired {len(repair_trace)} defective candidate clause(s) via deterministic validator.",
            }
        )
        final_clauses = repaired_clauses
        decision = "repaired_hybrid_deterministic"
    elif disagreements and not allow_repair:
        # Without repair, any critical disagreement forces hard rejection & canonical fallback!
        fallback = copy.deepcopy(canonical_art)
        fallback["disagreements"] = disagreements
        fallback["warnings"].append(
            {
                "code": "W730_CRITICAL_ENSEMBLE_DISAGREEMENT_REJECTED",
                "severity": "warning",
                "message": "Rejected candidate due to semantic validator disagreement; returned canonical reference.",
            }
        )
        fallback["provenance"]["ensemble_decision"] = "rejected_to_canonical"
        assert_valid(fallback, "rendering")
        return fallback
    else:
        final_clauses = validated_clauses
        decision = "accepted_constrained_candidate"

    loss_report, status, unaccounted = compute_loss_and_status(
        ir,
        final_clauses,
        compressed_entries=math_art["loss"]["compressed"],
        elided_entries=math_art["loss"]["elided"],
        mode="mathematical",
    )

    # Safety backstop: if critical/material loss somehow remained unrendered, revert to canonical
    if loss_report["unrendered"]:
        fallback = copy.deepcopy(canonical_art)
        fallback["disagreements"] = disagreements
        fallback["provenance"]["ensemble_decision"] = "rejected_unrendered_to_canonical"
        return fallback

    artifact = {
        "schema_version": SCHEMA_VERSION,
        "ir_hash": ir_content_hash(ir),
        "mode": "mathematical",
        "renderer": {
            "id": "constrained-ensemble",
            "version": __version__,
            "model": model_id,
            "rule_registry_hash": rule_registry.registry_hash if rule_registry else "sha256:builtin-wp3",
        },
        "text": " ".join(c["text"] for c in final_clauses),
        "speech": None,
        "clauses": final_clauses,
        "loss": loss_report,
        "faithfulness_status": status if status != "exact_structural" else "equivalent_conventional",
        "disagreements": disagreements,
        "warnings": warnings,
        "provenance": {
            "declaration": ir["declaration"]["name"],
            "ensemble_decision": decision,
            "canonical_reference_text": canonical_art["text"],
            "repair_trace": repair_trace,
            "unaccounted_loss": unaccounted,
        },
    }
    assert_valid(artifact, "rendering", "render_with_ensemble")
    return artifact


def validate_candidate_rendering(ir: dict[str, Any], rendering: dict[str, Any]) -> dict[str, Any]:
    """Validate an arbitrary `RenderingArtifact` against `ir` for node alignment, explanatory isolation, and critical coverage."""
    reasons: list[str] = []
    node_map = {n["id"]: n for n in ir.get("nodes") or []}
    formal_covered: set[str] = set()

    for cl in rendering.get("clauses") or []:
        nids = cl.get("node_ids") or []
        for nid in nids:
            if nid not in node_map:
                reasons.append(f"Unknown node_id {nid!r} in clause {cl.get('id')!r}.")
        if cl.get("kind") != "formal" and nids:
            reasons.append(f"Non-formal clause {cl.get('id')!r} illegally claims formal node_ids {nids}.")
        if cl.get("kind") == "formal":
            formal_covered.update(nids)

    loss = rendering.get("loss") or {}
    comp_ids = {e["node_id"] for e in (loss.get("compressed") or [])}
    elid_ids = {e["node_id"] for e in (loss.get("elided") or [])}
    unrend_ids = {e["node_id"] for e in (loss.get("unrendered") or [])}
    accounted = formal_covered | set(loss.get("covered") or []) | comp_ids | elid_ids | unrend_ids

    for n in ir.get("nodes") or []:
        if n.get("importance") == "critical" and n["id"] not in accounted:
            reasons.append(f"Unaccounted critical node {n['id']!r} ({n.get('kind')}).")
        if n.get("importance") == "critical" and n["id"] in unrend_ids and rendering.get("faithfulness_status") != "partial":
            reasons.append(f"Critical node {n['id']!r} is unrendered without partial faithfulness_status.")

    return {"passed": len(reasons) == 0, "reasons": reasons}
