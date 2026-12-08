"""Subprocess bridge to the authoritative Lean 4 `gloss` extractor binary."""
from __future__ import annotations

import json
import os
import subprocess
import sys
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


_CACHED_LAKE_ENV: dict[str, str] | None = None


def _get_cached_lake_env() -> dict[str, str] | None:
    global _CACHED_LAKE_ENV
    if _CACHED_LAKE_ENV is not None:
        return _CACHED_LAKE_ENV
    try:
        proc = subprocess.run(
            ["lake", "env", sys.executable, "-c", "import json, os; print(json.dumps(dict(os.environ)))"],
            cwd=SCAFFOLD_DIR,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=180.0,
            check=False,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            _CACHED_LAKE_ENV = json.loads(proc.stdout.strip().splitlines()[-1])
            return _CACHED_LAKE_ENV
    except Exception:
        pass
    return None


def run_gloss_lean(args: list[str], *, timeout_sec: float = 120.0) -> subprocess.CompletedProcess[str]:
    """Execute compiled `gloss` binary under cached `lake env` (falling back to `lake exe gloss`)."""
    exe = _gloss_exe_path()
    lake_env = _get_cached_lake_env() if exe is not None else None
    if exe is not None and lake_env is not None:
        env = dict(lake_env)
        env["GLOSS_NO_NETWORK"] = "1"
        cmd = [str(exe), *args]
    else:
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


_BATCH_CACHE: dict[tuple[str, str, str, str], list[dict[str, Any]]] = {}


def extract_batch_cached(
    module: str,
    manifest_path: Path,
    *,
    profile: str = "surface_preserving",
    commit: str = "cached",
) -> list[dict[str, Any]]:
    """In-process memoized batch extraction across test modules within one Python invocation."""
    import copy
    import hashlib
    import tempfile

    m_bytes = manifest_path.read_bytes()
    m_hash = hashlib.sha256(m_bytes).hexdigest()
    key = (module, m_hash, profile, commit)
    if key not in _BATCH_CACHE:
        with tempfile.TemporaryDirectory() as tmp:
            out_path = Path(tmp) / "cached_batch.jsonl"
            _BATCH_CACHE[key] = extract_batch_lean(
                module,
                manifest_path,
                out_path,
                profile=profile,
                commit=commit,
                timeout_sec=240.0,
            )
    return copy.deepcopy(_BATCH_CACHE[key])


def render_ir_lean(
    ir_path: Path,
    *,
    mode: str = "canonical",
    fmt: str = "json",
    verbosity: str = "standard",
    disallow_partial: bool = False,
    timeout_sec: float = 60.0,
) -> dict[str, Any] | str:
    args = [
        "render",
        "--input",
        str(ir_path.resolve()),
        "--mode",
        mode,
        "--format",
        fmt,
        "--verbosity",
        verbosity,
        "--no-network",
    ]
    if disallow_partial:
        args.extend(["--disallow-partial", "true"])
    proc = run_gloss_lean(args, timeout_sec=timeout_sec)
    if proc.returncode != 0:
        raise LeanExtractionError(proc.returncode, proc.stderr or proc.stdout)
    if fmt == "text":
        return proc.stdout.strip()
    payload = json.loads(proc.stdout)
    assert_valid(payload, "rendering", f"render_ir_lean({ir_path.name})")
    return payload

