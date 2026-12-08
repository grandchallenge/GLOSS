"""Deterministic multi-mode renderer (`canonical`, `spoken`, `mathematical`, `pedagogical`, `summary`)."""
from __future__ import annotations

from typing import Any

from gloss import SCHEMA_VERSION, __version__
from gloss.ir import assert_ir_invariants, ir_content_hash
from gloss.loss import compute_loss_and_status
from gloss.schemas import assert_valid
from gloss.speech import build_speech_record, detect_case_collisions, verbalize_identifier

REVIEWED_TYPECLASS_PHRASES: dict[str, tuple[str, str]] = {
    "Group": ("{0} is equipped with a group structure", "{0} is equipped with a group structure"),
    "CommGroup": ("{0} is equipped with a commutative group structure", "{0} is a commutative group"),
    "AddGroup": ("{0} is equipped with an additive group structure", "{0} is an additive group"),
    "AddCommGroup": ("{0} is equipped with an additive commutative group structure", "{0} is an abelian group"),
    "Semigroup": ("{0} is equipped with a semigroup structure", "{0} is a semigroup"),
    "AddSemigroup": ("{0} is equipped with an additive semigroup structure", "{0} is an additive semigroup"),
    "CommSemigroup": ("{0} is equipped with a commutative semigroup structure", "{0} is a commutative semigroup"),
    "AddCommSemigroup": ("{0} is equipped with an additive commutative semigroup structure", "{0} is an additive commutative semigroup"),
    "Monoid": ("{0} is equipped with a monoid structure", "{0} is a monoid"),
    "AddMonoid": ("{0} is equipped with an additive monoid structure", "{0} is an additive monoid"),
    "CommMonoid": ("{0} is equipped with a commutative monoid structure", "{0} is a commutative monoid"),
    "AddCommMonoid": ("{0} is equipped with an additive commutative monoid structure", "{0} is an additive commutative monoid"),
    "MulOneClass": ("{0} has multiplication with identity element 1", "{0} is a unital magma"),
    "AddZeroClass": ("{0} has addition with identity element 0", "{0} has an additive zero"),
    "Preorder": ("{0} is preordered", "{0} is a preordered type"),
    "PartialOrder": ("{0} is partially ordered", "{0} is a partially ordered type"),
    "LinearOrder": ("{0} is linearly ordered", "{0} is linearly ordered"),
    "Inhabited": ("{0} is inhabited", "{0} has a default element"),
    "Nonempty": ("{0} is nonempty", "{0} is nonempty"),
    "Subsingleton": ("{0} has at most one element", "{0} is a subsingleton"),
    "Unique": ("{0} has a unique element", "{0} has a unique inhabitant"),
    "Decidable": ("the proposition {0} is decidable", "{0} is decidable"),
}

BINARY_OP_PHRASES: dict[str, tuple[str, str]] = {
    "HAdd.hAdd": ("{0} plus {1}", "{0} plus {1}"),
    "Add.add": ("{0} plus {1}", "{0} plus {1}"),
    "HSub.hSub": ("{0} minus {1}", "{0} minus {1}"),
    "Sub.sub": ("{0} minus {1}", "{0} minus {1}"),
    "HMul.hMul": ("{0} times {1}", "{0} multiplied by {1}"),
    "Mul.mul": ("{0} times {1}", "{0} multiplied by {1}"),
    "HDiv.hDiv": ("{0} divided by {1}", "{0} divided by {1}"),
    "Div.div": ("{0} divided by {1}", "{0} divided by {1}"),
    "HPow.hPow": ("{0} to the power {1}", "{0} raised to the power {1}"),
    "Pow.pow": ("{0} to the power {1}", "{0} raised to the power {1}"),
    "HSMul.hSMul": ("{0} scalar-acting on {1}", "{0} scalar-multiplied with {1}"),
    "Function.comp": ("the composition of {0} with {1}", "the composition of {0} after {1}"),
    "HAppend.hAppend": ("{0} appended with {1}", "{0} appended with {1}"),
    "List.cons": ("{0} prepended to {1}", "{0} cons {1}"),
    "Bool.and": ("boolean {0} and {1}", "boolean {0} and {1}"),
    "Bool.or": ("boolean {0} or {1}", "boolean {0} or {1}"),
    "BEq.beq": ("boolean equality of {0} and {1}", "boolean equality of {0} and {1}"),
    "Min.min": ("the minimum of {0} and {1}", "the minimum of {0} and {1}"),
    "Max.max": ("the maximum of {0} and {1}", "the maximum of {0} and {1}"),
}

