"""Constrained learned clause-planner ensemble, hard text-grounded semantic validators, repair trace, and deterministic fallback (`WP7`)."""
from __future__ import annotations

import copy
import re
from typing import Any, Callable

from gloss import SCHEMA_VERSION, __version__
from gloss.ir import assert_ir_invariants, ir_content_hash
from gloss.loss import compute_loss_and_status
from gloss.render import render_ir
from gloss.rules import RuleRegistry
from gloss.schemas import assert_valid
from gloss.speech import verbalize_identifier

CandidateGenerator = Callable[[dict[str, Any], list[dict[str, Any]]], list[dict[str, Any]]]

_WORD_TOKEN_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_']*")

# Closed whitelist of controlled & conventional mathematical English function/domain words
CONTROLLED_ENGLISH_VOCABULARY: frozenset[str] = frozenset(
    w.lower()
    for w in (
        "a", "an", "and", "any", "applied", "apply", "arbitrary", "are", "argument", "arguments",
        "as", "associate", "associative", "assume", "assuming", "at", "be", "belongs", "belong",
        "between", "bijection", "bijective", "binary", "boolean", "both", "bound", "bounded",
        "by", "capital", "carrier", "case", "cases", "class", "closed", "codomain", "coerced",
        "coercion", "collection", "commutative", "commute", "commutes", "complement", "composed",
        "composition", "concatenated", "concatenation", "conclusion", "condition", "conjunction",
        "constant", "constraint", "contained", "contains", "contradiction", "correspondence",
        "data", "default", "define", "defined", "definition", "denote", "dependent", "difference",
        "disjoint", "disjunction", "divides", "divided", "divisible", "division", "domain", "each",
        "either", "element", "elements", "empty", "equipped", "equal", "equality", "equals",
        "equivalence", "equivalent", "even", "every", "exist", "exists", "existential", "false",
        "family", "filter", "finite", "first", "fix", "fixed", "for", "from", "function",
        "functions", "given", "greater", "group", "has", "head", "heterogeneous", "hold", "holds",
        "hypothesis", "idempotent", "identity", "if", "iff", "image", "implication", "implies",
        "in", "increasing", "index", "inductive", "inequality", "infimum", "inhabited",
        "injection", "injective", "input", "instance", "integer", "integers", "intersection",
        "into", "inverse", "involution", "involutive", "irreflexive", "is", "it", "its", "kernel",
        "least", "left", "length", "less", "let", "linear", "linearly", "list", "lowercase",
        "map", "mapping", "maps", "maximum", "member", "membership", "minimum", "minus", "modulo",
        "monoid", "monotone", "most", "multiplication", "multiplicative", "multiplied", "natural",
        "negated", "negation", "negative", "never", "nil", "no", "non", "none", "nonempty",
        "nonnegative", "not", "number", "numbers", "object", "odd", "of", "on", "one", "only",
        "onto", "operation", "operator", "option", "or", "order", "ordered", "over", "pair",
        "parameter", "partial", "partially", "point", "pointwise", "positive", "power",
        "predicate", "predicates", "preimage", "preorder", "preordered", "preserved", "preserves",
        "prime", "product", "projection", "proof", "prop", "proper", "property", "proposition",
        "propositions", "quotient", "range", "rational", "real", "reflexive", "relation",
        "relations", "remainder", "respect", "restricted", "restriction", "result", "reverse",
        "right", "ring", "same", "satisfies", "satisfy", "satisfying", "scalar", "second",
        "semiconjugates", "semigroup", "sequence", "set", "sets", "signature", "singleton",
        "size", "some", "sort", "squared", "strict", "strictly", "structure", "subcollection",
        "subgroup", "subset", "subtraction", "successor", "such", "sum", "suppose", "supremum",
        "surjection", "surjective", "symmetric", "tail", "term", "than", "that", "the", "then",
        "there", "therefore", "times", "to", "total", "transitive", "true", "truth", "tuple",
        "two", "type", "typeclass", "types", "unary", "under", "unequal", "uniform", "union",
        "unique", "uniquely", "unit", "universal", "universe", "upper", "value", "variable",
        "variables", "vector", "whenever", "where", "which", "with", "witness", "zero",
        "additive", "antitone", "biconjugates", "cubic", "decreasing",
    )
)

