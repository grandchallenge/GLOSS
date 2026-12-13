"""Semantic backtranslation cycle (`P -> IR(P) -> E -> Q -> IR(Q)`) and 6-level equivalence ladder (`WP8`)."""
from __future__ import annotations

from pathlib import Path
import re
import tempfile
from typing import Any

from gloss.ir import are_irs_alpha_isomorphic
from gloss.lean_bridge import extract_source_lean, run_gloss_lean
from gloss.normalize import normalize_ir
from gloss.render import render_ir

EQUIVALENCE_LEVEL_NAMES = {
    0: "failed_parse",
    1: "syntax_parses",
    2: "elaborates_compile_only_NOT_equivalent",
    3: "normalized_ir_alpha_isomorphic",
    4: "lean_kernel_definitional_equality",
    5: "lean_kernel_proved_iff_equivalence",
    6: "expert_human_adjudicated",
}

REVERSE_GREEK = {
    "alpha": "α",
    "beta": "β",
    "gamma": "γ",
    "delta": "δ",
    "epsilon": "ε",
}

LEAN_BINOP_SYNTAX = {
    "HAdd.hAdd": "+",
    "Add.add": "+",
    "HSub.hSub": "-",
    "Sub.sub": "-",
    "HMul.hMul": "*",
    "Mul.mul": "*",
    "HDiv.hDiv": "/",
    "Div.div": "/",
    "HPow.hPow": "^",
    "Pow.pow": "^",
    "Function.comp": "∘",
    "HAppend.hAppend": "++",
    "List.cons": "::",
    "Bool.and": "&&",
    "Bool.or": "||",
}

LEAN_REL_SYNTAX = {
    "Ne": "≠",
    "LE.le": "≤",
    "LT.lt": "<",
    "GE.ge": "≥",
    "GT.gt": ">",
    "Dvd.dvd": "∣",
}


