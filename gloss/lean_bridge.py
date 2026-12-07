"""Subprocess bridge to the authoritative Lean 4 `gloss` extractor binary."""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Any

from gloss.schemas import assert_valid

ROOT = Path(__file__).resolve().parents[1]
SCAFFOLD_DIR = ROOT / "scaffold"


class LeanExtractionError(RuntimeError):
    def __init__(self, exit_code: int, stderr: str) -> None:
        super().__init__(f"Lean gloss exited with {exit_code}: {stderr.strip()}")
        self.exit_code = exit_code
        self.stderr = stderr


def _gloss_exe_path() -> Path | None:
    candidates = [
        SCAFFOLD_DIR / ".lake" / "build" / "bin" / "gloss.exe",
        SCAFFOLD_DIR / ".lake" / "build" / "bin" / "gloss",
    ]
    for cand in candidates:
        if cand.exists():
            return cand
    return None


def run_gloss_lean(args: list[str], *, timeout_sec: float = 120.0) -> subprocess.CompletedProcess[str]:
    """Execute `lake exe gloss <args>` (using cached lake env + compiled binary when possible)."""
    env = os.environ.copy()
    env["GLOSS_NO_NETWORK"] = "1"
    cmd = ["lake", "exe", "gloss", *args]
    return subprocess.run(
        cmd,
        cwd=SCAFFOLD_DIR,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=timeout_sec,
        check=False,
    )


def extract_declaration_lean(
    module: str,
    declaration: str,
    *,
    profile: str = "surface_preserving",
    commit: str = "local",
    include_value: bool = False,
    timeout_sec: float = 120.0,
) -> dict[str, Any]:
    args = [
        "extract",
        "--module",
        module,
        "--declaration",
        declaration,
        "--profile",
        profile,
        "--commit",
        commit,
        "--no-network",
    ]
    if include_value:
        args.append("--include-value")
    proc = run_gloss_lean(args, timeout_sec=timeout_sec)
    if proc.returncode != 0:
        raise LeanExtractionError(proc.returncode, proc.stderr or proc.stdout)
    payload = json.loads(proc.stdout)
    assert_valid(payload, "semantic_ir", f"extract({declaration})")
    return payload


def extract_source_lean(
    lean_file: Path,
    declaration: str,
    *,
    module_name: str = "InlineSource",
    profile: str = "surface_preserving",
    commit: str = "local",
    timeout_sec: float = 120.0,
) -> dict[str, Any]:
    args = [
        "extract-source",
        "--file",
        str(lean_file.resolve()),
        "--declaration",
        declaration,
        "--module-name",
        module_name,
        "--profile",
        profile,
        "--commit",
        commit,
        "--no-network",
    ]
    proc = run_gloss_lean(args, timeout_sec=timeout_sec)
    if proc.returncode != 0:
        raise LeanExtractionError(proc.returncode, proc.stderr or proc.stdout)
    payload = json.loads(proc.stdout)
    assert_valid(payload, "semantic_ir", f"extract-source({declaration})")
    return payload


def extract_batch_lean(
    module: str,
    manifest_path: Path,
    output_jsonl: Path,
    *,
    profile: str = "surface_preserving",
    commit: str = "local",
    timeout_sec: float = 180.0,
) -> list[dict[str, Any]]:
    output_jsonl.parent.mkdir(parents=True, exist_ok=True)
    args = [
        "batch",
        "--module",
        module,
        "--manifest",
        str(manifest_path.resolve()),
        "--output",
        str(output_jsonl.resolve()),
        "--profile",
        profile,
        "--commit",
        commit,
        "--no-network",
    ]
    proc = run_gloss_lean(args, timeout_sec=timeout_sec)
    if proc.returncode != 0:
        raise LeanExtractionError(proc.returncode, proc.stderr or proc.stdout)
    records: list[dict[str, Any]] = []
    for idx, line in enumerate(output_jsonl.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        item = json.loads(line)
        assert_valid(item, "semantic_ir", f"batch line {idx}")
        records.append(item)
    return records
