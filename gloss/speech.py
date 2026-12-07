"""Pronunciation, identifier disambiguation, verbosity tiers, and SSML synthesis for spoken Lean."""
from __future__ import annotations

import html
import re
from typing import Any

GREEK_MAP = {
    "α": "alpha",
    "β": "beta",
    "γ": "gamma",
    "δ": "delta",
    "ε": "epsilon",
    "ζ": "zeta",
    "η": "eta",
    "θ": "theta",
    "ι": "iota",
    "κ": "kappa",
    "λ": "lambda",
    "μ": "mu",
    "ν": "nu",
    "ξ": "xi",
    "π": "pi",
    "ρ": "rho",
    "σ": "sigma",
    "τ": "tau",
    "υ": "upsilon",
    "φ": "phi",
    "χ": "chi",
    "ψ": "psi",
    "ω": "omega",
    "Γ": "capital gamma",
    "Δ": "capital delta",
    "Θ": "capital theta",
    "Λ": "capital lambda",
    "Ξ": "capital xi",
    "Π": "capital pi",
    "Σ": "capital sigma",
    "Φ": "capital phi",
    "Ψ": "capital psi",
    "Ω": "capital omega",
    "ℕ": "Nat",
    "ℤ": "Int",
    "ℚ": "Rat",
    "ℝ": "Real",
    "ℂ": "Complex",
}

SUBSCRIPT_MAP = {
    "₀": " sub 0",
    "₁": " sub 1",
    "₂": " sub 2",
    "₃": " sub 3",
    "₄": " sub 4",
    "₅": " sub 5",
    "₆": " sub 6",
    "₇": " sub 7",
    "₈": " sub 8",
    "₉": " sub 9",
}

VALID_VERBOSITIES = {"compact", "standard", "expanded", "debug"}
_CAMEL_RE = re.compile(r"([a-z0-9])([A-Z])")


def detect_case_collisions(names: list[str]) -> set[str]:
    """Identify short names that collide under case-folding (e.g. 'p' and 'P')."""
    by_lower: dict[str, set[str]] = {}
    for n in names:
        if n:
            by_lower.setdefault(n.lower(), set()).add(n)
    colliding: set[str] = set()
    for variants in by_lower.values():
        if len(variants) > 1:
            colliding.update(variants)
    return colliding


def verbalize_identifier(
    name: str,
    *,
    spoken: bool = False,
    case_collisions: set[str] | None = None,
    verbosity: str = "standard",
) -> str:
    """Convert a Lean identifier or Greek symbol into readable/pronounceable form."""
    if not name:
        return "anonymous"

    # Exact single Greek/blackboard char
    if name in GREEK_MAP:
        base = GREEK_MAP[name]
        return base

    out = name
    # Replace Greek letters inside compound names
    for ch, word in GREEK_MAP.items():
        if ch in out:
            out = out.replace(ch, f" {word} " if len(out) > 1 else word)

    # Subscripts & primes
    for sub, word in SUBSCRIPT_MAP.items():
        if sub in out:
            out = out.replace(sub, word if spoken else f"_{sub[-1] if sub[-1].isdigit() else word.strip()}")

    if "'" in out:
        prime_count = out.count("'")
        stem = out.replace("'", "").strip()
        suffix = " prime" * prime_count if spoken else "'" * prime_count
        out = f"{stem}{suffix}"

    if spoken:
        # Namespace qualification
        if "." in out:
            parts = [p for p in out.split(".") if p]
            if verbosity in {"compact"} and len(parts) > 1:
                out = parts[-1]
            else:
                out = " dot ".join(parts)
        # camelCase and snake_case splitting for multi-char identifiers
        if "_" in out:
            out = " ".join(p for p in out.split("_") if p)
        out = _CAMEL_RE.sub(r"\1 \2", out)

        if case_collisions and name in case_collisions and len(name) == 1 and name.isalpha():
            prefix = "capital " if name.isupper() else "lowercase "
            out = prefix + out

    return " ".join(out.split())


def build_speech_record(
    clauses: list[dict[str, Any]],
    *,
    verbosity: str = "standard",
    faithfulness_status: str = "exact_structural",
) -> dict[str, Any]:
    """Construct a structured speech record with tokens, pause boundaries, scope markers, and W3C SSML."""
    if verbosity not in VALID_VERBOSITIES:
        raise ValueError(f"Unsupported speech verbosity {verbosity!r}")

    spoken_clauses: list[str] = []
    tokens: list[str] = []
    pause_boundaries: list[int] = []
    scope_markers: list[dict[str, Any]] = []
    ssml_parts: list[str] = ["<speak>"]

    if verbosity in {"expanded", "debug"}:
        announcement = f"Mode spoken. Faithfulness status {faithfulness_status.replace('_', ' ')}."
        ssml_parts.append(f"<s>{html.escape(announcement)}</s><break time=\"300ms\"/>")

    for idx, cl in enumerate(clauses):
        txt = cl["text"].strip()
        if verbosity == "debug" and cl.get("node_ids"):
            txt = f"Clause {cl['id']} covering {len(cl['node_ids'])} nodes: {txt}"
        spoken_clauses.append(txt)
        cl_tokens = re.findall(r"[A-Za-z0-9_'-]+|[.,;:]", txt)
        start_tok = len(tokens)
        tokens.extend(cl_tokens)
        end_tok = len(tokens)
        pause_boundaries.append(end_tok)
        if "begin scope" in txt.lower() or "such that," in txt.lower() or "for every" in txt.lower():
            scope_markers.append(
                {
                    "clause_id": cl["id"],
                    "token_span": [start_tok, end_tok],
                    "node_ids": list(cl.get("node_ids") or []),
                }
            )
        pause_ms = "200ms" if verbosity == "compact" else ("400ms" if verbosity in {"expanded", "debug"} else "300ms")
        ssml_parts.append(f"<s>{html.escape(txt)}</s><break time=\"{pause_ms}\"/>")

    ssml_parts.append("</speak>")
    return {
        "verbosity": verbosity,
        "plain_text": " ".join(spoken_clauses),
        "pronunciation_tokens": tokens,
        "pause_boundaries": pause_boundaries,
        "scope_markers": scope_markers,
        "ssml": "".join(ssml_parts),
    }