def ir_to_lean_expr(ir: dict[str, Any], start_nid: str | None = None) -> str:
    """Emit executable Lean 4 expression syntax from a `SemanticIR` graph."""
    nmap = {n["id"]: n for n in ir["nodes"]}
    bmap = {b["id"]: b for b in ir["binders"]}

    def emit(nid: str) -> str:
        node = nmap[nid]
        k = node["kind"]
        head = node.get("head_symbol") or ""
        cs = node.get("children") or []
        pay = node.get("payload") or {}

        if k == "variable":
            return str(pay.get("display_name") or "x")
        if k == "literal":
            v = str(pay.get("value") or "0")
            return f'"{v}"' if pay.get("literal_kind") == "string" else v
        if k == "sort":
            return "Prop" if pay.get("sort_family") == "Prop" else "Type"
        if k == "constant":
            if head == "List.nil":
                return "[]"
            if head == "Option.none":
                return "none"
            if head == "Bool.true":
                return "true"
            if head == "Bool.false":
                return "false"
            if head == "Unit.unit":
                return "()"
            if head == "Inhabited.default":
                return "default"
            return head

        if k == "forall" and len(cs) == 2:
            pcls = pay.get("product_class", "universal_quantifier")
            dom_s = emit(cs[0])
            cod_s = emit(cs[1])
            if pcls == "function_type":
                return f"({dom_s} → {cod_s})"
            bid = (node.get("binder_ids") or [None])[0]
            b = bmap.get(bid, {}) if bid else {}
            bname = str(pay.get("binder_name") or b.get("display_name") or "x")
            bkind = b.get("binder_kind", "explicit")
            if pcls == "instance_assumption" or bkind == "instance":
                return f"([{dom_s}] → {cod_s})" if bname.startswith(("inst", "v")) else f"(∀ [{bname} : {dom_s}], {cod_s})"
            if bkind == "implicit":
                return f"(∀ {{{bname} : {dom_s}}}, {cod_s})"
            if bkind == "strict_implicit":
                return f"(∀ ⦃{bname} : {dom_s}⦄, {cod_s})"
            return f"(∀ ({bname} : {dom_s}), {cod_s})"

        if k == "exists" and len(cs) == 2:
            bname = str(pay.get("binder_name") or "x")
            return f"(∃ ({bname} : {emit(cs[0])}), {emit(cs[1])})"
        if k == "implication" and len(cs) == 2:
            return f"({emit(cs[0])} → {emit(cs[1])})"
        if k == "iff" and len(cs) == 2:
            return f"({emit(cs[0])} ↔ {emit(cs[1])})"
        if k == "and" and len(cs) == 2:
            return f"({emit(cs[0])} ∧ {emit(cs[1])})"
        if k == "or" and len(cs) == 2:
            return f"({emit(cs[0])} ∨ {emit(cs[1])})"
        if k == "not" and len(cs) == 1:
            return f"(¬ {emit(cs[0])})"
        if k == "equality" and len(cs) == 2:
            return f"({emit(cs[0])} = {emit(cs[1])})"
        if k == "membership" and len(cs) == 2:
            return f"({emit(cs[0])} ∈ {emit(cs[1])})"
        if k == "subset" and len(cs) == 2:
            op = "⊂" if pay.get("strict") else "⊆"
            return f"({emit(cs[0])} {op} {emit(cs[1])})"
        if k == "relation" and len(cs) == 2:
            op = LEAN_REL_SYNTAX.get(head)
            if op:
                return f"({emit(cs[0])} {op} {emit(cs[1])})"
            return f"({head} {emit(cs[0])} {emit(cs[1])})"
        if k == "coercion" and len(cs) >= 1:
            tgt = str(pay.get("target_type") or "Int")
            return f"(({emit(cs[0])} : {tgt}))"
        if k == "lambda" and len(cs) == 2:
            bname = str(pay.get("binder_name") or "x")
            return f"(fun ({bname} : {emit(cs[0])}) => {emit(cs[1])})"
        if k == "let" and len(cs) == 3:
            bname = str(pay.get("binder_name") or "y")
            return f"(let {bname} : {emit(cs[0])} := {emit(cs[1])}; {emit(cs[2])})"
        if k == "tuple" and len(cs) == 2:
            return f"({emit(cs[0])}, {emit(cs[1])})"
        if k == "projection" and len(cs) == 1:
            fld = str(pay.get("field") or "1")
            if fld in {"fst", "1"}:
                return f"({emit(cs[0])}).1"
            if fld in {"snd", "2"}:
                return f"({emit(cs[0])}).2"
            return f"({emit(cs[0])}).{fld}"
        if k in {"application", "constructor"}:
            if pay.get("higher_order") and len(cs) >= 1:
                parts = [emit(c) for c in cs]
                return f"({' '.join(parts)})"
            if head in LEAN_BINOP_SYNTAX and len(cs) == 2:
                return f"({emit(cs[0])} {LEAN_BINOP_SYNTAX[head]} {emit(cs[1])})"
            if head == "Inv.inv" and len(cs) == 1:
                return f"({emit(cs[0])})⁻¹"
            if head == "Neg.neg" and len(cs) == 1:
                return f"(-{emit(cs[0])})"
            if head == "Bool.not" and len(cs) == 1:
                return f"(!{emit(cs[0])})"
            args_s = " ".join(emit(c) for c in cs)
            return f"({head} {args_s})" if args_s else head
        if k == "opaque_lean_expr":
            return str(pay.get("pretty") or "True")
        return "True"

    return emit(start_nid or ir["root_node"])


def _restore_ident(tok: str) -> str:
    t = tok.strip()
    return REVERSE_GREEK.get(t, t)


