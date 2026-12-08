"""Governed construct rule registry, specificity matcher, collision scanner, promotion workflow, and anti-unification miner (`WP4`)."""
from __future__ import annotations

from collections import Counter
import copy
from pathlib import Path
import re
from typing import Any
import yaml

from gloss.canonical_json import canonical_sha256
from gloss.schemas import assert_valid

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_REGISTRY_DIR = ROOT / "rules" / "registry"
_SLOT_RE = re.compile(r"\{([A-Za-z0-9_]+)\}")

CLASS_PRIORITY = {
    "construct": 40,
    "compression": 35,
    "structural": 30,
    "pronunciation": 25,
    "lexical": 20,
    "normalization": 10,
    "proof_narration": 10,
}


class RuleLintError(ValueError):
    """Raised when a rule violates qualified-head, slot-coverage, or tombstone invariants."""


class RuleCollisionError(ValueError):
    """Raised when two active rules tie on head, node_kind, arity, and specificity tier."""


class RulePromotionError(PermissionError):
    """Raised when rule promotion lacks required Council/Steward reviews or attempts model self-promotion."""


def specificity_score(rule: dict[str, Any]) -> int:
    """Compute deterministic precedence score (`docs/06` §Rule registry):
    exact qualified pattern with domain constraints > generic construct > structural > lexical.
    """
    m = rule["match"]
    t_constraints = len(m.get("type_constraints") or [])
    preconds = len(m.get("preconditions") or [])
    has_kind = 1 if m.get("node_kind") else 0
    cls_base = CLASS_PRIORITY.get(rule["class"], 10)
    return t_constraints * 1000 + preconds * 200 + cls_base + has_kind


def lint_rule(rule: dict[str, Any]) -> list[str]:
    """Check semantic and template invariants beyond JSON Schema syntax."""
    assert_valid(rule, "rule", f"rule {rule.get('rule_id', '<unknown>')}")
    issues: list[str] = []

    head = rule["match"]["head"].strip()
    if not head or "*" in head or head.startswith("."):
        issues.append(f"rule {rule['rule_id']}: match.head must be an exact Lean constant name, got {head!r}")

    slots = list(rule["match"].get("slots") or [])
    if len(slots) != len(set(slots)):
        issues.append(f"rule {rule['rule_id']}: duplicate slot names in {slots}")

    loss = rule["loss_policy"]
    cov = set(loss.get("covered_slots") or [])
    comp = set(loss.get("compressed_slots") or [])
    elid = set(loss.get("elided_slots") or [])
    slot_set = set(slots)

    if (cov | comp | elid) != slot_set:
        issues.append(
            f"rule {rule['rule_id']}: loss_policy slots {(cov | comp | elid)} must partition match.slots {slot_set}"
        )
    if (cov & comp) or (cov & elid) or (comp & elid):
        issues.append(f"rule {rule['rule_id']}: overlapping slot classifications in loss_policy")

    for mode_key, tmpl in rule["renderings"].items():
        used = set(_SLOT_RE.findall(tmpl))
        unknown = used - slot_set
        if unknown:
            issues.append(f"rule {rule['rule_id']}: rendering[{mode_key}] references undeclared slots {sorted(unknown)}")
        missing_cov = cov - used
        if missing_cov and mode_key in {"canonical", "spoken"}:
            issues.append(
                f"rule {rule['rule_id']}: {mode_key} template omits covered_slots {sorted(missing_cov)}"
            )

    if rule["status"] == "approved":
        reviewers = set(rule.get("review") or [])
        required = {"Formalist", "Grammarian", "Adversary", "Verifier", "Steward"}
        if not required.issubset(reviewers):
            issues.append(
                f"rule {rule['rule_id']}: approved rule missing required Council reviews {sorted(required - reviewers)}"
            )
        proposer = str((rule.get("provenance") or {}).get("proposer") or "")
        if proposer in {"Steward"} or (reviewers == {proposer}):
            issues.append(f"rule {rule['rule_id']}: proposer {proposer!r} cannot self-approve a rule")
    if rule["status"] == "deprecated" and not rule.get("replacement_rule_id"):
        issues.append(f"rule {rule['rule_id']}: deprecated rule must record replacement_rule_id tombstone")

    return issues


