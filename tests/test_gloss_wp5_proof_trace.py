from __future__ import annotations

from pathlib import Path
import unittest

from gloss.canonical_json import canonical_dumps
from gloss.schemas import validate_instance
from gloss.trace import (
    compute_state_delta,
    parse_goals_text,
    proof_trace_to_rendering_artifact,
    trace_lean_file,
)

ROOT = Path(__file__).resolve().parents[1]


class GlossWP5ProofNarrationTest(unittest.TestCase):
    def test_18_tactic_benchmark_live_infotree_trace_and_90_80_accuracy_gates(self) -> None:
        bench_file = ROOT / "examples/lean/ProofTraceBenchmark.lean"
        trace = trace_lean_file(bench_file, declaration="GlossProofBenchmark", granularity="significant_steps")
        self.assertEqual(validate_instance(trace, "proof_trace"), [])
        steps = trace["steps"]
        self.assertGreaterEqual(len(steps), 24)

        # Save golden trace output for package contract validation
        golden_trace_path = ROOT / "examples/outputs/proof_benchmark.trace.json"
        golden_trace_path.write_bytes(canonical_dumps(trace, pretty=True).encode("utf-8"))

        # Evaluate operational and logical narration correctness against verified delta properties
        op_correct = 0
        log_correct = 0
        tactic_heads_seen: set[str] = set()

        for st in steps:
            tactic_src = st["tactic"].strip()
            head = tactic_src.split()[0].lstrip("·•-")
            tactic_heads_seen.add(head)
            delta = st["delta"]
            narr_by_level = {n["level"]: n for n in st["narrations"]}

            self.assertIn("trace-operational", narr_by_level)
            self.assertIn("trace-logical", narr_by_level)
            self.assertFalse(narr_by_level["trace-operational"]["experimental"])
            self.assertFalse(narr_by_level["trace-logical"]["experimental"])
            if "trace-mathematical" in narr_by_level:
                self.assertTrue(narr_by_level["trace-mathematical"]["experimental"])

            op_txt = narr_by_level["trace-operational"]["text"].lower()
            log_txt = narr_by_level["trace-logical"]["text"].lower()

            # Operational check: accurately reflects discharge vs context intro vs transformation
            if delta["goal_discharged"]:
                if any(w in op_txt for w in ("close", "discharg", "solver", "simplif", "witness")):
                    op_correct += 1
            elif delta["introduced_entries"]:
                if any(e["name"].lower() in op_txt for e in delta["introduced_entries"]) or "introduce" in op_txt or "branch" in op_txt or "induction" in op_txt or "fact" in op_txt:
                    op_correct += 1
            elif delta["target_changed"] or delta["rewritten_hypotheses"] or delta["goal_count_delta"] > 0:
                if any(w in op_txt for w in ("split", "select", "backward-chain", "rewrite", "restate", "simplify", "substitute", "branch", "condition", "instantiate")):
                    op_correct += 1

            # Logical check: references remaining obligations / assumption / completion accurately
            if delta["goal_count_after"] == 0:
                if any(w in log_txt for w in ("discharged", "completing", "0 goal", "closes", "satisfied", "truth")):
                    log_correct += 1
            else:
                if any(w in log_txt for w in ("prove", "obligation", "assume", "reduce", "branch", "goal", "verify", "adjoined")):
                    log_correct += 1

        op_acc = op_correct / len(steps)
        log_acc = log_correct / len(steps)
        self.assertGreaterEqual(len(tactic_heads_seen), 15, f"Expected >=15 tactic families, saw {tactic_heads_seen}")
        self.assertGreaterEqual(op_acc, 0.90, f"WP5 requires >=90% operational accuracy, got {op_acc:.3f}")
        self.assertGreaterEqual(log_acc, 0.80, f"WP5 requires >=80% logical accuracy, got {log_acc:.3f}")

        # Verify synopsis granularity and RenderingArtifact conversion across all 3 trace modes
        syn = trace_lean_file(bench_file, declaration="GlossProofBenchmark", granularity="final_synopsis")
        self.assertEqual(len(syn["steps"]), 1)

        for mode in ("trace-operational", "trace-logical", "trace-mathematical"):
            art = proof_trace_to_rendering_artifact(trace, mode=mode)
            self.assertEqual(validate_instance(art, "rendering"), [])

    def test_ambiguous_multi_goal_correspondence_emits_warning(self) -> None:
        before = parse_goals_text("x : Nat\n⊢ x = x\n\ny : Nat\n⊢ y = y\n\nz : Nat\n⊢ z = z")
        after = parse_goals_text("u : Nat\n⊢ u + 0 = u\n\nv : Nat\n⊢ v + 0 = v\n\ny : Nat\n⊢ y = y\n\nz : Nat\n⊢ z = z")
        delta = compute_state_delta(before, after)
        self.assertTrue(delta["correspondence_ambiguous"])


if __name__ == "__main__":
    unittest.main()
