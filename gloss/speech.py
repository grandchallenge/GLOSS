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


SSML_ROOT_OPEN = '<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" xml:lang="en-US">'

# Single-letter math variables (b-z, B-Z) always get <say-as interpret-as="characters">;
# 'a'/'A'/'I' get <say-as> when they appear in mathematical identifier positions (not English articles).
_MATH_SINGLE_LETTER_RE = re.compile(r"(?<![A-Za-z0-9_>/])([b-zB-HJ-Z])(?![A-Za-z0-9_=<])")
_MATH_A_CONTEXT_RE = re.compile(
    r"(\b(?:Let|and|equals|of|from|to|by|plus|minus|times|divides|lowercase|capital)\s+)(a|A)(?=(?:\s+(?:and|be|equals|plus|minus|times|multiplied|divided|belongs|is|to|from|of)\b|[.,;:]))"
)
_LOGICAL_EMPHASIS_RE = re.compile(
    r"\b(it is not the case that|if and only if|there exists|for every|Assume that|Then)\b"
)


def _format_clause_ssml(txt: str, *, verbosity: str) -> str:
    """Enhance an escaped spoken clause with W3C SSML mathematical prosody:
    - `<say-as interpret-as="characters">` for single-letter mathematical variables
    - `<emphasis level="moderate">` for quantifiers, polarity, and discourse connectives
    - micro-pauses after quantifier scope commas
    """
    escaped = html.escape(txt)
    # 1. Disambiguate contextual math 'a'/'A' before general single-letter variables
    escaped = _MATH_A_CONTEXT_RE.sub(r'\1<say-as interpret-as="characters">\2</say-as>', escaped)
    # 2. Wrap non-article single-letter variables (b-z, B-H, J-Z) outside XML tags
    parts = re.split(r"(<[^>]+>)", escaped)
    for i in range(0, len(parts), 2):
        parts[i] = _MATH_SINGLE_LETTER_RE.sub(r'<say-as interpret-as="characters">\1</say-as>', parts[i])
        parts[i] = _LOGICAL_EMPHASIS_RE.sub(r'<emphasis level="moderate">\1</emphasis>', parts[i])
        parts[i] = parts[i].replace("such that,", 'such that,<break time="150ms"/>')
    body = "".join(parts)
    if verbosity in {"expanded", "debug"}:
        return f'<s><prosody rate="95%">{body}</prosody></s>'
    return f"<s>{body}</s>"


def _clause_pause_ms(txt: str, *, verbosity: str) -> str:
    scale = 0.75 if verbosity == "compact" else (1.25 if verbosity in {"expanded", "debug"} else 1.0)
    if txt.startswith("Let "):
        base = 200
    elif txt.startswith("Assume "):
        base = 280
    elif txt.startswith("Then "):
        base = 360
    else:
        base = 300
    return f"{int(round(base * scale))}ms"


def build_speech_record(
    clauses: list[dict[str, Any]],
    *,
    verbosity: str = "standard",
    faithfulness_status: str = "exact_structural",
) -> dict[str, Any]:
    """Construct a structured speech record with tokens, pause boundaries, scope markers, and W3C SSML 1.0."""
    if verbosity not in VALID_VERBOSITIES:
        raise ValueError(f"Unsupported speech verbosity {verbosity!r}")

    spoken_clauses: list[str] = []
    tokens: list[str] = []
    pause_boundaries: list[int] = []
    scope_markers: list[dict[str, Any]] = []
    ssml_parts: list[str] = [SSML_ROOT_OPEN]

    if verbosity in {"expanded", "debug"}:
        announcement = f"Mode spoken. Faithfulness status {faithfulness_status.replace('_', ' ')}."
        ssml_parts.append(f'<s><prosody rate="95%">{html.escape(announcement)}</prosody></s><break time="350ms"/>')

    for cl in clauses:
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
        pause_ms = _clause_pause_ms(txt, verbosity=verbosity)
        ssml_parts.append(f'{_format_clause_ssml(txt, verbosity=verbosity)}<break time="{pause_ms}"/>')

    ssml_parts.append("</speak>")
    return {
        "verbosity": verbosity,
        "plain_text": " ".join(spoken_clauses),
        "pronunciation_tokens": tokens,
        "pause_boundaries": pause_boundaries,
        "scope_markers": scope_markers,
        "ssml": "".join(ssml_parts),
    }