SPURIOUS_NEGATION_PATTERNS = (
    re.compile(r"\bnot\b", re.I),
    re.compile(r"\bno\b", re.I),
    re.compile(r"\bnever\b", re.I),
    re.compile(r"\bunequal\b", re.I),
    re.compile(r"\birreflexive\b", re.I),
    re.compile(r"\bdisjoint\b", re.I),
    re.compile(r"\bnon-", re.I),
    re.compile(r"≠|!="),
)

RELATION_CUES: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    # head -> (required_positive_cues_any, forbidden_conflicting_cues)
    "LT.lt": (("less than", "<"), ("less than or equal", "greater than", "at most", "at least", "<=", "≤", ">", "≥")),
    "LE.le": (("less than or equal", "at most", "<=", "≤"), ("strictly less than", "greater than", ">", "≥")),
    "GT.gt": (("greater than", ">"), ("greater than or equal", "less than", "at least", "at most", ">=", "≥", "<", "≤")),
    "GE.ge": (("greater than or equal", "at least", ">=", "≥"), ("strictly greater than", "less than", "<", "≤")),
    "Ne": (("not equal", "unequal", "distinct", "≠", "!="), ()),
    "Dvd.dvd": (("divides", "divisible", "∣"), ()),
}


def sanitize_prompt_context(ir: dict[str, Any]) -> dict[str, Any]:
    """Strip untrusted docstrings and raw comments before building model inputs (`docs/11` prompt-injection isolation)."""
    clean = copy.deepcopy(ir)
    if "declaration" in clean:
        clean["declaration"]["docstring"] = None
    return clean


def _has_word_or_ident(text: str, ident: str) -> bool:
    """Case-aware word-boundary identifier check so single-letter variables ('a', 'x') never match inside English words."""
    if not ident:
        return True
    pat = re.compile(rf"(?<![A-Za-z0-9_']){re.escape(ident)}(?![A-Za-z0-9_'])")
    return pat.search(text) is not None


def _collect_grounded_identifiers(ir: dict[str, Any]) -> set[str]:
    """Collect all legitimate identifier tokens grounded in `ir` binders, symbols, literals, and declaration name."""
    grounded: set[str] = set()

    decl_name = str((ir.get("declaration") or {}).get("name") or "")
    for part in decl_name.replace(".", " ").split():
        grounded.add(part)
        grounded.update(_WORD_TOKEN_RE.findall(part))

    for b in ir.get("binders") or []:
        for key in ("display_name", "original_name"):
            val = str(b.get(key) or "").strip()
            if val:
                grounded.add(val)
                v_verb = verbalize_identifier(val)
                grounded.add(v_verb)
                grounded.update(_WORD_TOKEN_RE.findall(v_verb))

    for sym in ir.get("symbols") or []:
        for key in ("qualified_name", "short_name"):
            val = str(sym.get(key) or "").strip()
            if val:
                for seg in val.split("."):
                    grounded.add(seg)
                    v_verb = verbalize_identifier(seg)
                    grounded.update(_WORD_TOKEN_RE.findall(v_verb))

    for n in ir.get("nodes") or []:
        head = str(n.get("head_symbol") or "").strip()
        if head:
            for seg in head.split("."):
                grounded.add(seg)
                grounded.update(_WORD_TOKEN_RE.findall(verbalize_identifier(seg)))
        pay = n.get("payload") or {}
        for pkey in ("display_name", "binder_name", "target_type", "field", "value", "head_display_name"):
            pval = str(pay.get(pkey) or "").strip()
            if pval:
                grounded.add(pval)
                grounded.update(_WORD_TOKEN_RE.findall(verbalize_identifier(pval)))

    return {g.lower() for g in grounded if g}