class RuleRegistry:
    def __init__(self, rules: list[dict[str, Any]]) -> None:
        self.all_rules: list[dict[str, Any]] = []
        seen_ids: set[str] = set()
        for r in sorted(rules, key=lambda item: str(item.get("rule_id", ""))):
            issues = lint_rule(r)
            if issues:
                raise RuleLintError("; ".join(issues))
            rid = r["rule_id"]
            if rid in seen_ids:
                raise RuleLintError(f"Duplicate rule_id {rid!r}; rule IDs may never be reused.")
            seen_ids.add(rid)
            self.all_rules.append(copy.deepcopy(r))

        self.active_rules = [r for r in self.all_rules if r["status"] == "approved"]
        self.scan_collisions()
        self.registry_hash = canonical_sha256(self.all_rules)

        # Index active rules by (head, arity) sorted descending by specificity
        self._by_head_arity: dict[tuple[str, int], list[dict[str, Any]]] = {}
        for r in self.active_rules:
            key = (r["match"]["head"], len(r["match"].get("slots") or []))
            self._by_head_arity.setdefault(key, []).append(r)
        for key in self._by_head_arity:
            self._by_head_arity[key].sort(key=specificity_score, reverse=True)

    @classmethod
    def load_directory(cls, directory: Path = DEFAULT_REGISTRY_DIR) -> "RuleRegistry":
        rules: list[dict[str, Any]] = []
        if directory.exists():
            for p in sorted(directory.rglob("*.yaml")):
                rules.append(yaml.safe_load(p.read_text(encoding="utf-8")))
        return cls(rules)

    def scan_collisions(self) -> list[str]:
        """Detect unresolved ties among active approved rules (`docs/06` line 44)."""
        buckets: dict[tuple[str, str | None, int, int], list[str]] = {}
        for r in self.active_rules:
            m = r["match"]
            sig = (
                m["head"],
                m.get("node_kind"),
                len(m.get("slots") or []),
                specificity_score(r),
            )
            buckets.setdefault(sig, []).append(r["rule_id"])

        collisions: list[str] = []
        for sig, rids in buckets.items():
            if len(rids) > 1:
                collisions.append(f"Unresolved precedence tie at {sig}: {sorted(rids)}")
        if collisions:
            raise RuleCollisionError("; ".join(collisions))
        return collisions

    def list_rules(self, *, status: str | None = None, rule_class: str | None = None) -> list[dict[str, Any]]:
        out = self.all_rules
        if status:
            out = [r for r in out if r["status"] == status]
        if rule_class:
            out = [r for r in out if r["class"] == rule_class]
        return copy.deepcopy(out)

    def _normalize_type_sig(self, s: str) -> str:
        return re.sub(r"\s+", " ", s.replace("→", "->").replace("(", "").replace(")", "")).strip()

    def _format_type_node(
        self,
        tid: str | None,
        node_map: dict[str, dict[str, Any]],
        depth: int = 0,
    ) -> str:
        if not tid or tid not in node_map or depth > 8:
            return ""
        tn = node_map[tid]
        tk = tn.get("kind")
        cs = tn.get("children") or []
        pay = tn.get("payload") or {}
        if tk == "constant":
            return str(tn.get("head_symbol") or "")
        if tk == "variable":
            return str(pay.get("display_name") or "")
        if tk == "sort":
            return str(pay.get("sort_family") or "Type")
        if tk in {"forall", "implication"} and len(cs) == 2:
            d = self._format_type_node(cs[0], node_map, depth + 1)
            c = self._format_type_node(cs[1], node_map, depth + 1)
            return f"{d} -> {c}" if d and c else ""
        if tk in {"application", "constructor"}:
            head = str(tn.get("head_symbol") or "")
            args = [self._format_type_node(c, node_map, depth + 1) for c in cs]
            return " ".join([x for x in [head, *args] if x])
        return ""

    def _collect_node_type_context(
        self,
        node: dict[str, Any],
        *,
        ir: dict[str, Any] | None,
        node_map: dict[str, dict[str, Any]] | None,
        binder_map: dict[str, dict[str, Any]] | None,
    ) -> set[str]:
        sigs: set[str] = set()
        nmap = node_map or ({n["id"]: n for n in (ir.get("nodes") or [])} if ir else {})
        bmap = binder_map or ({b["id"]: b for b in (ir.get("binders") or [])} if ir else {})

        if node.get("type_node"):
            s = self._format_type_node(node["type_node"], nmap)
            if s:
                sigs.add(self._normalize_type_sig(s))

        for cid in node.get("children") or []:
            cn = nmap.get(cid, {})
            if cn.get("type_node"):
                s = self._format_type_node(cn["type_node"], nmap)
                if s:
                    sigs.add(self._normalize_type_sig(s))
            if cn.get("kind") == "variable":
                bid = (cn.get("payload") or {}).get("binder_id") or ((cn.get("binder_ids") or [None])[0])
                b = bmap.get(bid, {}) if bid else {}
                if b.get("type_node"):
                    s = self._format_type_node(b["type_node"], nmap)
                    if s:
                        sigs.add(self._normalize_type_sig(s))
            elif cn.get("kind") == "constant" and cn.get("head_symbol") and ir:
                for sym in ir.get("symbols") or []:
                    if sym.get("qualified_name") == cn["head_symbol"] and sym.get("type_fingerprint"):
                        sigs.add(self._normalize_type_sig(str(sym["type_fingerprint"])))

        if ir:
            for b in ir.get("binders") or []:
                if b.get("binder_kind") == "instance" and b.get("type_node"):
                    s = self._format_type_node(b["type_node"], nmap)
                    if s:
                        sigs.add(self._normalize_type_sig(s))
            head = node.get("head_symbol")
            for sym in ir.get("symbols") or []:
                if sym.get("qualified_name") == head and sym.get("type_fingerprint"):
                    sigs.add(self._normalize_type_sig(str(sym["type_fingerprint"])))

        return {s for s in sigs if s}

    def _satisfies_preconditions(
        self,
        preconditions: list[str],
        node: dict[str, Any],
        *,
        in_prop: bool | None = None,
    ) -> bool:
        for raw_pre in preconditions:
            pre = raw_pre.strip()
            if pre.startswith("importance=="):
                if node.get("importance") != pre.split("==", 1)[1].strip():
                    return False
            elif pre.startswith("arity=="):
                if str(len(node.get("children") or [])) != pre.split("==", 1)[1].strip():
                    return False
            elif pre.startswith("kind=="):
                if node.get("kind") != pre.split("==", 1)[1].strip():
                    return False
            elif pre == "in_prop":
                if in_prop is not True:
                    return False
            elif pre == "not_in_prop":
                if in_prop is not False:
                    return False
            elif pre == "has_binder":
                if not (node.get("binder_ids") or []):
                    return False
            elif pre == "higher_order":
                if not (node.get("payload") or {}).get("higher_order"):
                    return False
            else:
                # Fail closed on unrecognized precondition predicate!
                return False
        return True

    def match_rule(
        self,
        node: dict[str, Any],
        *,
        ir: dict[str, Any] | None = None,
        node_map: dict[str, dict[str, Any]] | None = None,
        binder_map: dict[str, dict[str, Any]] | None = None,
        in_prop: bool | None = None,
    ) -> dict[str, Any] | None:
        head = node.get("head_symbol")
        if not head:
            return None
        children = node.get("children") or []
        candidates = self._by_head_arity.get((head, len(children)), [])
        type_sigs: set[str] | None = None
        for r in candidates:
            m = r["match"]
            nkind = m.get("node_kind")
            if nkind and nkind != node["kind"]:
                continue
            t_constraints = list(m.get("type_constraints") or [])
            if t_constraints:
                # Fail closed when type context is absent or any constraint is unsatisfied
                if ir is None and node_map is None and binder_map is None:
                    continue
                if type_sigs is None:
                    type_sigs = self._collect_node_type_context(
                        node,
                        ir=ir,
                        node_map=node_map,
                        binder_map=binder_map,
                    )
                if not all(
                    any(self._normalize_type_sig(tc) == sig or self._normalize_type_sig(tc) in sig for sig in type_sigs)
                    for tc in t_constraints
                ):
                    continue
            preconds = list(m.get("preconditions") or [])
            if preconds and not self._satisfies_preconditions(preconds, node, in_prop=in_prop):
                continue
            return r
        return None

    def match_and_render(
        self,
        node: dict[str, Any],
        renderer: Any,
        *,
        mode: str = "mathematical",
        in_prop: bool | None = None,
    ) -> tuple[str, list[str]] | None:
        rule = self.match_rule(
            node,
            ir=getattr(renderer, "ir", None),
            node_map=getattr(renderer, "node_map", None),
            binder_map=getattr(renderer, "binder_map", None),
            in_prop=in_prop,
        )
        if rule is None:
            return None

        renderings = rule["renderings"]
        tmpl_key = "spoken" if mode == "spoken" else ("mathematical" if mode == "mathematical" else "canonical")
        tmpl = renderings.get(tmpl_key) or renderings.get("canonical")
        if not tmpl:
            return None

        slots = list(rule["match"].get("slots") or [])
        children = list(node.get("children") or [])
        loss_pol = rule["loss_policy"]
        cov_slots = set(loss_pol.get("covered_slots") or slots)
        comp_slots = set(loss_pol.get("compressed_slots") or [])
        elid_slots = set(loss_pol.get("elided_slots") or [])

        slot_texts: dict[str, str] = {}
        covered_ids: list[str] = [node["id"]]

        for sname, cid in zip(slots, children):
            stxt, sids = renderer.render_expr(cid, in_prop=False, parent_kind=node["kind"])
            slot_texts[sname] = stxt
            if sname in cov_slots:
                covered_ids.extend(sids)
            elif sname in comp_slots:
                for sid in sids:
                    renderer.compressed_entries.append(
                        {
                            "node_id": sid,
                            "reason_code": "rule_compressed_slot",
                            "reason": f"Slot '{sname}' compressed by rule {rule['rule_id']}.",
                            "rule_id": rule["rule_id"],
                        }
                    )
            elif sname in elid_slots:
                for sid in sids:
                    renderer.elided_entries.append(
                        {
                            "node_id": sid,
                            "reason_code": "rule_elided_slot",
                            "reason": f"Slot '{sname}' elided by rule {rule['rule_id']}.",
                            "rule_id": rule["rule_id"],
                        }
                    )

        if loss_pol["classification"] == "compression" and mode == "mathematical":
            # Mark head node as covered, or record compression metadata transparently
            pass

        rendered = tmpl.format(**slot_texts)
        return rendered, covered_ids


