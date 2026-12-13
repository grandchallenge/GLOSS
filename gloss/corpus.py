"""7-layer immutable corpus builder, provenance/license auditor, grouped leakage-free splitter, and IAA (`WP6`)."""
from __future__ import annotations

from collections import Counter
import hashlib
from pathlib import Path
from typing import Any

from gloss import SCHEMA_VERSION, __version__
from gloss.canonical_json import canonical_dumps, canonical_sha256
from gloss.ir import _alpha_canonical_signature, validate_ir_invariants
from gloss.normalize import normalize_ir
from gloss.schemas import assert_valid

VALID_LAYERS = {
    "raw-formal",
    "extracted-ir",
    "deterministic-renderings",
    "human-annotations",
    "synthetic-renderings",
    "backtranslations",
    "benchmark",
}

VALID_SPLITS = {
    "dev",
    "public_test",
    "private_conformance",
    "adversarial_mutation",
    "future_toolchain",
}

MUTABLE_PLACEHOLDER_COMMITS = {
    "",
    "unknown",
    "none",
    "uncommitted",
    "dirty",
    "local",
    "cached",
    "interactive",
    "api",
    "sandbox",
}


class CorpusQuarantineError(ValueError):
    """Raised when a candidate corpus item fails provenance, license, metavariable, or layer-isolation checks."""


def compute_alpha_signature_hash(ir: dict[str, Any]) -> str:
    """Compute normalized `logical_core` alpha-isomorphism signature digest for cross-namespace duplicate detection."""
    norm = normalize_ir(ir, "logical_core")
    val_node = (norm.get("declaration") or {}).get("value_node")
    sig_obj = {
        "type_sig": repr(_alpha_canonical_signature(norm)),
        "value_sig": repr(_alpha_canonical_signature(norm, val_node)) if val_node else None,
    }
    return canonical_sha256(sig_obj)


def _namespace_family_key(ir: dict[str, Any]) -> str:
    decl_name = ir.get("declaration", {}).get("name", "unknown")
    parts = decl_name.split(".")
    ns_prefix = ".".join(parts[:-1]) if len(parts) > 1 else parts[0]
    short = parts[-1]
    short_family = "_".join(short.split("_")[:3]) if "_" in short else short[:8]
    return f"{ns_prefix}|{short_family}"


def compute_contamination_group(ir: dict[str, Any], *, group_override: str | None = None) -> str:
    """Group declarations by namespace family and alpha-normalized proposition skeleton
    so splits never leak namespace families OR cross-namespace structural duplicates (`docs/08` §Dataset splits).
    """
    if group_override:
        return group_override
    fam_key = _namespace_family_key(ir)
    alpha_h = compute_alpha_signature_hash(ir)
    fam_hash = hashlib.sha256(f"{fam_key}|{alpha_h}".encode("utf-8")).hexdigest()[:12]
    return f"grp_{fam_hash}"


def assign_split_from_group(contamination_group: str) -> str:
    """Deterministically assign an entire contamination group to one evaluation split."""
    bucket = int(hashlib.sha256(contamination_group.encode("utf-8")).hexdigest()[:8], 16) % 100
    if bucket < 50:
        return "dev"
    if bucket < 70:
        return "public_test"
    if bucket < 85:
        return "private_conformance"
    if bucket < 95:
        return "adversarial_mutation"
    return "future_toolchain"


def _artifact_looks_synthetic(art: dict[str, Any]) -> bool:
    if not isinstance(art, dict):
        return False
    if art.get("is_synthetic") is True or art.get("kind") in {"synthetic_rendering", "rendering"}:
        return True
    prov = art.get("provenance")
    if isinstance(prov, dict) and prov.get("is_synthetic") is True:
        return True
    rend = art.get("renderer")
    if isinstance(rend, dict):
        if rend.get("model") is not None:
            return True
        rid = str(rend.get("id") or "")
        if rid.startswith(("constrained-ensemble", "lean-deterministic", "python-deterministic", "deterministic")):
            return True
    return False


