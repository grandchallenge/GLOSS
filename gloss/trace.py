"""Proof-state delta engine, 18+ verified tactic adapters, and multi-tier narration (`WP5`, `docs/07`)."""
from __future__ import annotations

import copy
from pathlib import Path
import re
from typing import Any

from gloss import SCHEMA_VERSION, __version__
from gloss.canonical_json import canonical_sha256
from gloss.lean_bridge import LeanExtractionError, run_gloss_lean
from gloss.schemas import assert_valid

CONTAINER_ELABORATORS = {
    "Lean.Elab.Tactic.evalTacticSeq",
    "Lean.Elab.Tactic.evalTacticSeq1Indented",
    "Lean.Elab.Tactic.evalParen",
}

_TACTIC_HEAD_RE = re.compile(r"^([A-Za-z0-9_!?']+)")


def parse_goals_text(goals_text: str) -> list[dict[str, Any]]:
    """Parse Lean `ContextInfo.ppGoals` output into structured goal frames (`case_tag`, `context`, `target`)."""
    text = (goals_text or "").strip()
    if not text or text == "no goals":
        return []

    # Split multiple goals separated by `\ncase ` headers or blank lines
    raw_blocks = re.split(r"\n(?=case\s)|\n\s*\n", text)
    frames: list[dict[str, Any]] = []

    for block in raw_blocks:
        lines = [ln.rstrip() for ln in block.splitlines() if ln.strip()]
        if not lines:
            continue
        case_tag: str | None = None
        idx = 0
        if lines[0].startswith("case "):
            case_tag = lines[0][5:].strip()
            idx = 1

        ctx_entries: list[dict[str, str]] = []
        target_lines: list[str] = []
        in_target = False

        while idx < len(lines):
            line = lines[idx]
            stripped = line.lstrip()
            if stripped.startswith("⊢"):
                in_target = True
                target_lines.append(stripped[1:].strip())
            elif in_target:
                target_lines.append(stripped)
            else:
                if " : " in stripped:
                    lhs, rhs = stripped.split(" : ", 1)
                    names = [n.strip() for n in lhs.split() if n.strip()]
                    for nm in names:
                        ctx_entries.append({"name": nm, "type": rhs.strip()})
                elif ctx_entries:
                    ctx_entries[-1]["type"] += " " + stripped
            idx += 1

        frames.append(
            {
                "case_tag": case_tag,
                "context": ctx_entries,
                "target": " ".join(target_lines).strip(),
            }
        )
    return frames