UNARY_OP_PHRASES: dict[str, tuple[str, str]] = {
    "Inv.inv": ("the inverse of {0}", "the multiplicative inverse of {0}"),
    "Neg.neg": ("the negation of {0}", "the additive inverse of {0}"),
    "Nat.succ": ("the successor of {0}", "the successor of {0}"),
    "Nat.pred": ("the predecessor of {0}", "the predecessor of {0}"),
    "Bool.not": ("boolean not {0}", "boolean negation of {0}"),
    "List.length": ("the length of {0}", "the length of {0}"),
    "List.reverse": ("the reversal of {0}", "the reverse of {0}"),
    "List.head?": ("the optional head of {0}", "the optional head of {0}"),
    "List.tail": ("the tail of {0}", "the tail of {0}"),
    "Option.some": ("some {0}", "some {0}"),
    "Option.isSome": ("whether {0} is some", "whether {0} is present"),
    "Option.isNone": ("whether {0} is none", "whether {0} is absent"),
    "Sum.inl": ("left injection of {0}", "left injection of {0}"),
    "Sum.inr": ("right injection of {0}", "right injection of {0}"),
    "PLift.up": ("universe-lifted {0}", "universe-lifted {0}"),
    "PLift.down": ("lowered {0}", "lowered {0}"),
    "ULift.up": ("universe-lifted {0}", "universe-lifted {0}"),
    "ULift.down": ("lowered {0}", "lowered {0}"),
    "Fin.succ": ("the finite-index successor of {0}", "the finite-index successor of {0}"),
    "Decidable.decide": ("the boolean decision of {0}", "the boolean decision of {0}"),
    "id": ("the identity function on {0}", "the identity applied to {0}"),
}

RELATION_PHRASES: dict[str, str] = {
    "Ne": "{0} is not equal to {1}",
    "LE.le": "{0} is less than or equal to {1}",
    "LT.lt": "{0} is strictly less than {1}",
    "GE.ge": "{0} is greater than or equal to {1}",
    "GT.gt": "{0} is strictly greater than {1}",
    "Dvd.dvd": "{0} divides {1}",
    "HasEquiv.Equiv": "{0} is equivalent to {1}",
    "Setoid.r": "{0} is setoid-related to {1}",
}

DEFINITION_GLOSSES: dict[str, str] = {
    "Function.Injective": "Recall that a function f is injective when equal outputs imply equal inputs.",
    "Function.Surjective": "Recall that a function f is surjective when every target element has a preimage.",
    "Function.Bijective": "Recall that a function is bijective when it is both injective and surjective.",
    "Monotone": "Recall that a map is monotone when it preserves non-strict order.",
    "StrictMono": "Recall that a map is strictly monotone when it preserves strict order.",
}


def _article_for(word: str) -> str:
    clean = word.lstrip("(\"['")
    if not clean:
        return "a"
    first = clean[0].lower()
    if clean.lower().startswith(("alpha", "epsilon", "eta", "iota", "omega", "upsilon", "element", "integer", "order")):
        return "an"
    return "an" if first in {"a", "e", "i", "o"} else "a"