def build_corpus_record(
    *,
    record_id: str,
    layer: str,
    ir: dict[str, Any],
    artifacts: list[dict[str, Any]],
    license_spdx: str = "Apache-2.0",
    license_notice: str = "Grand Challenge Labs / Mathlib4 Apache-2.0",
    source_url: str = "https://github.com/grandchallenge/GLOSS",
    source_commit: str | None = None,
    reviewer_code: str | None = None,
    is_synthetic: bool = False,
    allow_opaque_root: bool = False,
    contamination_group_override: str | None = None,
) -> dict[str, Any]:
    """Validate quality & provenance filters and emit an immutable `CorpusRecord` (`schemas/corpus_record.schema.json`)."""
    if layer not in VALID_LAYERS:
        raise CorpusQuarantineError(f"Unknown corpus layer {layer!r}")

    # Strict quarantine: synthetic data or machine-rendered artifacts can NEVER enter `human-annotations` (`docs/08` line 15)
    if layer == "human-annotations":
        if is_synthetic or any(_artifact_looks_synthetic(a) for a in artifacts):
            raise CorpusQuarantineError(
                "QUARANTINE: synthetic or machine-rendered artifact prohibited in human-annotations layer."
            )
        if not reviewer_code or not str(reviewer_code).strip():
            raise CorpusQuarantineError("QUARANTINE: human-annotations record requires explicit human reviewer_code.")

    # Never allow an explicitly passed empty/mutable source_commit to be masked by IR fallback!
    if source_commit is not None:
        commit = source_commit.strip()
    else:
        commit = str(ir.get("source", {}).get("commit") or ir.get("toolchain", {}).get("project_commit") or "").strip()

    if commit.lower() in MUTABLE_PLACEHOLDER_COMMITS:
        raise CorpusQuarantineError(f"QUARANTINE: missing or mutable placeholder source commit {commit!r}.")
    if not license_spdx.strip():
        raise CorpusQuarantineError("QUARANTINE: missing license SPDX identifier.")

    ir_issues = validate_ir_invariants(ir)
    if ir_issues:
        raise CorpusQuarantineError(f"QUARANTINE: IR invariant failure: {'; '.join(ir_issues)}")

    node_map = {n["id"]: n for n in ir.get("nodes") or []}
    root_node = node_map.get(ir["root_node"], {})
    if root_node.get("kind") == "opaque_lean_expr" and not allow_opaque_root:
        raise CorpusQuarantineError("QUARANTINE: unsupported opaque root node.")

    alpha_hash = compute_alpha_signature_hash(ir)
    cgroup = compute_contamination_group(ir, group_override=contamination_group_override)
    split = assign_split_from_group(cgroup)
    ir_hash = canonical_sha256(ir)

    record = {
        "record_id": record_id,
        "layer": layer,
        "source": {
            "url": source_url,
            "commit": commit,
            "module": ir["source"]["module"],
            "file": ir["source"].get("file"),
            "declaration_name": ir["declaration"]["name"],
            "source_hash": ir["source"]["source_hash"],
        },
        "artifacts": artifacts,
        "provenance": {
            "schema_version": SCHEMA_VERSION,
            "producer_version": __version__,
            "lean_version": ir["toolchain"]["lean_version"],
            "mathlib_version": ir["toolchain"].get("mathlib_version"),
            "extractor_commit": ir["toolchain"]["extractor_commit"],
            "ir_hash": ir_hash,
            "alpha_signature_hash": alpha_hash,
            "is_synthetic": is_synthetic,
            "reviewer_code": reviewer_code,
        },
        "split": split,
        "contamination_group": cgroup,
        "license": {
            "spdx_id": license_spdx,
            "notice": license_notice,
            "redistributable": license_spdx in {"Apache-2.0", "MIT", "CC-BY-4.0"},
        },
    }
    assert_valid(record, "corpus_record", f"CorpusRecord({record_id})")
    return record