def promote_candidate_rule(
    candidate: dict[str, Any],
    existing_registry: RuleRegistry,
    *,
    council_reviews: list[str],
    approver_role: str,
) -> dict[str, Any]:
    """Governed rule promotion gate (`docs/06` §Promotion workflow & `ADR-0005`).
    Models may propose candidates, but only Steward with full Council review may promote to `approved`.
    """
    proposer = str(candidate.get("provenance", {}).get("proposer", ""))
    if approver_role != "Steward":
        raise RulePromotionError(f"Only Steward may promote a rule to approved (got {approver_role!r}).")
    if "model" in approver_role.lower() or approver_role == proposer:
        raise RulePromotionError("Proposer or learned model cannot self-promote a rule.")

    required = {"Formalist", "Grammarian", "Adversary", "Verifier", "Steward"}
    review_set = set(council_reviews) | {approver_role}
    if not required.issubset(review_set):
        raise RulePromotionError(f"Missing required Council reviews for promotion: {sorted(required - review_set)}")

    promoted = copy.deepcopy(candidate)
    promoted["status"] = "approved"
    promoted["review"] = sorted(review_set)

    # Verify lint + zero collision when added to existing registry
    RuleRegistry([*existing_registry.all_rules, promoted])
    return promoted


def mine_construct_candidates(
    irs: list[dict[str, Any]],
    *,
    existing_registry: RuleRegistry | None = None,
    min_support: int = 2,
) -> list[dict[str, Any]]:
    """Mine recurring normalized IR application subgraphs via structural anti-unification (`docs/06` §Candidate mining)."""
    registered_heads = (
        {(r["match"]["head"], len(r["match"].get("slots") or [])) for r in existing_registry.active_rules}
        if existing_registry
        else set()
    )
    skip_primitives = {
        "HAdd.hAdd",
        "Add.add",
        "HSub.hSub",
        "Sub.sub",
        "HMul.hMul",
        "Mul.mul",
        "HDiv.hDiv",
        "Div.div",
        "HPow.hPow",
        "Pow.pow",
        "Inv.inv",
        "Neg.neg",
        "OfNat.ofNat",
    }

    pattern_counts: Counter[tuple[str, str, int, tuple[str, ...]]] = Counter()
    examples_by_sig: dict[tuple[str, str, int], list[str]] = {}

    for ir in irs:
        nmap = {n["id"]: n for n in ir.get("nodes") or []}
        decl_name = ir.get("declaration", {}).get("name", "unknown")
        for n in ir.get("nodes") or []:
            head = n.get("head_symbol")
            if not head or head in skip_primitives:
                continue
            if n["kind"] not in {"application", "relation", "coercion"}:
                continue
            children = n.get("children") or []
            arity = len(children)
            if arity == 0:
                continue
            # Anti-unify child node kinds into generalized typed slot pattern
            child_kinds = tuple(nmap[cid]["kind"] if cid in nmap else "any" for cid in children)
            pattern_counts[(head, n["kind"], arity, child_kinds)] += 1
            base_key = (head, n["kind"], arity)
            ex_list = examples_by_sig.setdefault(base_key, [])
            if decl_name not in ex_list and len(ex_list) < 5:
                ex_list.append(decl_name)

    # Aggregate across anti-unified child patterns per (head, kind, arity)
    grouped: dict[tuple[str, str, int], int] = Counter()
    generalized_slots: dict[tuple[str, str, int], list[str]] = {}
    for (head, kind, arity, ckinds), cnt in pattern_counts.items():
        key = (head, kind, arity)
        grouped[key] += cnt
        if key not in generalized_slots:
            generalized_slots[key] = [ck for ck in ckinds]
        else:
            generalized_slots[key] = [
                a if a == b else "term_hole"
                for a, b in zip(generalized_slots[key], ckinds)
            ]

    candidates: list[dict[str, Any]] = []
    for (head, kind, arity), freq in grouped.items():
        if freq < min_support:
            continue
        already = (head, arity) in registered_heads
        # Compression benefit heuristic: qualified namespace depth + arity boilerplate saved
        compression_benefit = round(len(head.split(".")) * 0.6 + arity * 0.4, 3)
        score = round(freq * compression_benefit, 3)
        candidates.append(
            {
                "head": head,
                "node_kind": kind,
                "arity": arity,
                "anti_unified_slot_kinds": generalized_slots[(head, kind, arity)],
                "frequency": freq,
                "already_registered": already,
                "compression_benefit": compression_benefit,
                "priority_score": score,
                "sample_declarations": examples_by_sig.get((head, kind, arity), []),
            }
        )

    candidates.sort(key=lambda c: (-c["priority_score"], c["head"]))
    return candidates