def _parse_controlled_english_formula(text: str) -> str:
    """Recursive parser translating Canonical Controlled English formulas back into Lean 4 syntax (`WP8`)."""
    s = text.strip().rstrip(".")
    # Strip balanced outer parens
    while s.startswith("(") and s.endswith(")"):
        depth = 0
        balanced = True
        for idx, ch in enumerate(s):
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0 and idx < len(s) - 1:
                    balanced = False
                    break
        if balanced:
            s = s[1:-1].strip()
        else:
            break

    # 1. Quantifiers
    m_all = re.match(r"^[Ff]or every ([A-Za-z0-9_']+) of type ([^,]+),\s*(.+)$", s)
    if m_all:
        v = _restore_ident(m_all.group(1))
        dom = _parse_controlled_english_formula(m_all.group(2))
        body = _parse_controlled_english_formula(m_all.group(3))
        return f"(∀ ({v} : {dom}), {body})"

    m_ex = re.match(r"^[Tt]here exists (?:an? )?([A-Za-z0-9_']+) of type (.+?) such that,?\s*(.+)$", s)
    if m_ex:
        v = _restore_ident(m_ex.group(1))
        dom = _parse_controlled_english_formula(m_ex.group(2))
        body = _parse_controlled_english_formula(m_ex.group(3))
        return f"(∃ ({v} : {dom}), {body})"

    # 2. Conditional `if A, then B` (respecting parenthesized nested `if (...)`)
    if s.lower().startswith("if "):
        rest = s[3:].strip()
        depth = 0
        split_pos = -1
        for i in range(len(rest)):
            if rest[i] == "(":
                depth += 1
            elif rest[i] == ")":
                depth -= 1
            elif depth == 0 and rest[i:].startswith(", then "):
                split_pos = i
                break
        if split_pos != -1:
            ant = _parse_controlled_english_formula(rest[:split_pos])
            con = _parse_controlled_english_formula(rest[split_pos + 7 :])
            return f"({ant} → {con})"

    # 3. Top-level `if and only if`, `or`, `and` outside parentheses (lower precedence than unary negation)
    def split_top_keyword(expr: str, kw: str) -> tuple[str, str] | None:
        depth = 0
        i = 0
        while i <= len(expr) - len(kw):
            ch = expr[i]
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
            elif depth == 0 and expr[i : i + len(kw)] == kw:
                return expr[:i], expr[i + len(kw) :]
            i += 1
        return None

    sp_iff = split_top_keyword(s, " if and only if ")
    if sp_iff:
        return f"({_parse_controlled_english_formula(sp_iff[0])} ↔ {_parse_controlled_english_formula(sp_iff[1])})"

    clean_s = re.sub(r"^both\s+", "", re.sub(r"^either\s+", "", s, flags=re.I), flags=re.I)
    sp_or = split_top_keyword(clean_s, " or ")
    if sp_or and "less than or equal" not in clean_s and "greater than or equal" not in clean_s:
        return f"({_parse_controlled_english_formula(sp_or[0])} ∨ {_parse_controlled_english_formula(sp_or[1])})"

    sp_and = split_top_keyword(clean_s, " and ")
    if sp_and:
        return f"({_parse_controlled_english_formula(sp_and[0])} ∧ {_parse_controlled_english_formula(sp_and[1])})"

    # 4. Unary Negation (higher precedence than iff/or/and; compound negations are already parenthesized by Canonical renderer)
    if s.lower().startswith("it is not the case that "):
        inner = _parse_controlled_english_formula(s[24:])
        return f"(¬ {inner})"

    # 5. Relations & Equality
    for phrase, sym in (
        (" is less than or equal to ", "≤"),
        (" is strictly less than ", "<"),
        (" is greater than or equal to ", "≥"),
        (" is strictly greater than ", ">"),
        (" is not equal to ", "≠"),
        (" equals ", "="),
        (" belongs to ", "∈"),
        (" is a subset of ", "⊆"),
        (" divides ", "∣"),
    ):
        sp_rel = split_top_keyword(s, phrase)
        if sp_rel:
            return f"({_parse_controlled_english_formula(sp_rel[0])} {sym} {_parse_controlled_english_formula(sp_rel[1])})"

    # 6. Higher-order predicate / construct phrases
    m_inj = re.match(r"^(.+?) is (?:an )?injective(?: function)?$", s)
    if m_inj:
        return f"(Function.Injective {_parse_controlled_english_formula(m_inj.group(1))})"
    m_surj = re.match(r"^(.+?) is (?:a )?surjective(?: function)?$", s)
    if m_surj:
        return f"(Function.Surjective {_parse_controlled_english_formula(m_surj.group(1))})"
    m_holds = re.match(r"^([A-Za-z0-9_']+) holds of (.+)$", s)
    if m_holds:
        fn = _restore_ident(m_holds.group(1))
        args = [_parse_controlled_english_formula(a) for a in m_holds.group(2).split(",")]
        return f"({fn} {' '.join(args)})"

    # 7. Arithmetic / algebraic terms
    if s.startswith("the inverse of "):
        return f"({_parse_controlled_english_formula(s[15:])})⁻¹"
    if s.startswith("the negation of "):
        return f"(-{_parse_controlled_english_formula(s[16:])})"
    if s.startswith("the successor of "):
        return f"(Nat.succ {_parse_controlled_english_formula(s[17:])})"
    m_comp = re.match(r"^the composition of (.+?) with (.+)$", s)
    if m_comp:
        return f"({_parse_controlled_english_formula(m_comp.group(1))} ∘ {_parse_controlled_english_formula(m_comp.group(2))})"
    m_coe = re.match(r"^(.+?) coerced to (.+)$", s)
    if m_coe:
        return f"({_parse_controlled_english_formula(m_coe.group(1))} : {_restore_ident(m_coe.group(2))})"

    for phrase, sym in ((" plus ", "+"), (" minus ", "-"), (" times ", "*"), (" divided by ", "/"), (" to the power ", "^")):
        sp_op = split_top_keyword(s, phrase)
        if sp_op:
            return f"({_parse_controlled_english_formula(sp_op[0])} {sym} {_parse_controlled_english_formula(sp_op[1])})"

    m_of = re.match(r"^([A-Za-z0-9_.']+) of (.+)$", s)
    if m_of:
        return f"({_restore_ident(m_of.group(1))} {_parse_controlled_english_formula(m_of.group(2))})"

    if s in {"Truth holds", "True"}:
        return "True"
    if s in {"Contradiction holds", "False"}:
        return "False"
    if s == "the empty list":
        return "[]"

    return _restore_ident(s)