def _compute_joint_contamination_groups(irs: list[dict[str, Any]]) -> dict[str, str]:
    """Union-Find connected components merging declarations that share EITHER a namespace family OR a normalized
    alpha-isomorphic proposition skeleton, guaranteeing zero family leakage AND zero cross-namespace alpha leakage."""
    parent: dict[str, str] = {}

    def find(x: str) -> str:
        while parent.setdefault(x, x) != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: str, b: str) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            if ra < rb:
                parent[rb] = ra
            else:
                parent[ra] = rb

    decl_keys: list[tuple[str, str, str]] = []
    for ir in irs:
        dname = ir["declaration"]["name"]
        fkey = f"fam:{_namespace_family_key(ir)}"
        akey = f"alpha:{compute_alpha_signature_hash(ir)}"
        union(fkey, akey)
        decl_keys.append((dname, fkey, akey))

    comp_members: dict[str, list[str]] = {}
    for _, fkey, akey in decl_keys:
        root = find(fkey)
        comp_members.setdefault(root, []).extend([fkey, akey])

    root_to_grp: dict[str, str] = {}
    for root, members in comp_members.items():
        canonical_rep = "|".join(sorted(set(members)))
        h = hashlib.sha256(canonical_rep.encode("utf-8")).hexdigest()[:12]
        root_to_grp[root] = f"grp_{h}"

    return {dname: root_to_grp[find(fkey)] for dname, fkey, _ in decl_keys}