def _node_present_in_text(node: dict[str, Any], text: str, *, clause_has_neg: bool) -> bool:
    """Deterministically verify whether `node`'s semantic operator/referent is actually realized in `text`.
    Models NEVER self-certify node coverage via `claimed_node_ids` (`docs/06` line 38, `WP7`).
    """
    kind = node.get("kind")
    head = str(node.get("head_symbol") or "")
    pay = node.get("payload") or {}
    lower = text.lower()

    if kind == "variable":
        vname = str(pay.get("display_name") or "")
        v_verb = verbalize_identifier(vname)
        return _has_word_or_ident(text, vname) or _has_word_or_ident(text, v_verb)

    if kind == "literal":
        val = str(pay.get("value") or "")
        return bool(re.search(rf"(?<![A-Za-z0-9_]){re.escape(val)}(?![A-Za-z0-9_])", text))

    if kind == "sort":
        fam = pay.get("sort_family", "Type")
        if fam == "Prop":
            return any(w in lower for w in ("prop", "proposition", "propositions", "predicate", "predicates", "relation", "relations"))
        return any(w in lower for w in ("type", "types", "group", "monoid", "semigroup"))

    if kind == "not":
        return any(p.search(text) is not None for p in SPURIOUS_NEGATION_PATTERNS)

    if kind == "implication":
        return any(w in lower for w in ("if ", "then", "implies", "assume", "suppose", "whenever", "->", "→"))

    if kind == "iff":
        return any(w in lower for w in ("if and only if", "iff", "equivalent", "<->", "↔"))

    if kind == "and":
        return any(w in lower for w in (" and ", "both ", "∧"))

    if kind == "or":
        if "less than or equal" in lower or "greater than or equal" in lower:
            stripped = lower.replace("less than or equal", "").replace("greater than or equal", "")
            return any(w in stripped for w in (" or ", "either ", "∨"))
        return any(w in lower for w in (" or ", "either ", "∨"))

    if kind == "forall":
        pcls = pay.get("product_class", "universal_quantifier")
        if pcls == "function_type":
            return any(w in lower for w in ("to ", "function", "functions", "predicate", "predicates", "relation", "relations", "->", "→"))
        if pcls == "instance_assumption":
            return any(w in lower for w in ("group", "monoid", "semigroup", "order", "ordered", "inhabited", "nonempty", "typeclass", "structure"))
        bname = str(pay.get("binder_name") or "")
        b_verb = verbalize_identifier(bname) if bname else ""
        binder_ok = True if not bname or pcls == "instance_assumption" else (_has_word_or_ident(text, bname) or _has_word_or_ident(text, b_verb))
        quant_ok = any(w in lower for w in ("for every", "for all", "every ", "each ", "any ", "let ", "assume", "suppose", "dependent product", "∀"))
        return binder_ok and quant_ok

    if kind == "exists":
        bname = str(pay.get("binder_name") or "")
        b_verb = verbalize_identifier(bname) if bname else ""
        binder_ok = True if not bname else (_has_word_or_ident(text, bname) or _has_word_or_ident(text, b_verb))
        return binder_ok and any(w in lower for w in ("there exists", "exists ", "exist ", "for some ", "∃"))

    if kind == "equality":
        if not clause_has_neg and ("not equal" in lower or "unequal" in lower or "≠" in text or "!=" in text):
            return False
        return any(w in lower for w in ("equals", "equal to", "is equal", "same as")) or bool(re.search(r"(?<![<>!≠])=(?!=)", text))

    if kind == "membership":
        if "subset" in lower and not any(w in lower for w in ("belongs to", "element of", "elements of", "member of", " in ", "∈")):
            return False
        return any(w in lower for w in ("belongs to", "belong to", "element of", "elements of", "member of", " in ", "∈"))

    if kind == "subset":
        return any(w in lower for w in ("subset", "contained in", "⊆", "⊂"))

    if kind == "relation":
        if head in RELATION_CUES:
            pos_cues, bad_cues = RELATION_CUES[head]
            if any(b in lower or b in text for b in bad_cues):
                return False
            return any(c in lower or c in text for c in pos_cues)
        short = head.split(".")[-1]
        return _has_word_or_ident(text, short) or (verbalize_identifier(short).lower() in lower)

    if kind == "coercion":
        return any(w in lower for w in ("coerced", "cast", "viewed as", ":"))

    if kind == "lambda":
        return any(w in lower for w in ("mapping", "maps", "function", "fun ", "=>", "↦"))

    if kind == "let":
        return "let " in lower

    if kind == "tuple":
        return any(w in lower for w in ("pair", "tuple", ","))

    if kind == "projection":
        return any(w in lower for w in ("projection", "first", "second", ".1", ".2", "fst", "snd"))

    if kind in {"application", "constructor", "constant"}:
        if pay.get("higher_order"):
            return True  # head variable and argument variables are checked by their child variable nodes
        op_cues: dict[str, tuple[str, ...]] = {
            "HAdd.hAdd": ("plus", "sum", "+"),
            "Add.add": ("plus", "sum", "+"),
            "HSub.hSub": ("minus", "difference", "-"),
            "Sub.sub": ("minus", "difference", "-"),
            "HMul.hMul": ("times", "product", "multiplied", "*"),
            "Mul.mul": ("times", "product", "multiplied", "*"),
            "HDiv.hDiv": ("divided", "quotient", "/"),
            "Div.div": ("divided", "quotient", "/"),
            "HPow.hPow": ("power", "squared", "^"),
            "Pow.pow": ("power", "squared", "^"),
            "Inv.inv": ("inverse", "⁻¹", "^-1"),
            "Neg.neg": ("negation", "negative", "-"),
            "Function.comp": ("composition", "composed", "∘"),
            "Function.Injective": ("injective", "one-to-one"),
            "Function.Surjective": ("surjective", "onto"),
            "Function.Bijective": ("bijective", "correspondence"),
            "Monotone": ("monotone", "order-preserving", "increasing"),
            "HAppend.hAppend": ("append", "concatenat", "++"),
            "List.cons": ("cons", "prepended", "::"),
            "List.nil": ("empty list", "nil", "[]"),
            "Nat.succ": ("successor", "plus 1", "+ 1"),
            "True": ("truth", "true"),
            "False": ("contradiction", "false"),
            "Nat": ("nat", "natural"),
            "Int": ("int", "integer"),
            "Bool": ("bool", "boolean"),
            "Group": ("group",),
            "CommGroup": ("commutative group", "abelian group"),
            "AddGroup": ("additive group",),
            "AddCommGroup": ("additive commutative group",),
            "Monoid": ("monoid",),
            "CommMonoid": ("commutative monoid",),
            "Semigroup": ("semigroup",),
            "CommSemigroup": ("commutative semigroup",),
            "Preorder": ("preorder", "preordered"),
            "PartialOrder": ("partial order", "partially ordered"),
            "LinearOrder": ("linear order", "linearly ordered"),
            "Inhabited": ("inhabited", "default"),
            "Nonempty": ("nonempty",),
        }
        if head in op_cues:
            return any(c in lower or c in text for c in op_cues[head])
        if head:
            short = head.split(".")[-1]
            short_v = verbalize_identifier(short).lower()
            words = [w for w in _WORD_TOKEN_RE.findall(short_v) if len(w) >= 2]
            return (
                _has_word_or_ident(text, short)
                or (short_v in lower)
                or (bool(words) and all(w in lower for w in words))
            )

    return True