class DeterministicRenderer:
    def __init__(
        self,
        ir: dict[str, Any],
        *,
        mode: str = "canonical",
        speech_verbosity: str = "standard",
        rule_registry: Any | None = None,
    ) -> None:
        assert_ir_invariants(ir)
        self.ir = ir
        self.mode = mode
        self.spoken_flag = mode == "spoken"
        self.speech_verbosity = speech_verbosity
        self.rule_registry = rule_registry

        self.node_map: dict[str, dict[str, Any]] = {n["id"]: n for n in ir["nodes"]}
        self.binder_map: dict[str, dict[str, Any]] = {b["id"]: b for b in ir["binders"]}
        all_bnames = [b["display_name"] for b in ir["binders"]]
        self.case_collisions = detect_case_collisions(all_bnames)

        self.compressed_entries: list[dict[str, Any]] = []
        self.elided_entries: list[dict[str, Any]] = []
        self.unrendered_entries: list[dict[str, Any]] = []
        self.warnings: list[dict[str, Any]] = []

    def _ident(self, raw: str) -> str:
        return verbalize_identifier(
            raw,
            spoken=self.spoken_flag,
            case_collisions=self.case_collisions,
            verbosity=self.speech_verbosity,
        )

    def _subtree_ids(self, nid: str) -> list[str]:
        acc: list[str] = []
        seen: set[str] = set()

        def dfs(cur: str) -> None:
            if cur in seen or cur not in self.node_map:
                return
            seen.add(cur)
            acc.append(cur)
            for cid in self.node_map[cur].get("children") or []:
                dfs(cid)

        dfs(nid)
        return acc

    def _render_type_role(self, type_nid: str) -> tuple[str, list[str]]:
        """Describe a binder's domain naturally (e.g. 'a predicate on alpha', 'a function from alpha to beta', 'an element of alpha')."""
        node = self.node_map[type_nid]
        kind = node["kind"]
        payload = node.get("payload") or {}
        children = node.get("children") or []

        if kind == "sort":
            fam = payload.get("sort_family", "Type")
            if fam == "Prop":
                return "a proposition", [type_nid]
            return "a type", [type_nid]

        if kind == "forall" and payload.get("product_class") == "function_type" and len(children) == 2:
            dom_node = self.node_map[children[0]]
            cod_node = self.node_map[children[1]]
            # Predicate `A → Prop`
            if cod_node["kind"] == "sort" and (cod_node.get("payload") or {}).get("sort_family") == "Prop":
                dom_txt, dom_ids = self.render_expr(children[0], in_prop=False)
                return f"a predicate on {dom_txt}", [type_nid, *dom_ids, children[1]]
            # Binary relation `A → B → Prop`
            if (
                cod_node["kind"] == "forall"
                and (cod_node.get("payload") or {}).get("product_class") == "function_type"
                and len(cod_node.get("children") or []) == 2
            ):
                cod2 = self.node_map[cod_node["children"][1]]
                if cod2["kind"] == "sort" and (cod2.get("payload") or {}).get("sort_family") == "Prop":
                    d1_txt, d1_ids = self.render_expr(children[0], in_prop=False)
                    d2_txt, d2_ids = self.render_expr(cod_node["children"][0], in_prop=False)
                    if d1_txt == d2_txt:
                        return (
                            f"a binary relation on {d1_txt}",
                            [type_nid, cod_node["id"], cod2["id"], *d1_ids, *d2_ids],
                        )
                    return (
                        f"a relation from {d1_txt} to {d2_txt}",
                        [type_nid, cod_node["id"], cod2["id"], *d1_ids, *d2_ids],
                    )
            dom_txt, dom_ids = self.render_expr(children[0], in_prop=False)
            cod_txt, cod_ids = self.render_expr(children[1], in_prop=False)
            return f"a function from {dom_txt} to {cod_txt}", [type_nid, *dom_ids, *cod_ids]

        if kind == "forall" and payload.get("product_class") == "dependent_function_type" and len(children) == 2:
            bname = self._ident(payload.get("binder_name", "x"))
            dom_txt, dom_ids = self.render_expr(children[0], in_prop=False)
            cod_txt, cod_ids = self.render_expr(children[1], in_prop=False)
            return (
                f"a dependent function mapping each {bname} of type {dom_txt} to {cod_txt}",
                [type_nid, *dom_ids, *cod_ids],
            )

        ty_txt, ty_ids = self.render_expr(type_nid, in_prop=False)
        art = _article_for("element")
        return f"{art} element of {ty_txt}", ty_ids

    def _pluralize_role(self, role_phrase: str) -> str:
        replacements = [
            ("a type", "types"),
            ("a proposition", "propositions"),
            ("an element of ", "elements of "),
            ("a predicate on ", "predicates on "),
            ("a binary relation on ", "binary relations on "),
            ("a relation from ", "relations from "),
            ("a function from ", "functions from "),
        ]
        for prefix, plural in replacements:
            if role_phrase.startswith(prefix):
                return plural + role_phrase[len(prefix) :]
        return f"elements of ({role_phrase})"

    def _render_instance_assumption(self, type_nid: str) -> tuple[str, list[str], str | None]:
        """Return (phrase, covered_ids, target_carrier_text_if_single_arg)."""
        node = self.node_map[type_nid]
        head = node.get("head_symbol") or ""
        children = node.get("children") or []
        if head in REVIEWED_TYPECLASS_PHRASES and len(children) == 1:
            arg_txt, arg_ids = self.render_expr(children[0], in_prop=False)
            tmpl = REVIEWED_TYPECLASS_PHRASES[head][1 if self.mode == "mathematical" else 0]
            return tmpl.format(arg_txt), [type_nid, *arg_ids], arg_txt
        ty_txt, ty_ids = self.render_expr(type_nid, in_prop=False)
        return f"the typeclass constraint {ty_txt} holds", ty_ids, None

    def render_expr(self, nid: str, *, in_prop: bool = True, parent_kind: str | None = None) -> tuple[str, list[str]]:
        node = self.node_map[nid]
        kind = node["kind"]
        head = node.get("head_symbol")
        children = node.get("children") or []
        payload = node.get("payload") or {}

        # 0. Governed construct rule registry check (`WP4` integration)
        if self.rule_registry is not None and self.mode in {"mathematical", "canonical", "spoken", "pedagogical"}:
            matched = self.rule_registry.match_and_render(
                node,
                self,
                mode=self.mode,
                in_prop=in_prop,
            )
            if matched is not None:
                return matched

        # 1. Leaf constructors
        if kind == "variable":
            raw_name = payload.get("display_name") or "v"
            return self._ident(str(raw_name)), [nid]

        if kind == "literal":
            val = str(payload.get("value", "0"))
            if payload.get("literal_kind") == "string":
                return f'"{val}"', [nid]
            return val, [nid]

        if kind == "sort":
            fam = payload.get("sort_family", "Type")
            return ("Prop" if not self.spoken_flag else "proposition") if fam == "Prop" else "Type", [nid]

        if kind == "constant":
            qname = head or "unknown_constant"
            if qname == "True":
                return "Truth holds" if in_prop else "True", [nid]
            if qname == "False":
                return "Contradiction holds" if in_prop else "False", [nid]
            if qname == "List.nil":
                return "the empty list", [nid]
            if qname == "Option.none":
                return "none", [nid]
            if qname == "Unit.unit":
                return "the unit value", [nid]
            if qname == "Bool.true":
                return "boolean true", [nid]
            if qname == "Bool.false":
                return "boolean false", [nid]
            if qname == "Nat":
                return "Nat" if not self.spoken_flag else "the natural numbers", [nid]
            if qname == "Int":
                return "Int" if not self.spoken_flag else "the integers", [nid]
            if qname == "Bool":
                return "Bool", [nid]
            if qname == "Unit":
                return "Unit", [nid]
            if qname == "Inhabited.default" or qname == "default":
                return "the default element", [nid]
            return self._ident(qname), [nid]

        if kind == "opaque_lean_expr":
            pretty = str(payload.get("pretty") or head or "opaque")
            reason_code = str(payload.get("reason_code") or "opaque_lean_expr")
            self.warnings.append(
                {
                    "code": "W310_OPAQUE_NODE_UNRENDERED",
                    "severity": "warning",
                    "message": f"Opaque Lean expression {pretty!r} ({reason_code}) quoted verbatim.",
                    "node_id": nid,
                }
            )
            self.unrendered_entries.append(
                {
                    "node_id": nid,
                    "reason_code": reason_code,
                    "reason": f"Opaque expression {pretty!r} cannot be semantically interpreted without guessing.",
                    "rule_id": None,
                }
            )
            # Still traverse children so non-opaque subterms are accounted cleanly
            c_txts: list[str] = []
            c_ids: list[str] = []
            for cid in children:
                ct, ci = self.render_expr(cid, in_prop=False, parent_kind=kind)
                c_txts.append(ct)
                c_ids.extend(ci)
            arg_note = f" on ({', '.join(c_txts)})" if c_txts else ""
            return f"[opaque Lean expression: {pretty}{arg_note}]", c_ids

        # 2. Quantifiers & Dependent Products
        if kind == "forall" and len(children) == 2:
            pcls = payload.get("product_class", "universal_quantifier")
            if pcls == "function_type":
                d_txt, d_ids = self.render_expr(children[0], in_prop=False, parent_kind=kind)
                c_txt, c_ids = self.render_expr(children[1], in_prop=False, parent_kind=kind)
                return f"({d_txt} to {c_txt})", [nid, *d_ids, *c_ids]
            if pcls == "instance_assumption":
                inst_txt, inst_ids, _ = self._render_instance_assumption(children[0])
                c_txt, c_ids = self.render_expr(children[1], in_prop=in_prop, parent_kind=kind)
                return f"given that {inst_txt}, {c_txt}", [nid, *inst_ids, *c_ids]
            if pcls == "dependent_function_type":
                bname = self._ident(str(payload.get("binder_name", "x")))
                d_txt, d_ids = self.render_expr(children[0], in_prop=False, parent_kind=kind)
                c_txt, c_ids = self.render_expr(children[1], in_prop=False, parent_kind=kind)
                return f"the dependent product over {bname} of type {d_txt} into {c_txt}", [nid, *d_ids, *c_ids]

            bname = self._ident(str(payload.get("binder_name", "x")))
            role = payload.get("semantic_role", "term_variable")
            if role == "hypothesis":
                d_txt, d_ids = self.render_expr(children[0], in_prop=True, parent_kind=kind)
                c_txt, c_ids = self.render_expr(children[1], in_prop=True, parent_kind=kind)
                return f"for every proof {bname} that {d_txt}, {c_txt}", [nid, *d_ids, *c_ids]
            d_txt, d_ids = self.render_expr(children[0], in_prop=False, parent_kind=kind)
            c_txt, c_ids = self.render_expr(children[1], in_prop=True, parent_kind=kind)
            scope_open = "begin universal scope: " if (self.spoken_flag and self.speech_verbosity in {"expanded", "debug"}) else ""
            scope_close = " :end scope" if scope_open else ""
            return f"{scope_open}for every {bname} of type {d_txt}, {c_txt}{scope_close}", [nid, *d_ids, *c_ids]

        if kind == "exists" and len(children) == 2:
            bname = self._ident(str(payload.get("binder_name", "x")))
            d_txt, d_ids = self.render_expr(children[0], in_prop=False, parent_kind=kind)
            body_node = self.node_map[children[1]]
            b_txt, b_ids = self.render_expr(children[1], in_prop=True, parent_kind=kind)
            art = _article_for(bname)
            sep = "such that, " if body_node["kind"] in {"forall", "exists", "implication"} else "such that "
            scope_open = "begin existential scope: " if (self.spoken_flag and self.speech_verbosity in {"expanded", "debug"}) else ""
            scope_close = " :end scope" if scope_open else ""
            if not payload.get("binder_name"):
                return f"{scope_open}there exists an element of type {d_txt} satisfying {b_txt}{scope_close}", [nid, *d_ids, *b_ids]
            return f"{scope_open}there exists {art} {bname} of type {d_txt} {sep}{b_txt}{scope_close}", [nid, *d_ids, *b_ids]

        # 3. Connectives with explicit discourse precedence grouping
        if kind == "implication" and len(children) == 2:
            lhs_node = self.node_map[children[0]]
            l_txt, l_ids = self.render_expr(children[0], in_prop=True, parent_kind=kind)
            r_txt, r_ids = self.render_expr(children[1], in_prop=True, parent_kind=kind)
            if lhs_node["kind"] == "implication":
                txt = f"if ({l_txt}), then {r_txt}"
            else:
                txt = f"if {l_txt}, then {r_txt}"
            if parent_kind in {"not", "and", "or"}:
                txt = f"({txt})"
            return txt, [nid, *l_ids, *r_ids]

        if kind == "iff" and len(children) == 2:
            l_txt, l_ids = self.render_expr(children[0], in_prop=True, parent_kind=kind)
            r_txt, r_ids = self.render_expr(children[1], in_prop=True, parent_kind=kind)
            txt = f"{l_txt} if and only if {r_txt}"
            if parent_kind in {"not", "and", "or", "implication"}:
                txt = f"({txt})"
            return txt, [nid, *l_ids, *r_ids]

        if kind == "and" and len(children) == 2:
            l_txt, l_ids = self.render_expr(children[0], in_prop=True, parent_kind=kind)
            r_txt, r_ids = self.render_expr(children[1], in_prop=True, parent_kind=kind)
            if parent_kind == "or":
                return f"both {l_txt} and {r_txt}", [nid, *l_ids, *r_ids]
            return f"{l_txt} and {r_txt}", [nid, *l_ids, *r_ids]

        if kind == "or" and len(children) == 2:
            l_txt, l_ids = self.render_expr(children[0], in_prop=True, parent_kind=kind)
            r_txt, r_ids = self.render_expr(children[1], in_prop=True, parent_kind=kind)
            if parent_kind == "and":
                return f"either {l_txt} or {r_txt}", [nid, *l_ids, *r_ids]
            return f"{l_txt} or {r_txt}", [nid, *l_ids, *r_ids]

        if kind == "not" and len(children) == 1:
            inner_node = self.node_map[children[0]]
            c_txt, c_ids = self.render_expr(children[0], in_prop=True, parent_kind=kind)
            if inner_node["kind"] in {"and", "or", "iff", "implication", "forall", "exists"}:
                return f"it is not the case that ({c_txt})", [nid, *c_ids]
            return f"it is not the case that {c_txt}", [nid, *c_ids]

        # 4. Equality & Relations
        if kind == "equality" and len(children) == 2:
            l_txt, l_ids = self.render_expr(children[0], in_prop=False, parent_kind=kind)
            r_txt, r_ids = self.render_expr(children[1], in_prop=False, parent_kind=kind)
            verb = "is heterogeneous-equal to" if head == "HEq" else "equals"
            return f"{l_txt} {verb} {r_txt}", [nid, *l_ids, *r_ids]

        if kind == "membership" and len(children) == 2:
            e_txt, e_ids = self.render_expr(children[0], in_prop=False, parent_kind=kind)
            c_txt, c_ids = self.render_expr(children[1], in_prop=False, parent_kind=kind)
            return f"{e_txt} belongs to {c_txt}", [nid, *e_ids, *c_ids]

        if kind == "subset" and len(children) == 2:
            l_txt, l_ids = self.render_expr(children[0], in_prop=False, parent_kind=kind)
            r_txt, r_ids = self.render_expr(children[1], in_prop=False, parent_kind=kind)
            word = "a strict subset" if payload.get("strict") else "a subset"
            return f"{l_txt} is {word} of {r_txt}", [nid, *l_ids, *r_ids]

        if kind == "relation" and len(children) == 2:
            l_txt, l_ids = self.render_expr(children[0], in_prop=False, parent_kind=kind)
            r_txt, r_ids = self.render_expr(children[1], in_prop=False, parent_kind=kind)
            tmpl = RELATION_PHRASES.get(head or "")
            if tmpl:
                return tmpl.format(l_txt, r_txt), [nid, *l_ids, *r_ids]
            return f"the relation {self._ident(head or 'R')} holds from {l_txt} to {r_txt}", [nid, *l_ids, *r_ids]

        # 5. Coercions
        if kind == "coercion" and len(children) >= 1:
            v_txt, v_ids = self.render_expr(children[0], in_prop=False, parent_kind=kind)
            tgt = self._ident(str(payload.get("target_type", "target type")))
            if self.mode == "mathematical" and payload.get("coercion_policy") == "compressible_embedding":
                self.compressed_entries.append(
                    {
                        "node_id": nid,
                        "reason_code": "compressible_embedding_coercion",
                        "reason": f"Canonical embedding coercion to {tgt} compressed in mathematical prose.",
                        "rule_id": "norm.tag_compressible_coercion",
                    }
                )
                return v_txt, v_ids
            return f"({v_txt} coerced to {tgt})", [nid, *v_ids]

        # 6. Lambdas, Lets, Tuples, Projections, Matches
        if kind == "lambda" and len(children) == 2:
            bname = self._ident(str(payload.get("binder_name", "x")))
            d_txt, d_ids = self.render_expr(children[0], in_prop=False, parent_kind=kind)
            b_txt, b_ids = self.render_expr(children[1], in_prop=False, parent_kind=kind)
            return f"the function mapping {bname} of type {d_txt} to {b_txt}", [nid, *d_ids, *b_ids]

        if kind == "let" and len(children) == 3:
            bname = self._ident(str(payload.get("binder_name", "y")))
            t_txt, t_ids = self.render_expr(children[0], in_prop=False, parent_kind=kind)
            v_txt, v_ids = self.render_expr(children[1], in_prop=False, parent_kind=kind)
            b_txt, b_ids = self.render_expr(children[2], in_prop=in_prop, parent_kind=kind)
            return f"(let {bname} of type {t_txt} be {v_txt} in {b_txt})", [nid, *t_ids, *v_ids, *b_ids]

        if kind == "tuple" and len(children) == 2:
            a_txt, a_ids = self.render_expr(children[0], in_prop=False, parent_kind=kind)
            b_txt, b_ids = self.render_expr(children[1], in_prop=False, parent_kind=kind)
            return f"the ordered pair ({a_txt}, {b_txt})", [nid, *a_ids, *b_ids]

        if kind == "projection" and len(children) == 1:
            t_txt, t_ids = self.render_expr(children[0], in_prop=False, parent_kind=kind)
            fld = str(payload.get("field", "0"))
            fld_map = {
                "fst": "first component",
                "1": "first component",
                "snd": "second component",
                "2": "second component",
                "val": "underlying value",
                "property": "proof property",
            }
            label = fld_map.get(fld, f"field {self._ident(fld)}")
            return f"the {label} of {t_txt}", [nid, *t_ids]

        if kind == "match":
            c_txts = []
            c_ids = [nid]
            for cid in children:
                ct, ci = self.render_expr(cid, in_prop=False, parent_kind=kind)
                c_txts.append(ct)
                c_ids.extend(ci)
            if head in {"ite", "dite"} and len(c_txts) >= 3:
                # For ite/dite, key branches are condition, then-branch, else-branch
                cond_t = c_txts[1] if len(c_txts) >= 4 else c_txts[0]
                then_t = c_txts[-2]
                else_t = c_txts[-1]
                return f"(if {cond_t} holds then {then_t} else {else_t})", c_ids
            return f"pattern match via {self._ident(head or 'match')} over ({', '.join(c_txts)})", c_ids

        # 7. Applications, Constructors, Structures, Annotations
        if kind in {"application", "constructor", "structure", "type_ascription", "annotation"}:
            if payload.get("higher_order") and len(children) >= 1:
                fn_txt, fn_ids = self.render_expr(children[0], in_prop=False, parent_kind=kind)
                arg_txts = []
                all_ids = [nid, *fn_ids]
                for cid in children[1:]:
                    at, ai = self.render_expr(cid, in_prop=False, parent_kind=kind)
                    arg_txts.append(at)
                    all_ids.extend(ai)
                if not arg_txts:
                    return fn_txt, all_ids
                joined = ", ".join(arg_txts) if len(arg_txts) > 1 else arg_txts[0]
                if in_prop:
                    return f"{fn_txt} holds of {joined}", all_ids
                verb = "applied to" if self.spoken_flag else "of"
                return f"{fn_txt} {verb} {joined}", all_ids

            # Named constant application
            qname = head or "apply"
            if qname in BINARY_OP_PHRASES and len(children) == 2:
                a_txt, a_ids = self.render_expr(children[0], in_prop=False, parent_kind=kind)
                b_txt, b_ids = self.render_expr(children[1], in_prop=False, parent_kind=kind)
                tmpl = BINARY_OP_PHRASES[qname][1 if self.spoken_flag else 0]
                txt = tmpl.format(a_txt, b_txt)
                if parent_kind in {"application", "constructor"}:
                    txt = f"({txt})"
                return txt, [nid, *a_ids, *b_ids]

            if qname in UNARY_OP_PHRASES and len(children) == 1:
                a_txt, a_ids = self.render_expr(children[0], in_prop=False, parent_kind=kind)
                tmpl = UNARY_OP_PHRASES[qname][1 if self.spoken_flag else 0]
                return tmpl.format(a_txt), [nid, *a_ids]

            arg_txts = []
            all_ids = [nid]
            for cid in children:
                at, ai = self.render_expr(cid, in_prop=False, parent_kind=kind)
                arg_txts.append(at)
                all_ids.extend(ai)
            head_disp = self._ident(qname)
            if not arg_txts:
                return head_disp, all_ids
            if in_prop:
                return f"{head_disp} holds for {', '.join(arg_txts)}", all_ids
            return f"{head_disp} applied to ({', '.join(arg_txts)})", all_ids

        # Total defensive fallback if a future minor version introduces an optional node kind
        c_ids = [nid]
        parts = []
        for cid in children:
            ct, ci = self.render_expr(cid, in_prop=in_prop, parent_kind=kind)
            parts.append(ct)
            c_ids.extend(ci)
        return f"{kind}({', '.join(parts)})", c_ids

    def _plan_statement_clauses(self) -> list[dict[str, Any]]:
        """Unwind outer declaration telescope into ordered discourse zones (`docs/05` §Discourse plan)."""
        decl = self.ir["declaration"]
        decl_kind = decl["kind"]
        cur_id = decl["type_node"]

        # Unwind outer universal/instance/hypothesis spine for theorem/lemma/axiom statements
        preamble_items: list[dict[str, Any]] = []
        if decl_kind != "definition" or decl.get("value_node") is None:
            while cur_id in self.node_map:
                node = self.node_map[cur_id]
                kind = node["kind"]
                children = node.get("children") or []
                payload = node.get("payload") or {}
                if kind == "forall" and len(children) == 2:
                    pcls = payload.get("product_class", "")
                    if pcls in {"function_type", "dependent_function_type"}:
                        break
                    bid = (node.get("binder_ids") or [None])[0]
                    binder = self.binder_map.get(bid, {}) if bid else {}
                    role = payload.get("semantic_role") or binder.get("semantic_role", "term_variable")
                    bname = self._ident(str(payload.get("binder_name") or binder.get("display_name") or "x"))
                    preamble_items.append(
                        {
                            "outer_node_id": cur_id,
                            "zone": 1 if role == "type_parameter" else (2 if pcls == "instance_assumption" else (4 if role == "hypothesis" else 3)),
                            "role": role,
                            "product_class": pcls,
                            "binder_id": bid,
                            "binder_name": bname,
                            "domain_id": children[0],
                        }
                    )
                    cur_id = children[1]
                elif kind == "implication" and len(children) == 2:
                    hname = payload.get("hypothesis_name")
                    preamble_items.append(
                        {
                            "outer_node_id": cur_id,
                            "zone": 4,
                            "role": "hypothesis",
                            "product_class": "implication",
                            "binder_id": (node.get("binder_ids") or [None])[0],
                            "binder_name": self._ident(str(hname)) if hname else None,
                            "domain_id": children[0],
                        }
                    )
                    cur_id = children[1]
                else:
                    break

        clauses: list[dict[str, Any]] = []
        idx = 0
        while idx < len(preamble_items):
            item = preamble_items[idx]

            # Zone 1 + Zone 2 fusion when a single type parameter is immediately followed by its structure assumption (`docs/05` lines 19-26!)
            if (
                item["zone"] == 1
                and idx + 1 < len(preamble_items)
                and preamble_items[idx + 1]["zone"] == 2
            ):
                inst_item = preamble_items[idx + 1]
                inst_phrase, inst_ids, carrier = self._render_instance_assumption(inst_item["domain_id"])
                if carrier == item["binder_name"] and "is equipped with " in inst_phrase:
                    equip_tail = inst_phrase.split("is ", 1)[1]
                    dom_ids = self._subtree_ids(item["domain_id"])
                    clauses.append(
                        {
                            "id": f"c{len(clauses) + 1}",
                            "text": f"Let {item['binder_name']} be a type {equip_tail}.",
                            "node_ids": [item["outer_node_id"], *dom_ids, inst_item["outer_node_id"], *inst_ids],
                            "kind": "formal",
                            "confidence": None,
                        }
                    )
                    idx += 2
                    continue

            # Group consecutive Zone-1 or Zone-3 explicit/implicit binders with identical domain phrase!
            if item["zone"] in {1, 3}:
                role_phrase, dom_ids = self._render_type_role(item["domain_id"])
                names = [item["binder_name"]]
                covered = [item["outer_node_id"], *dom_ids]
                j = idx + 1
                while j < len(preamble_items) and preamble_items[j]["zone"] == item["zone"]:
                    nxt = preamble_items[j]
                    nxt_b = self.binder_map.get(nxt["binder_id"] or "", {})
                    # Never group if nxt depends on any binder inside the current group!
                    group_bids = {preamble_items[k]["binder_id"] for k in range(idx, j)}
                    if any(dep in group_bids for dep in (nxt_b.get("dependency_ids") or [])):
                        break
                    nxt_phrase, nxt_dom_ids = self._render_type_role(nxt["domain_id"])
                    if nxt_phrase != role_phrase:
                        break
                    names.append(nxt["binder_name"])
                    covered.extend([nxt["outer_node_id"], *nxt_dom_ids])
                    j += 1

                if len(names) == 1:
                    cl_txt = f"Let {names[0]} be {role_phrase}."
                elif len(names) == 2:
                    cl_txt = f"Let {names[0]} and {names[1]} be {self._pluralize_role(role_phrase)}."
                else:
                    joined = ", ".join(names[:-1]) + f", and {names[-1]}"
                    cl_txt = f"Let {joined} be {self._pluralize_role(role_phrase)}."

                clauses.append(
                    {
                        "id": f"c{len(clauses) + 1}",
                        "text": cl_txt,
                        "node_ids": list(dict.fromkeys(covered)),
                        "kind": "formal",
                        "confidence": None,
                    }
                )
                idx = j
                continue

            # Zone 2 standalone structure assumption
            if item["zone"] == 2:
                inst_phrase, inst_ids, _ = self._render_instance_assumption(item["domain_id"])
                clauses.append(
                    {
                        "id": f"c{len(clauses) + 1}",
                        "text": f"Assume that {inst_phrase}.",
                        "node_ids": list(dict.fromkeys([item["outer_node_id"], *inst_ids])),
                        "kind": "formal",
                        "confidence": None,
                    }
                )
                idx += 1
                continue

            # Zone 4 hypothesis
            hyp_txt, hyp_ids = self.render_expr(item["domain_id"], in_prop=True)
            if self.mode == "summary":
                # Summary mode intentionally elides hypotheses under explicit loss accounting (`docs/00` §Modes)
                for hid in [item["outer_node_id"], *hyp_ids]:
                    self.elided_entries.append(
                        {
                            "node_id": hid,
                            "reason_code": "summary_mode_hypothesis_budget",
                            "reason": "Hypothesis omitted in summary synopsis mode under explicit loss budget.",
                            "rule_id": None,
                        }
                    )
            else:
                clauses.append(
                    {
                        "id": f"c{len(clauses) + 1}",
                        "text": f"Assume that {hyp_txt}.",
                        "node_ids": list(dict.fromkeys([item["outer_node_id"], *hyp_ids])),
                        "kind": "formal",
                        "confidence": None,
                    }
                )
            idx += 1

        # Zone 5: Conclusion or Definition body
        if decl_kind == "definition" and decl.get("value_node") is not None:
            short_name = self._ident(decl["name"].split(".")[-1])
            ty_txt, ty_ids = self.render_expr(decl["type_node"], in_prop=False)
            val_txt, val_ids = self.render_expr(decl["value_node"], in_prop=False)
            clauses.append(
                {
                    "id": f"c{len(clauses) + 1}",
                    "text": f"Define {short_name} of signature {ty_txt} as {val_txt}.",
                    "node_ids": list(dict.fromkeys([*ty_ids, *val_ids])),
                    "kind": "formal",
                    "confidence": None,
                }
            )
        else:
            goal_is_prop = decl_kind in {"theorem", "lemma", "axiom", "example"} or True
            goal_txt, goal_ids = self.render_expr(cur_id, in_prop=goal_is_prop)
            prefix = "Then " if clauses else ""
            final_sent = f"{prefix}{goal_txt}."
            final_sent = final_sent[0].upper() + final_sent[1:]
            clauses.append(
                {
                    "id": f"c{len(clauses) + 1}",
                    "text": final_sent,
                    "node_ids": list(dict.fromkeys(goal_ids)),
                    "kind": "formal",
                    "confidence": None,
                }
            )

        # Pedagogical mode appends explicitly tagged `definition_expansion` explanatory clauses (`docs/02` §Explanatory additions)
        if self.mode == "pedagogical":
            seen_syms: set[str] = set()
            for sym in self.ir.get("symbols") or []:
                qname = sym["qualified_name"]
                if qname in DEFINITION_GLOSSES and qname not in seen_syms:
                    seen_syms.add(qname)
                    clauses.append(
                        {
                            "id": f"c{len(clauses) + 1}",
                            "text": DEFINITION_GLOSSES[qname],
                            "node_ids": [],
                            "kind": "definition_expansion",
                            "confidence": 1.0,
                        }
                    )

        return clauses

    def render(self) -> dict[str, Any]:
        clauses = self._plan_statement_clauses()
        loss_report, status, unaccounted = compute_loss_and_status(
            self.ir,
            clauses,
            compressed_entries=self.compressed_entries,
            elided_entries=self.elided_entries,
            explicit_unrendered=self.unrendered_entries,
            mode=self.mode,
        )

        full_text = " ".join(cl["text"] for cl in clauses)
        reg_hash = self.rule_registry.registry_hash if self.rule_registry is not None else "sha256:builtin-wp3"

        speech_obj = None
        if self.mode == "spoken":
            speech_obj = build_speech_record(
                clauses,
                verbosity=self.speech_verbosity,
                faithfulness_status=status,
            )

        artifact: dict[str, Any] = {
            "schema_version": SCHEMA_VERSION,
            "ir_hash": ir_content_hash(self.ir),
            "mode": self.mode,
            "renderer": {
                "id": f"deterministic-{self.mode}",
                "version": __version__,
                "model": None,
                "rule_registry_hash": reg_hash,
            },
            "text": full_text,
            "speech": speech_obj,
            "clauses": clauses,
            "loss": loss_report,
            "faithfulness_status": status,
            "disagreements": [],
            "warnings": self.warnings,
            "provenance": {
                "declaration": self.ir["declaration"]["name"],
                "module": self.ir["source"]["module"],
                "lean_version": self.ir["toolchain"]["lean_version"],
                "normalization_profile": self.ir["normalization_profile"],
                "unaccounted_loss": unaccounted,
            },
        }
        assert_valid(artifact, "rendering", f"render({self.ir['declaration']['name']})")
        return artifact


def render_ir(
    ir: dict[str, Any],
    *,
    mode: str = "canonical",
    speech_verbosity: str = "standard",
    rule_registry: Any | None = None,
) -> dict[str, Any]:
    """Primary entry point conforming to `render(ir, configuration, rule_registry) -> RenderingArtifact`."""
    allowed_modes = {"canonical", "spoken", "mathematical", "pedagogical", "summary"}
    if mode not in allowed_modes:
        raise ValueError(f"E302_UNSUPPORTED_RENDER_MODE: {mode!r}")
    renderer = DeterministicRenderer(
        ir,
        mode=mode,
        speech_verbosity=speech_verbosity,
        rule_registry=rule_registry,
    )
    return renderer.render()