def build_pilot_corpus_from_irs(
    irs: list[dict[str, Any]],
    renderings_by_decl: dict[str, dict[str, Any]],
    *,
    source_commit: str,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Construct immutable corpus records + retained failure/quarantine ledger (`prompts/07` line 21)."""
    accepted: list[dict[str, Any]] = []
    quarantine_ledger: list[dict[str, Any]] = []
    joint_groups = _compute_joint_contamination_groups(irs)

    for idx, ir in enumerate(irs, start=1):
        decl = ir["declaration"]["name"]
        grp = joint_groups.get(decl)
        try:
            ir_rec = build_corpus_record(
                record_id=f"corp.ir.{idx:05d}",
                layer="extracted-ir",
                ir=ir,
                artifacts=[{"kind": "semantic_ir", "hash": canonical_sha256(ir)}],
                source_commit=source_commit,
                contamination_group_override=grp,
            )
            accepted.append(ir_rec)

            if decl in renderings_by_decl:
                art = renderings_by_decl[decl]
                det_rec = build_corpus_record(
                    record_id=f"corp.det.{idx:05d}",
                    layer="deterministic-renderings",
                    ir=ir,
                    artifacts=[
                        {
                            "kind": "rendering",
                            "mode": art["mode"],
                            "faithfulness_status": art["faithfulness_status"],
                            "hash": canonical_sha256(art),
                            "text": art["text"],
                        }
                    ],
                    source_commit=source_commit,
                    contamination_group_override=grp,
                )
                accepted.append(det_rec)
        except CorpusQuarantineError as exc:
            quarantine_ledger.append({"declaration": decl, "reason": str(exc)})

    return accepted, quarantine_ledger


def audit_split_leakage(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Audit corpus records for cross-split contamination of contamination_group, declaration, IR hash, or alpha-signature."""
    groups_to_splits: dict[str, set[str]] = {}
    decls_to_splits: dict[str, set[str]] = {}
    ir_hashes_to_splits: dict[str, set[str]] = {}
    alpha_hashes_to_splits: dict[str, set[str]] = {}
    split_counts: Counter[str] = Counter()
    layer_counts: Counter[str] = Counter()

    for rec in records:
        assert_valid(rec, "corpus_record")
        sp = rec["split"]
        cg = rec.get("contamination_group") or "none"
        decl = rec["source"]["declaration_name"]
        ir_h = rec["provenance"]["ir_hash"]
        alpha_h = rec["provenance"].get("alpha_signature_hash")

        split_counts[sp] += 1
        layer_counts[rec["layer"]] += 1
        groups_to_splits.setdefault(cg, set()).add(sp)
        decls_to_splits.setdefault(decl, set()).add(sp)
        ir_hashes_to_splits.setdefault(ir_h, set()).add(sp)
        if alpha_h:
            alpha_hashes_to_splits.setdefault(alpha_h, set()).add(sp)

        if rec["layer"] == "human-annotations":
            if rec["provenance"].get("is_synthetic") or any(_artifact_looks_synthetic(a) for a in rec.get("artifacts") or []):
                raise CorpusQuarantineError(f"Human/synthetic contamination in {rec['record_id']}")

    leaked_groups = {g: sorted(sps) for g, sps in groups_to_splits.items() if len(sps) > 1}
    leaked_decls = {d: sorted(sps) for d, sps in decls_to_splits.items() if len(sps) > 1}
    leaked_hashes = {h: sorted(sps) for h, sps in ir_hashes_to_splits.items() if len(sps) > 1}
    leaked_alphas = {a: sorted(sps) for a, sps in alpha_hashes_to_splits.items() if len(sps) > 1}

    passed = not leaked_groups and not leaked_decls and not leaked_hashes and not leaked_alphas
    return {
        "passed": passed,
        "total_records": len(records),
        "split_counts": dict(split_counts),
        "layer_counts": dict(layer_counts),
        "leaked_contamination_groups": leaked_groups,
        "leaked_declarations": leaked_decls,
        "leaked_ir_hashes": leaked_hashes,
        "leaked_alpha_signatures": leaked_alphas,
    }


def compute_annotator_agreement(
    paired_annotations: list[dict[str, Any]],
) -> dict[str, Any]:
    """Compute Cohen's kappa on binary faithfulness judgments and clause-node alignment F1 (`docs/08` §Human annotation)."""
    if not paired_annotations:
        return {"count": 0, "cohens_kappa": 1.0, "mean_alignment_f1": 1.0, "adjudication_required_ids": []}

    n = len(paired_annotations)
    agree = 0
    a_yes = 0
    b_yes = 0
    f1_scores: list[float] = []
    adjudicate_ids: list[str] = []

    for item in paired_annotations:
        aa = bool(item["annotator_a_accept"])
        bb = bool(item["annotator_b_accept"])
        if aa == bb:
            agree += 1
        else:
            adjudicate_ids.append(str(item["item_id"]))
        if aa:
            a_yes += 1
        if bb:
            b_yes += 1

        set_a = set(item.get("annotator_a_nodes") or [])
        set_b = set(item.get("annotator_b_nodes") or [])
        if not set_a and not set_b:
            f1 = 1.0
        elif not set_a or not set_b:
            f1 = 0.0
            if str(item["item_id"]) not in adjudicate_ids:
                adjudicate_ids.append(str(item["item_id"]))
        else:
            inter = len(set_a & set_b)
            f1 = (2.0 * inter) / (len(set_a) + len(set_b))
            if f1 < 0.8 and str(item["item_id"]) not in adjudicate_ids:
                adjudicate_ids.append(str(item["item_id"]))
        f1_scores.append(f1)

    p_o = agree / n
    p_yes = (a_yes / n) * (b_yes / n)
    p_no = ((n - a_yes) / n) * ((n - b_yes) / n)
    p_e = p_yes + p_no
    kappa = 1.0 if abs(1.0 - p_e) < 1e-9 else (p_o - p_e) / (1.0 - p_e)

    return {
        "count": n,
        "observed_agreement": round(p_o, 4),
        "cohens_kappa": round(kappa, 4),
        "mean_alignment_f1": round(sum(f1_scores) / n, 4),
        "adjudication_required_ids": adjudicate_ids,
    }


def write_corpus_jsonl(records: list[dict[str, Any]], output_path: Path) -> str:
    """Write deterministic JSONL corpus layer and return its SHA-256 digest."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    lines = [canonical_dumps(r) for r in records]
    payload = ("\n".join(lines) + "\n").encode("utf-8")
    output_path.write_bytes(payload)
    return "sha256:" + hashlib.sha256(payload).hexdigest()