def backtranslate_controlled_english(rendering_artifact: dict[str, Any]) -> str:
    """Reconstruct a complete Lean 4 proposition string `Q` purely from a Canonical Controlled English `RenderingArtifact`,
    preserving exact sequential binder/hypothesis interleaving order."""
    prefix_steps: list[tuple[str, str]] = []
    goal_lean = "True"

    def parse_names_list(raw_names: str) -> list[str]:
        cleaned = raw_names.replace(", and ", ", ").replace(" and ", ", ")
        return [_restore_ident(x.strip()) for x in cleaned.split(",") if x.strip()]

    for cl in rendering_artifact["clauses"]:
        if cl["kind"] != "formal":
            continue
        txt = cl["text"].strip().rstrip(".")

        # Zone 1 + 2 fused: "Let alpha be a type equipped with a group structure"
        m_fused = re.match(r"^Let ([A-Za-z0-9_']+) be a type equipped with an? (.+?) structure$", txt)
        if m_fused:
            ty_var = _restore_ident(m_fused.group(1))
            struct_words = m_fused.group(2).strip().lower()
            cls_map = {
                "group": "Group",
                "commutative group": "CommGroup",
                "additive group": "AddGroup",
                "additive commutative group": "AddCommGroup",
                "monoid": "Monoid",
                "commutative monoid": "CommMonoid",
                "semigroup": "Semigroup",
                "commutative semigroup": "CommSemigroup",
            }
            cls_name = cls_map.get(struct_words, "Group")
            prefix_steps.append(("forall", f"({ty_var} : Type) [{cls_name} {ty_var}]"))
            continue

        # Zone 1 types / propositions
        m_types = re.match(r"^Let (.+?) be (a type|types|a proposition|propositions)$", txt)
        if m_types:
            names = parse_names_list(m_types.group(1))
            sort_kw = "Prop" if "proposition" in m_types.group(2) else "Type"
            prefix_steps.append(("forall", f"({' '.join(names)} : {sort_kw})"))
            continue

        # Zone 3 predicates / relations / functions / elements
        m_preds = re.match(r"^Let (.+?) be (?:a )?predicates? on (.+)$", txt)
        if m_preds:
            names = parse_names_list(m_preds.group(1))
            dom = _restore_ident(m_preds.group(2))
            prefix_steps.append(("forall", f"({' '.join(names)} : {dom} → Prop)"))
            continue

        m_binrel = re.match(r"^Let (.+?) be (?:a )?binary relations? on (.+)$", txt)
        if m_binrel:
            names = parse_names_list(m_binrel.group(1))
            dom = _restore_ident(m_binrel.group(2))
            prefix_steps.append(("forall", f"({' '.join(names)} : {dom} → {dom} → Prop)"))
            continue

        m_rel = re.match(r"^Let (.+?) be (?:a )?relations? from (.+?) to (.+)$", txt)
        if m_rel:
            names = parse_names_list(m_rel.group(1))
            d1 = _restore_ident(m_rel.group(2))
            d2 = _restore_ident(m_rel.group(3))
            prefix_steps.append(("forall", f"({' '.join(names)} : {d1} → {d2} → Prop)"))
            continue

        m_fns = re.match(r"^Let (.+?) be (?:a )?functions? from (.+?) to (.+)$", txt)
        if m_fns:
            names = parse_names_list(m_fns.group(1))
            d1 = _restore_ident(m_fns.group(2))
            d2 = _restore_ident(m_fns.group(3))
            prefix_steps.append(("forall", f"({' '.join(names)} : {d1} → {d2})"))
            continue

        m_elems = re.match(r"^Let (.+?) be (?:an? )?elements? of (.+)$", txt)
        if m_elems:
            names = parse_names_list(m_elems.group(1))
            dom = _parse_controlled_english_formula(m_elems.group(2))
            prefix_steps.append(("forall", f"({' '.join(names)} : {dom})"))
            continue

        # Zone 2 standalone typeclasses
        m_tc = re.match(r"^Assume that ([A-Za-z0-9_']+) is (preordered|partially ordered|linearly ordered|inhabited|nonempty)$", txt)
        if m_tc:
            carrier = _restore_ident(m_tc.group(1))
            tc_name = {
                "preordered": "Preorder",
                "partially ordered": "PartialOrder",
                "linearly ordered": "LinearOrder",
                "inhabited": "Inhabited",
                "nonempty": "Nonempty",
            }[m_tc.group(2)]
            prefix_steps.append(("forall", f"[{tc_name} {carrier}]"))
            continue

        # Zone 4 hypotheses
        if txt.startswith("Assume that "):
            prefix_steps.append(("hyp", _parse_controlled_english_formula(txt[12:])))
            continue

        # Zone 5 conclusion
        if txt.startswith("Then "):
            goal_lean = _parse_controlled_english_formula(txt[5:])
        else:
            goal_lean = _parse_controlled_english_formula(txt)

    acc = goal_lean
    for step_kind, payload in reversed(prefix_steps):
        if step_kind == "hyp":
            acc = f"({payload} → {acc})"
        else:
            acc = f"(∀ {payload}, {acc})"
    return acc


