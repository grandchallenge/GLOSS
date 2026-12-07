#!/usr/bin/env python3
"""Generate deterministic SHA-256 checksums for repository package files."""
from __future__ import annotations

import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXCLUDED_NAMES = {"MANIFEST.sha256"}
EXCLUDED_PREFIXES = (
    ".git/",
    ".venv/",
    "__pycache__/",
    ".pytest_cache/",
    "scaffold/.lake/",
    "scaffold/build/",
    "corpus_data/",
    "artifacts/runs/",
    ".gloss_cache/",
)


def is_excluded(rel_posix: str, path: Path) -> bool:
    if path.name in EXCLUDED_NAMES or path.name.endswith((".pyc", ".pyo", ".log")):
        return True
    if any(rel_posix.startswith(prefix) for prefix in EXCLUDED_PREFIXES):
        return True
    if "/__pycache__/" in rel_posix or "/.lake/" in rel_posix:
        return True
    return False


def main() -> int:
    rows: list[str] = []
    for p in sorted(ROOT.rglob("*"), key=lambda item: item.relative_to(ROOT).as_posix()):
        if not p.is_file():
            continue
        rel = p.relative_to(ROOT).as_posix()
        if is_excluded(rel, p):
            continue
        digest = hashlib.sha256(p.read_bytes()).hexdigest()
        rows.append(f"{digest}  {rel}")
    (ROOT / "MANIFEST.sha256").write_bytes(("\n".join(rows) + "\n").encode("utf-8"))
    print(f"Wrote {len(rows)} checksums")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