def build_clause_plan(ir: dict[str, Any], canonical_artifact: dict[str, Any]) -> list[dict[str, Any]]:
    """Produce a structured clause plan pinning exact required `node_ids` per clause (`docs/06` §Learned decoding step 1)."""
    node_map = {n["id"]: n for n in ir.get("nodes") or []}
    plan: list[dict[str, Any]] = []
    for cl in canonical_artifact["clauses"]:
        if cl["kind"] != "formal":
            continue
        req_ids = list(cl["node_ids"])
        crit_ids = [nid for nid in req_ids if node_map.get(nid, {}).get("importance") == "critical"]
        has_neg = any(
            node_map.get(nid, {}).get("kind") == "not" or node_map.get(nid, {}).get("head_symbol") == "Ne"
            for nid in req_ids
        )
        has_forall = any(
            node_map.get(nid, {}).get("kind") == "forall"
            and (node_map.get(nid, {}).get("payload") or {}).get("product_class") == "universal_quantifier"
            for nid in req_ids
        )
        has_exists = any(node_map.get(nid, {}).get("kind") == "exists" for nid in req_ids)
        rel_nodes = [
            (nid, node_map[nid]["kind"], node_map[nid].get("head_symbol") or "")
            for nid in req_ids
            if nid in node_map and node_map[nid]["kind"] in {"relation", "equality", "membership", "subset"}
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
                "relation_heads": [h for _, _, h in rel_nodes if h],
                "relation_specs": rel_nodes,
            }
        )
    return plan