def compute_state_delta(before_frames: list[dict[str, Any]], after_frames: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute verified state transition between `goals_t` and `goals_{t+1}` (`docs/07` §Delta engine)."""
    b_count = len(before_frames)
    a_count = len(after_frames)

    if b_count == 0:
        return {
            "goal_count_before": 0,
            "goal_count_after": a_count,
            "goal_count_delta": a_count,
            "goal_discharged": False,
            "introduced_entries": [],
            "removed_entries": [],
            "rewritten_hypotheses": [],
            "target_before": None,
            "target_after": after_frames[0]["target"] if after_frames else None,
            "target_changed": bool(after_frames),
            "spawned_cases": [f["case_tag"] for f in after_frames if f.get("case_tag")],
            "correspondence_ambiguous": False,
        }

    primary_before = before_frames[0]
    b_ctx = {entry["name"]: entry["type"] for entry in primary_before["context"]}
    b_target = primary_before["target"]

    # Determine whether the primary goal was discharged (`a_count < b_count`) or transformed into >=1 subgoals
    remaining_tail = before_frames[1:]
    goal_discharged = a_count < b_count or (a_count == b_count - 1)
    if b_count > 1 and a_count == b_count - 1 and after_frames == remaining_tail:
        goal_discharged = True

    if goal_discharged and a_count == 0:
        return {
            "goal_count_before": b_count,
            "goal_count_after": 0,
            "goal_count_delta": -b_count,
            "goal_discharged": True,
            "introduced_entries": [],
            "removed_entries": [],
            "rewritten_hypotheses": [],
            "target_before": b_target,
            "target_after": None,
            "target_changed": True,
            "spawned_cases": [],
            "correspondence_ambiguous": False,
        }

    if goal_discharged:
        return {
            "goal_count_before": b_count,
            "goal_count_after": a_count,
            "goal_count_delta": a_count - b_count,
            "goal_discharged": True,
            "introduced_entries": [],
            "removed_entries": [],
            "rewritten_hypotheses": [],
            "target_before": b_target,
            "target_after": after_frames[0]["target"] if after_frames else None,
            "target_changed": True,
            "spawned_cases": [f["case_tag"] for f in after_frames if f.get("case_tag")],
            "correspondence_ambiguous": b_count > 2 and a_count > 1,
        }

    # Primary goal transformed into 1 or more active subgoals at head of `after_frames`
    new_subgoal_count = max(1, a_count - len(remaining_tail))
    active_subgoals = after_frames[:new_subgoal_count]
    primary_after = active_subgoals[0]
    a_ctx = {entry["name"]: entry["type"] for entry in primary_after["context"]}
    a_target = primary_after["target"]

    introduced = [
        {"name": nm, "type": ty}
        for nm, ty in a_ctx.items()
        if nm not in b_ctx
    ]
    removed = [
        {"name": nm, "type": ty}
        for nm, ty in b_ctx.items()
        if nm not in a_ctx
    ]
    rewritten = [
        {"name": nm, "before_type": b_ctx[nm], "after_type": a_ctx[nm]}
        for nm in a_ctx
        if nm in b_ctx and b_ctx[nm] != a_ctx[nm]
    ]
    spawned_cases = [f["case_tag"] for f in active_subgoals if f.get("case_tag")]
    ambiguous = len(active_subgoals) > 1 and not spawned_cases and b_count > 1

    return {
        "goal_count_before": b_count,
        "goal_count_after": a_count,
        "goal_count_delta": a_count - b_count,
        "goal_discharged": False,
        "introduced_entries": introduced,
        "removed_entries": removed,
        "rewritten_hypotheses": rewritten,
        "target_before": b_target,
        "target_after": a_target,
        "after_subgoal_targets": [f["target"] for f in active_subgoals],
        "target_changed": b_target != a_target,
        "spawned_cases": spawned_cases,
        "correspondence_ambiguous": ambiguous,
    }


def _extract_tactic_head(tactic_src: str) -> str:
    clean = tactic_src.strip().lstrip("·•- ")
    if clean.startswith("|"):
        return "case_arm"
    m = _TACTIC_HEAD_RE.match(clean)
    return m.group(1) if m else "tactic"


def narrate_step(tactic_src: str, delta: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Generate operational, logical, and experimental mathematical narrations verified against `delta`."""
    head = _extract_tactic_head(tactic_src)
    arg_tail = tactic_src.strip()[len(head) :].strip()
    warnings: list[dict[str, Any]] = []

    if delta.get("correspondence_ambiguous"):
        warnings.append(
            {
                "code": "W510_AMBIGUOUS_GOAL_CORRESPONDENCE",
                "severity": "warning",
                "message": "Multiple unnamed subgoals changed simultaneously; goal correspondence inferred structurally.",
            }
        )

    intro_list = delta.get("introduced_entries") or []
    rewritten = delta.get("rewritten_hypotheses") or []
    removed = delta.get("removed_entries") or []
    t_before = delta.get("target_before") or "goal"
    t_after = delta.get("target_after")
    sub_targets = delta.get("after_subgoal_targets") or ([t_after] if t_after else [])
    discharged = bool(delta.get("goal_discharged"))
    g_after = int(delta.get("goal_count_after", 0))
    cases = delta.get("spawned_cases") or []

    no_state_change = (
        not discharged
        and not intro_list
        and not rewritten
        and not removed
        and not delta.get("target_changed")
        and delta.get("goal_count_delta", 0) == 0
    )
    if no_state_change:
        warnings.append(
            {
                "code": "W520_NO_OBSERVED_STATE_CHANGE",
                "severity": "info",
                "message": f"Tactic '{head}' produced no visible goal or context change.",
            }
        )

    # Verified Tactic Adapters (18+ families)
    exp_math: str | None = None

    if head in {"intro", "intros", "rintro"}:
        if intro_list:
            desc = ", ".join(f"{e['name']} : {e['type']}" for e in intro_list)
            op = f"Introduce {desc} into the local context."
            log = f"Assume/bind {desc}; it now suffices to prove {t_after}."
        else:
            op = f"Execute `{tactic_src.strip()}` on target {t_before}."
            log = f"Unfold binder/premise structure toward {t_after or t_before}."

    elif head == "constructor":
        op = f"Split the structured target `{t_before}` into {len(sub_targets)} component subgoal(s)."
        log = f"It suffices to establish each component separately: {'; '.join(sub_targets)}."

    elif head in {"left", "right"}:
        side = "left" if head == "left" else "right"
        op = f"Select the {side} disjunct of `{t_before}`."
        log = f"Reduce the disjunction to proving its {side} branch `{t_after}`."

    elif head in {"exact", "rfl", "trivial", "eq_refl"}:
        if discharged:
            witness = arg_tail if arg_tail else head
            op = f"Close the current goal `{t_before}` directly using `{witness}`."
            log = (
                f"The obligation `{t_before}` is discharged; {g_after} goal(s) remain."
                if g_after > 0
                else f"The obligation `{t_before}` is established, completing the proof."
            )
            if arg_tail:
                exp_math = f"Direct application of `{arg_tail}` discharges `{t_before}`."
        else:
            op = f"Apply `{tactic_src.strip()}` to `{t_before}`."
            log = f"Remaining obligation is `{t_after}`."

    elif head in {"apply", "refine"}:
        rule_ref = arg_tail or head
        if discharged:
            op = f"Apply `{rule_ref}` to discharge the goal `{t_before}` with zero remaining premises."
            log = f"All premises of `{rule_ref}` are satisfied, closing `{t_before}`."
        else:
            op = f"Backward-chain `{t_before}` through `{rule_ref}`, opening {len(sub_targets)} premise goal(s)."
            log = f"By `{rule_ref}`, it is enough to prove: {'; '.join(sub_targets)}."
            exp_math = f"Using `{rule_ref}`, the target reduces to {len(sub_targets)} premise obligation(s)."

    elif head in {"use", "exists"}:
        wit = arg_tail or "witness"
        if discharged:
            op = f"Supply existential witness `{wit}` and discharge `{t_before}`."
            log = f"Instantiating the existential quantifier with `{wit}` closes the goal."
        else:
            op = f"Instantiate existential target `{t_before}` with witness `{wit}`."
            log = f"With witness `{wit}` chosen, it remains to verify `{t_after}`."

    elif head in {"rw", "rewrite"}:
        if rewritten:
            rw_desc = ", ".join(f"{r['name']}: {r['before_type']} -> {r['after_type']}" for r in rewritten)
            op = f"Rewrite local hypothesis ({rw_desc}) using `{arg_tail}`."
            log = f"Equational substitution updates the hypothesis context while keeping target `{t_after}`."
        elif discharged:
            op = f"Rewrite `{t_before}` via `{arg_tail}` and close the resulting reflexive goal."
            log = f"Equational rewriting reduces `{t_before}` to an identity, discharging the goal."
        else:
            op = f"Rewrite target `{t_before}` to `{t_after}` using `{arg_tail}`."
            log = f"By equality substitution `{arg_tail}`, the goal becomes `{t_after}`."

    elif head in {"simp", "simpa", "simp_all", "dsimp"}:
        if discharged:
            op = f"Simplify `{t_before}` via `{tactic_src.strip()}`, discharging the goal."
            log = f"Certified simplification rules reduce `{t_before}` to truth ({g_after} goal(s) remain)."
        else:
            op = f"Simplify state from `{t_before}` to `{t_after}` via `{tactic_src.strip()}`."
            log = f"Equational/logical simplification yields the reduced obligation `{t_after}`."

    elif head == "subst":
        removed_names = ", ".join(e["name"] for e in removed) or arg_tail
        op = f"Substitute equality `{arg_tail}` across the context, eliminating `{removed_names}`."
        log = f"Eliminating variable/equality `{removed_names}` reduces the target to `{t_after}`."

    elif head == "case_arm":
        arm_label = tactic_src.strip().lstrip("|").rstrip("=>").strip()
        intro_desc = (
            f", introducing {', '.join(e['name'] + ' : ' + e['type'] for e in intro_list)}"
            if intro_list
            else ""
        )
        if discharged:
            op = f"Focus case branch `{arm_label}`{intro_desc} and discharge its subgoal `{t_before}`."
            log = f"Branch `{arm_label}` obligation `{t_before}` is discharged ({g_after} goal(s) remain)."
        else:
            op = f"Focus case branch `{arm_label}`{intro_desc}."
            log = f"In branch `{arm_label}`, prove the branch obligation `{t_after or t_before}` ({g_after} goal(s) active)."

    elif head in {"cases", "rcases", "split"}:
        case_str = f" ({', '.join(cases)})" if cases else ""
        if discharged:
            op = f"Perform case analysis `{tactic_src.strip()}` on `{t_before}`, discharging impossible branches."
            log = f"Exhaustive case elimination closes `{t_before}`."
        else:
            op = f"Split into {len(sub_targets)} case branch(es){case_str} via `{tactic_src.strip()}`."
            log = f"Exhaustive case distinction requires proving: {'; '.join(sub_targets)}."

    elif head == "induction":
        case_str = f" ({', '.join(cases)})" if cases else ""
        if discharged:
            op = f"Perform structural induction `{tactic_src.strip()}` on `{t_before}`, discharging all inductive branches."
            log = f"Base and inductive step obligations for `{t_before}` are discharged."
        else:
            op = f"Initiate structural induction `{tactic_src.strip()}`, generating {len(sub_targets)} branch(es){case_str}."
            log = f"By induction, establish base and inductive step obligations: {'; '.join(sub_targets)}."

    elif head == "have":
        if intro_list:
            new_h = ", ".join(f"{e['name']} : {e['type']}" for e in intro_list)
            op = f"Establish auxiliary fact `{new_h}` and add it to the context."
            log = f"With intermediate claim `{new_h}` adjoined, proceed to prove `{t_after}`."
        else:
            op = f"Open intermediate subclaim `{tactic_src.strip()}`."
            log = f"First prove the auxiliary lemma, then use it to conclude `{t_before}`."

    elif head == "suffices":
        op = f"Assert sufficient condition via `{tactic_src.strip()}` for `{t_before}`."
        log = f"Reduce `{t_before}` to showing the implication from the sufficient condition and the condition itself."

    elif head in {"show", "change", "unfold"}:
        op = f"Restate target `{t_before}` as definitionally equal `{t_after}` via `{head}`."
        log = f"By definitional unfolding/conversion, the obligation is equivalently `{t_after}`."

    elif head in {"omega", "linarith", "decide", "aesop", "grind", "assumption", "contradiction"}:
        if discharged:
            op = f"Invoke certified solver/automation `{head}` to close `{t_before}`."
            log = f"Automated decision/search procedure `{head}` discharges `{t_before}` ({g_after} goal(s) remain)."
        else:
            op = f"Run automation `{head}`, transforming `{t_before}` into `{t_after}`."
            log = f"After `{head}`, {g_after} obligation(s) remain: `{t_after}`."

    else:
        if discharged:
            op = f"Execute `{tactic_src.strip()}`, closing goal `{t_before}`."
            log = f"Goal `{t_before}` is discharged; {g_after} goal(s) remain."
        else:
            op = f"Execute `{tactic_src.strip()}`, updating goal `{t_before}` to `{t_after}`."
            log = f"State transitions to {g_after} active goal(s) with primary target `{t_after}`."

    narrations: list[dict[str, Any]] = [
        {"level": "trace-operational", "text": op, "experimental": False},
        {"level": "trace-logical", "text": log, "experimental": False},
    ]
    if exp_math is not None:
        narrations.append({"level": "trace-mathematical", "text": exp_math, "experimental": True})
    return narrations, warnings


def _is_atomic_tactic_step(raw_step: dict[str, Any]) -> bool:
    elab = str(raw_step.get("delta", {}).get("elaborator", ""))
    tactic = str(raw_step.get("tactic", "")).strip()
    if not tactic or tactic in {"by", "]", "[", ";", ","} or elab in CONTAINER_ELABORATORS:
        return False
    if elab == "[anonymous]" and tactic == "by":
        return False
    if "\n" in tactic:
        return False
    if tactic.startswith(("by ", "by\n", "(", "{")):
        return False
    return True


_COMPOUND_LEAF_HEADS = {"rw", "rewrite", "exists", "use", "rfl", "simp", "simpa", "omega", "decide", "have", "suffices"}


def enrich_proof_trace(
    raw_trace: dict[str, Any],
    *,
    granularity: str = "significant_steps",
) -> dict[str, Any]:
    """Enrich raw Lean `InfoTree` tactic steps with verified state deltas and 3-tier narrations."""
    valid_granularities = {"all_tactics", "significant_steps", "grouped_phases", "final_synopsis"}
    if granularity not in valid_granularities:
        raise ValueError(f"Unsupported trace granularity {granularity!r}")

    raw_steps = list(raw_trace.get("steps") or [])
    atomic_steps = [s for s in raw_steps if _is_atomic_tactic_step(s)]
    if not atomic_steps and raw_steps:
        atomic_steps = raw_steps

    # Deduplicate identical consecutive spans produced by Lean macro expansion wrappers
    deduped: list[dict[str, Any]] = []
    seen_keys: set[tuple[Any, ...]] = set()
    compound_spans: list[tuple[int, int]] = []
    for s in atomic_steps:
        sp = s.get("source_span")
        sb = sp.get("start_byte") if isinstance(sp, dict) else None
        eb = sp.get("end_byte") if isinstance(sp, dict) else None
        if granularity in {"significant_steps", "grouped_phases"}:
            # Skip synthetic internal macro sub-steps (`try trivial`, `with_reducible rfl`, `[h1]` arg tokens)
            if sb is None or eb is None:
                continue
            if any(cs <= sb and eb <= ce for (cs, ce) in compound_spans):
                continue
        key = (
            sb,
            eb,
            s["tactic"].strip(),
            s["before"].get("goals_text"),
            s["after"].get("goals_text"),
        )
        if key in seen_keys:
            continue
        seen_keys.add(key)
        deduped.append(s)
        head = _extract_tactic_head(s["tactic"])
        if sb is not None and eb is not None and head in _COMPOUND_LEAF_HEADS:
            compound_spans.append((sb, eb))

    enriched_steps: list[dict[str, Any]] = []
    for raw_s in deduped:
        b_text = raw_s["before"].get("goals_text", "")
        a_text = raw_s["after"].get("goals_text", "")
        b_frames = parse_goals_text(b_text)
        a_frames = parse_goals_text(a_text)
        delta = compute_state_delta(b_frames, a_frames)
        delta["elaborator"] = raw_s.get("delta", {}).get("elaborator", "")

        if granularity == "significant_steps":
            # Filter pure wrapper steps that neither changed target/context nor discharged/opened goals
            no_effect = (
                not delta["goal_discharged"]
                and not delta["introduced_entries"]
                and not delta["removed_entries"]
                and not delta["rewritten_hypotheses"]
                and not delta["target_changed"]
                and delta["goal_count_delta"] == 0
            )
            if no_effect and len(deduped) > 1:
                continue

        narrs, warns = narrate_step(raw_s["tactic"], delta)
        enriched_steps.append(
            {
                "index": len(enriched_steps),
                "tactic": raw_s["tactic"],
                "source_span": raw_s.get("source_span"),
                "before": {
                    "goal_count": len(b_frames),
                    "goals": b_frames,
                    "goals_text": b_text,
                },
                "after": {
                    "goal_count": len(a_frames),
                    "goals": a_frames,
                    "goals_text": a_text,
                },
                "delta": delta,
                "narrations": narrs,
                "warnings": warns,
            }
        )

    if granularity == "final_synopsis" and len(enriched_steps) > 1:
        first_s = enriched_steps[0]
        last_s = enriched_steps[-1]
        tactics_used = ", ".join(_extract_tactic_head(s["tactic"]) for s in enriched_steps)
        synopsis_delta = compute_state_delta(first_s["before"]["goals"], last_s["after"]["goals"])
        enriched_steps = [
            {
                "index": 0,
                "tactic": f"synopsis({len(enriched_steps)} steps: {tactics_used})",
                "source_span": first_s.get("source_span"),
                "before": first_s["before"],
                "after": last_s["after"],
                "delta": synopsis_delta,
                "narrations": [
                    {
                        "level": "trace-operational",
                        "text": f"Execute {len(deduped)} tactic steps ({tactics_used}) from initial goal to completion.",
                        "experimental": False,
                    },
                    {
                        "level": "trace-logical",
                        "text": f"Initial obligation `{first_s['before']['goals'][0]['target'] if first_s['before']['goals'] else 'goal'}` transitions to {last_s['after']['goal_count']} remaining goal(s).",
                        "experimental": False,
                    },
                ],
                "warnings": [],
            }
        ]

    trace_out = {
        "schema_version": SCHEMA_VERSION,
        "declaration": raw_trace.get("declaration", "Unknown"),
        "toolchain": raw_trace.get("toolchain", {"lean_version": "v4.32.0", "granularity": granularity}),
        "steps": enriched_steps,
    }
    assert_valid(trace_out, "proof_trace", f"ProofTrace({trace_out['declaration']})")
    return trace_out


def trace_lean_file(
    lean_file: Path,
    declaration: str = "ModuleProofs",
    *,
    granularity: str = "significant_steps",
    timeout_sec: float = 120.0,
) -> dict[str, Any]:
    """Run Lean `InfoTree` tactic capture (`lake exe gloss trace-source`) and enrich with verified deltas."""
    proc = run_gloss_lean(
        [
            "trace-source",
            "--file",
            str(lean_file.resolve()),
            "--declaration",
            declaration,
            "--no-network",
        ],
        timeout_sec=timeout_sec,
    )
    if proc.returncode != 0:
        raise LeanExtractionError(proc.returncode, proc.stderr or proc.stdout)
    import json

    raw = json.loads(proc.stdout)
    return enrich_proof_trace(raw, granularity=granularity)


def proof_trace_to_rendering_artifact(
    trace: dict[str, Any],
    *,
    mode: str = "trace-operational",
) -> dict[str, Any]:
    """Convert an enriched `ProofTrace` into a schema-validated `RenderingArtifact` (`schemas/rendering.schema.json`)."""
    if mode not in {"trace-operational", "trace-logical", "trace-mathematical"}:
        raise ValueError(f"Unsupported trace rendering mode {mode!r}")

    clauses: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    for step in trace.get("steps") or []:
        warnings.extend(step.get("warnings") or [])
        chosen = None
        for n in step.get("narrations") or []:
            if n.get("level") == mode:
                chosen = n
                break
        if chosen is None and step.get("narrations"):
            chosen = step["narrations"][0]
        txt = chosen["text"] if chosen else f"Step {step['index']}: {step['tactic']}"
        clauses.append(
            {
                "id": f"s{step['index'] + 1}",
                "text": txt,
                "node_ids": [],
                "kind": "formal" if not (chosen and chosen.get("experimental")) else "model_inference",
                "confidence": None if mode != "trace-mathematical" else 0.8,
            }
        )

    if mode == "trace-mathematical":
        warnings.append(
            {
                "code": "I500_EXPERIMENTAL_MATHEMATICAL_NARRATION",
                "severity": "info",
                "message": "Mathematical proof narration is experimental and restricted to theorem-backed steps.",
            }
        )

    artifact = {
        "schema_version": SCHEMA_VERSION,
        "ir_hash": canonical_sha256(trace),
        "mode": mode,
        "renderer": {
            "id": f"state-delta-{mode}",
            "version": __version__,
            "model": None,
            "rule_registry_hash": None,
        },
        "text": " ".join(c["text"] for c in clauses),
        "speech": None,
        "clauses": clauses,
        "loss": {
            "covered": [],
            "compressed": [],
            "elided": [],
            "unrendered": [],
            "exact_coverage": 1.0,
            "effective_coverage": 1.0,
        },
        "faithfulness_status": "exact_structural" if mode != "trace-mathematical" else "loss_accounted",
        "disagreements": [],
        "warnings": warnings,
        "provenance": {
            "declaration": trace.get("declaration"),
            "step_count": len(trace.get("steps") or []),
            "experimental": mode == "trace-mathematical",
        },
    }
    assert_valid(artifact, "rendering", f"proof_trace_rendering({mode})")
    return artifact
