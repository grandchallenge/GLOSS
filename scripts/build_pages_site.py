#!/usr/bin/env python3
"""Build the standalone static GitHub Pages demo bundle (`site/demo_bundle.json` + Piper neural MP3 clips)."""
from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gloss.audio import find_local_piper_voice, synthesize_with_piper
from gloss.canonical_json import canonical_dumps
from gloss.lean_bridge import extract_declaration_lean
from gloss.normalize import normalize_ir
from gloss.render import render_ir
from gloss.rules import RuleRegistry

SHOWCASE_DECLARATIONS = [
    (
        "group_inv",
        "Group Right-Inverse Uniqueness (Typeclass Fusion)",
        "Gloss.SeedFixtures.seed_tc_group_eq_inv",
        "theorem seed_tc_group_eq_inv (α : Type) [Group α] (x y : α) (h : x * y = 1) : x = y⁻¹",
    ),
    (
        "de_morgan_or",
        "De Morgan's Law for Disjunction (Negation & Iff)",
        "Gloss.SeedFixtures.seed_neg_de_morgan_or",
        "theorem seed_neg_de_morgan_or (P Q : Prop) : ¬ (P ∨ Q) ↔ (¬ P ∧ ¬ Q)",
    ),
    (
        "nested_quantifiers",
        "3-Level Quantifier Alternation (∀ ε, ∃ δ, ∀ x)",
        "Gloss.SeedFixtures.seed_quant_nested_three",
        "theorem seed_quant_nested_three (T : Nat → Nat → Nat → Prop) (h : ∀ ε : Nat, ∃ δ : Nat, ∀ x : Nat, T ε δ x) : ∀ ε : Nat, ∃ δ : Nat, ∀ x : Nat, T ε δ x",
    ),
    (
        "injective_rule",
        "Mathlib Construct Rule & Pedagogical Expansion",
        "Gloss.SeedFixtures.seed_app_id_injective",
        "theorem seed_app_id_injective (α : Type) : Function.Injective (id : α → α)",
    ),
    (
        "coercion_cast",
        "Nat-to-Int Coercion Compression (Exact vs Mathematical)",
        "Gloss.SeedFixtures.seed_coe_nat_cast_add",
        "theorem seed_coe_nat_cast_add (m n : Nat) : ((m + n : Nat) : Int) = (m : Int) + (n : Int)",
    ),
    (
        "opaque_partial",
        "Fail-Closed Opaque Construct Abstention (Partial Status)",
        "Gloss.SeedFixtures.seed_opaque_mystery_refl",
        "theorem seed_opaque_mystery_refl (n : Nat) : seed_opaque_mystery n = seed_opaque_mystery n",
    ),
]


def main() -> int:
    site_dir = ROOT / "site"
    audio_dir = site_dir / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)

    reg = RuleRegistry.load_directory()
    voice_model = find_local_piper_voice()
    ffmpeg_bin = shutil.which("ffmpeg")

    theorems_out = []
    with tempfile.TemporaryDirectory() as tmp:
        tdir = Path(tmp)
        for slug, title, decl_name, source_sig in SHOWCASE_DECLARATIONS:
            ir_raw = extract_declaration_lean(
                "Gloss.SeedFixtures",
                decl_name,
                profile="surface_preserving",
                commit="pages-v1.0.0",
            )
            modes_out = {}
            for mode in ("canonical", "mathematical", "spoken", "pedagogical", "summary"):
                ir_use = normalize_ir(ir_raw, "mathematical_standard") if mode == "mathematical" else ir_raw
                art = render_ir(ir_use, mode=mode, speech_verbosity="standard", rule_registry=reg)
                modes_out[mode] = {
                    "faithfulness_status": art["faithfulness_status"],
                    "exact_coverage": art["loss"]["exact_coverage"],
                    "effective_coverage": art["loss"]["effective_coverage"],
                    "text": art["text"],
                    "clauses": art["clauses"],
                    "loss": art["loss"],
                    "warnings": art["warnings"],
                    "ssml": (art.get("speech") or {}).get("ssml"),
                    "full_artifact": art,
                }

            audio_rel = None
            if voice_model is not None:
                wav_tmp = tdir / f"{slug}.wav"
                synthesize_with_piper(modes_out["spoken"]["full_artifact"], wav_tmp, voice_model=voice_model)
                if ffmpeg_bin is not None:
                    mp3_out = audio_dir / f"{slug}.mp3"
                    subprocess.run(
                        [ffmpeg_bin, "-y", "-i", str(wav_tmp), "-codec:a", "libmp3lame", "-b:a", "64k", "-ac", "1", str(mp3_out)],
                        capture_output=True,
                        check=True,
                    )
                    audio_rel = f"audio/{slug}.mp3"
                else:
                    wav_out = audio_dir / f"{slug}.wav"
                    shutil.copy2(wav_tmp, wav_out)
                    audio_rel = f"audio/{slug}.wav"

            theorems_out.append(
                {
                    "id": slug,
                    "title": title,
                    "declaration": decl_name,
                    "source": source_sig,
                    "node_count": len(ir_raw["nodes"]),
                    "binder_count": len(ir_raw["binders"]),
                    "audio_url": audio_rel,
                    "voice_model": voice_model.name if voice_model else None,
                    "modes": modes_out,
                }
            )

    # Load live InfoTree proof trace sample + WP9 benchmark summary
    trace_raw = json.loads((ROOT / "examples/outputs/proof_benchmark.trace.json").read_text(encoding="utf-8"))
    trace_steps = [
        {
            "step": s["index"] + 1,
            "tactic": s["tactic"],
            "before": s["before"]["goals_text"],
            "after": s["after"]["goals_text"],
            "operational": next((n["text"] for n in s["narrations"] if n["level"] == "trace-operational"), ""),
            "logical": next((n["text"] for n in s["narrations"] if n["level"] == "trace-logical"), ""),
        }
        for s in trace_raw["steps"][:10]
    ]

    manifest_raw = json.loads((ROOT / "examples/outputs/wp9_benchmark.manifest.json").read_text(encoding="utf-8"))
    bench_summary = manifest_raw["outputs"][0]["summary"]

    bundle = {
        "gloss_version": "1.0.0",
        "lean_version": "v4.32.0",
        "mathlib_version": "v4.32.0",
        "rule_count": len(reg.active_rules),
        "rule_registry_hash": reg.registry_hash,
        "benchmark": {
            "total_declarations": bench_summary["total_declarations"],
            "non_opaque_declarations": bench_summary["non_opaque_declarations"],
            "partial_opaque_abstentions": bench_summary["partial_opaque_abstentions"],
            "critical_node_recall": bench_summary["critical_node_recall"]["mean"],
            "mutations_total": sum(v["count"] for v in bench_summary["mutation_breakdown"].values()),
            "mutations_rejected": sum(v["rejected"] for v in bench_summary["mutation_breakdown"].values()),
            "p50_ms": 2.7724,
            "p95_ms": 5.2457,
        },
        "theorems": theorems_out,
        "proof_trace": trace_steps,
    }

    out_json = site_dir / "demo_bundle.json"
    out_json.write_bytes(canonical_dumps(bundle, pretty=True).encode("utf-8"))
    print(f"Built static GitHub Pages bundle at {out_json} ({out_json.stat().st_size} bytes, {len(theorems_out)} theorems)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