def default_constrained_paraphraser(
    sanitized_ir: dict[str, Any],
    clause_plan: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Local offline structured clause-realization baseline (`IR + canonical + construct compression`).
    Note: coverage is NEVER accepted from `claimed_node_ids`; the validator derives alignment from `text`.
    """
    _ = sanitized_ir
    realized: list[dict[str, Any]] = []
    for item in clause_plan:
        txt = item["canonical_draft"]
        txt = txt.replace("Assume that ", "Suppose ")
        txt = txt.replace("it is not the case that ", "not ")
        txt = txt.replace("is an injective function", "is injective")
        txt = txt.replace("is a surjective function", "is surjective")
        txt = txt.replace("is a bijective function", "is bijective")
        realized.append({"id": item["clause_id"], "text": txt})
    return realized


def validate_candidate_clauses(
    ir: dict[str, Any],
    clause_plan: list[dict[str, Any]],
    candidate_clauses: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Deterministically derive node coverage from candidate text and enforce hard semantic validators:
    critical/material coverage, ungrounded-identifier rejection, symmetric negation polarity, quantifier order,
    relation direction/strictness, and word-boundary variable preservation (`docs/06` line 38, `WP7`).
    """
    plan_by_id = {p["clause_id"]: p for p in clause_plan}
    node_map = {n["id"]: n for n in ir.get("nodes") or []}
    grounded_idents = _collect_grounded_identifiers(ir)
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

        # 1. Deterministically derive verified node coverage STRICTLY from `txt` (ignore `claimed_node_ids`!)
        verified_ids = [
            nid
            for nid in p["required_node_ids"]
            if nid in node_map and _node_present_in_text(node_map[nid], txt, clause_has_neg=p["must_preserve_negation"])
        ]

        missing_req = [nid for nid in p["required_node_ids"] if nid not in verified_ids]
        missing_crit = [nid for nid in p["critical_node_ids"] if nid not in verified_ids]
        if missing_crit:
            disagreements.append(
                {
                    "clause_id": cid,
                    "dimension": "critical_node_omission",
                    "severity": "critical",
                    "node_ids": missing_crit,
                    "message": f"Candidate text failed deterministic node alignment for critical node(s) {missing_crit} in {cid}: {txt!r}",
                }
            )
        elif missing_req:
            disagreements.append(
                {
                    "clause_id": cid,
                    "dimension": "material_node_omission",
                    "severity": "high",
                    "node_ids": missing_req,
                    "message": f"Candidate text omitted planned material node(s) {missing_req} in {cid}: {txt!r}",
                }
            )

        # 2. Ungrounded / hallucinated identifier rejection (`ir.binders` + `ir.symbols` + draft + closed vocabulary)
        draft_words = {w.lower() for w in _WORD_TOKEN_RE.findall(p["canonical_draft"])}
        allowed_tokens = grounded_idents | draft_words | CONTROLLED_ENGLISH_VOCABULARY
        ungrounded = sorted(
            {
                tok
                for tok in _WORD_TOKEN_RE.findall(txt)
                if tok.lower() not in allowed_tokens
            }
        )
        if ungrounded:
            disagreements.append(
                {
                    "clause_id": cid,
                    "dimension": "ungrounded_identifier_hallucination",
                    "severity": "critical",
                    "node_ids": p["required_node_ids"],
                    "message": f"Candidate introduced ungrounded identifier(s) {ungrounded} absent from SemanticIR in {cid}: {txt!r}",
                }
            )

        # 3. Symmetric negation polarity check
        text_has_neg = any(pat.search(txt) is not None for pat in SPURIOUS_NEGATION_PATTERNS)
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
        if not p["must_preserve_negation"] and text_has_neg:
            disagreements.append(
                {
                    "clause_id": cid,
                    "dimension": "spurious_negation_insertion",
                    "severity": "critical",
                    "node_ids": p["critical_node_ids"] or p["required_node_ids"],
                    "message": f"Candidate injected spurious negation in affirmative clause {cid}: {txt!r}",
                }
            )

        # 4. Quantifier polarity swaps (`for every` vs `there exists`)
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

        # 5. Relation direction / strictness / membership-vs-subset validation (`relation_heads` & `relation_specs`)
        for rel_nid, rel_kind, rel_head in p.get("relation_specs") or []:
            if not _node_present_in_text(node_map[rel_nid], txt, clause_has_neg=p["must_preserve_negation"]):
                disagreements.append(
                    {
                        "clause_id": cid,
                        "dimension": "relation_direction_or_strictness_mismatch",
                        "severity": "critical",
                        "node_ids": [rel_nid],
                        "message": f"Candidate corrupted relation ({rel_kind}/{rel_head}) in {cid}: {txt!r}",
                    }
                )

        # 6. Word-boundary variable referent preservation
        for nid in p["required_node_ids"]:
            nd = node_map.get(nid, {})
            if nd.get("kind") == "variable":
                vname = str((nd.get("payload") or {}).get("display_name", ""))
                v_verbal = verbalize_identifier(vname)
                if not (_has_word_or_ident(txt, vname) or _has_word_or_ident(txt, v_verbal)):
                    disagreements.append(
                        {
                            "clause_id": cid,
                            "dimension": "binder_or_variable_drop",
                            "severity": "critical",
                            "node_ids": [nid],
                            "message": f"Candidate omitted variable referent {v_verbal!r} (word-boundary checked) in {cid}: {txt!r}",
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
    with hard text-grounded validators, targeted single-clause repair trace, and deterministic fallback (`WP7`).
    """
    assert_ir_invariants(ir)
    canonical_art = render_ir(ir, mode="canonical", rule_registry=rule_registry)
    math_art = render_ir(ir, mode="mathematical", rule_registry=rule_registry)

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
                        "reasons": sorted({d["dimension"] for d in disagreements if d["clause_id"] == cid}),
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
    """Validate an arbitrary `RenderingArtifact` against `ir` for node alignment, text-derived coverage,
    ungrounded identifiers, explanatory isolation, and critical coverage."""
    reasons: list[str] = []
    node_map = {n["id"]: n for n in ir.get("nodes") or []}
    grounded_idents = _collect_grounded_identifiers(ir)
    canonical_ref = render_ir(ir, mode="canonical")
    ref_words = {w.lower() for w in _WORD_TOKEN_RE.findall(canonical_ref["text"])}
    formal_covered: set[str] = set()

    for cl in rendering.get("clauses") or []:
        nids = cl.get("node_ids") or []
        txt = str(cl.get("text") or "")
        for nid in nids:
            if nid not in node_map:
                reasons.append(f"Unknown node_id {nid!r} in clause {cl.get('id')!r}.")
        if cl.get("kind") != "formal" and nids:
            reasons.append(f"Non-formal clause {cl.get('id')!r} illegally claims formal node_ids {nids}.")
        if cl.get("kind") == "formal":
            cl_has_neg = any(
                node_map.get(nid, {}).get("kind") == "not" or node_map.get(nid, {}).get("head_symbol") == "Ne"
                for nid in nids
            )
            for nid in nids:
                if nid in node_map and node_map[nid].get("importance") == "critical":
                    if not _node_present_in_text(node_map[nid], txt, clause_has_neg=cl_has_neg):
                        reasons.append(f"Critical node {nid!r} claimed by clause {cl.get('id')!r} is not grounded in clause text.")
                    else:
                        formal_covered.add(nid)
                elif nid in node_map:
                    formal_covered.add(nid)
            ungrounded = sorted(
                {
                    tok
                    for tok in _WORD_TOKEN_RE.findall(txt)
                    if tok.lower() not in (grounded_idents | ref_words | CONTROLLED_ENGLISH_VOCABULARY)
                }
            )
            if ungrounded:
                reasons.append(f"Clause {cl.get('id')!r} contains ungrounded identifier(s): {ungrounded}.")

    loss = rendering.get("loss") or {}
    comp_ids = {e["node_id"] for e in (loss.get("compressed") or [])}
    elid_ids = {e["node_id"] for e in (loss.get("elided") or [])}
    unrend_ids = {e["node_id"] for e in (loss.get("unrendered") or [])}
    accounted = formal_covered | comp_ids | elid_ids | unrend_ids

    for n in ir.get("nodes") or []:
        if n.get("importance") == "critical" and n["id"] not in accounted:
            reasons.append(f"Unaccounted critical node {n['id']!r} ({n.get('kind')}).")
        if n.get("importance") == "critical" and n["id"] in unrend_ids and rendering.get("faithfulness_status") != "partial":
            reasons.append(f"Critical node {n['id']!r} is unrendered without partial faithfulness_status.")

    return {"passed": len(reasons) == 0, "reasons": reasons}