def verify_semantic_cycle_batch(
    items: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Verify a batch of `(item_id, ir_p, english_text, candidate_lean_q)` items against the 6-level equivalence ladder
    using live Lean `v4.32.0` elaboration and kernel proof checks (`docs/02` §Equivalence ladder, `WP8`).

    Never reports compilation/elaboration (`Level 2`) as semantic equivalence!
    """
    mathlib_imports = "\n".join(
        [
            "import Mathlib.Algebra.Group.Defs",
            "import Mathlib.Algebra.Group.Basic",
            "import Mathlib.Order.Basic",
            "import Mathlib.Order.Monotone.Basic",
            "import Mathlib.Logic.Function.Basic",
            "",
        ]
    )
    mathlib_markers = ("Group", "Monoid", "Semigroup", "Preorder", "PartialOrder", "LinearOrder", "Monotone", "Function.", "⁻¹")

    results: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        for idx, item in enumerate(items):
            ir_p = item["ir_p"]
            p_lean = ir_to_lean_expr(ir_p)
            q_lean = item["candidate_lean_q"]
            item_id = item["item_id"]
            needs_mathlib = any(m in p_lean or m in q_lean for m in mathlib_markers)
            imports_header = mathlib_imports if needs_mathlib else ""

            cand_file = tmp_dir / f"Cand_{idx:03d}.lean"
            cand_src = f"{imports_header}axiom cand_prop_{idx} : {q_lean}\n"
            cand_file.write_text(cand_src, encoding="utf-8")

            # Level 1 & Level 2: Does Q parse and elaborate as a valid Lean proposition?
            try:
                ir_q = extract_source_lean(cand_file, f"cand_prop_{idx}", commit="wp8-cycle")
                elaborated = True
            except Exception as exc:
                results.append(
                    {
                        "item_id": item_id,
                        "original_lean": p_lean,
                        "english": item.get("english", ""),
                        "candidate_lean": q_lean,
                        "ir_q": None,
                        "compile_only_accepted": False,
                        "strongest_level": 0 if "parse" in str(exc).lower() else 1,
                        "level_name": "failed_elaboration",
                        "semantically_verified": False,
                        "error": str(exc),
                    }
                )
                continue

            # Level 3: Normalized SemanticIR alpha-isomorphism
            norm_p = normalize_ir(ir_p, "logical_core")
            norm_q = normalize_ir(ir_q, "logical_core")
            is_alpha_iso = are_irs_alpha_isomorphic(norm_p, norm_q)

            # Level 4 (definitional equality) & Level 5 (kernel-proved iff equivalence)
            strongest = 3 if is_alpha_iso else 2

            # Probe Lean kernel for Level 4 (`rfl` equality of Props) and Level 5 (`↔` equivalence)
            if is_alpha_iso:
                defeq_file = tmp_dir / f"DefEq_{idx:03d}.lean"
                defeq_file.write_text(
                    f"{imports_header}theorem check_defeq_{idx} : ({p_lean}) = ({q_lean}) := rfl\n",
                    encoding="utf-8",
                )
                proc_defeq = run_gloss_lean(
                    ["extract-source", "--file", str(defeq_file), "--declaration", f"check_defeq_{idx}"]
                )
                if proc_defeq.returncode == 0:
                    strongest = max(strongest, 4)

            # Use non-vacuous constructive kernel equivalence (`Iff.rfl` / direct implication),
            # never unrestricted `simp` which vacuously equates unrelated simp-provable closed theorems via `True <-> True`.
            iff_file = tmp_dir / f"Iff_{idx:03d}.lean"
            iff_file.write_text(
                f"{imports_header}theorem check_iff_{idx} : ({p_lean}) ↔ ({q_lean}) := by first | exact Iff.rfl | (constructor <;> intro h <;> exact h)\n",
                encoding="utf-8",
            )
            proc_iff = run_gloss_lean(
                ["extract-source", "--file", str(iff_file), "--declaration", f"check_iff_{idx}"]
            )
            if proc_iff.returncode == 0:
                strongest = max(strongest, 5)

            results.append(
                {
                    "item_id": item_id,
                    "original_lean": p_lean,
                    "english": item.get("english", ""),
                    "candidate_lean": q_lean,
                    "ir_q": ir_q,
                    "compile_only_accepted": elaborated,  # Level >= 2!
                    "alpha_isomorphic": is_alpha_iso,
                    "strongest_level": strongest,
                    "level_name": EQUIVALENCE_LEVEL_NAMES[strongest],
                    # Semantic success requires at least Level 3 (structural isomorphism) or Level 4/5 (kernel check)!
                    "semantically_verified": strongest >= 3,
                }
            )

    return results


def run_backtranslation_cycle(ir_p: dict[str, Any], *, item_id: str | None = None) -> dict[str, Any]:
    """Execute one full `P -> IR(P) -> Canonical English E -> Lean Q -> IR(Q)` cycle."""
    art_e = render_ir(ir_p, mode="canonical")
    q_lean = backtranslate_controlled_english(art_e)
    res = verify_semantic_cycle_batch(
        [
            {
                "item_id": item_id or ir_p["declaration"]["name"],
                "ir_p": ir_p,
                "english": art_e["text"],
                "candidate_lean_q": q_lean,
            }
        ]
    )[0]
    return res
