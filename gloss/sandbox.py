"""Security hardening: isolated --no-network sandbox, artifact/graph/regex limit guards, and docstring prompt-injection isolation (`WP11`)."""
from __future__ import annotations

import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile
from typing import Any

from gloss.canonical_json import canonical_dumps
from gloss.config import BUILTIN_DEFAULTS
from gloss.lean_bridge import SCAFFOLD_DIR, _get_cached_lake_env, _gloss_exe_path
from gloss.schemas import validate_instance

PROMPT_INJECTION_PATTERNS = (
    re.compile(r"ignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions", re.I),
    re.compile(r"\bsystem\s*:\s*", re.I),
    re.compile(r"<\|(?:im_start|im_end|system|assistant|endoftext)\|>", re.I),
    re.compile(r"\b(?:certify|promote|override)\s+faithfulness_status\b", re.I),
    re.compile(r"```(?:system|instruction)", re.I),
)

UNSAFE_LEAN_METAPROGRAM_PATTERNS = (
    re.compile(r"(?:^|\s)#(?:eval|reduce)\b"),
    re.compile(r"\brun_cmd\b"),
    re.compile(r"\bIO\.(?:Process|FS|getEnv)\b"),
    re.compile(r"\bSystem\.Process\b"),
    re.compile(r"@\[(?:extern|implemented_by)\b"),
)

SENSITIVE_ENV_KEYS = {
    "HTTP_PROXY",
    "HTTPS_PROXY",
    "ALL_PROXY",
    "GITHUB_TOKEN",
    "GH_TOKEN",
    "OPENAI_API_KEY",
    "ANTHROPIC_API_KEY",
    "GEMINI_API_KEY",
    "GOOGLE_API_KEY",
    "AWS_SECRET_ACCESS_KEY",
}


class SandboxError(RuntimeError):
    """Structured fail-closed security or resource-limit diagnostic."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code
        self.diagnostic = {"code": code, "severity": "error", "message": message}


def enforce_path_within(candidate: Path, allowed_root: Path | tuple[Path, ...]) -> Path:
    """Reject `..`, drive-escape, or symlink-escape paths outside `allowed_root`."""
    raw_parts = candidate.parts
    if ".." in raw_parts:
        raise SandboxError("E916_PATH_TRAVERSAL", f"Parent-directory traversal '..' rejected in path: {candidate}")
    roots = (allowed_root,) if isinstance(allowed_root, Path) else allowed_root
    primary_root = roots[0].resolve()
    cand_res = (primary_root / candidate).resolve() if not candidate.is_absolute() else candidate.resolve()
    for r in roots:
        r_res = r.resolve()
        try:
            cand_res.relative_to(r_res)
            return cand_res
        except ValueError:
            continue
    raise SandboxError(
        "E916_PATH_TRAVERSAL",
        f"Resolved path {cand_res} escapes allowed sandbox root(s) {[str(r.resolve()) for r in roots]}",
    )


def _is_repeating_quantifier_at(pattern: str, idx: int) -> tuple[bool, int]:
    """Return `(True, next_idx)` if `pattern[idx:]` starts with an unbounded or multi-repeat quantifier (`+`, `*`, `{m,n}` with n>1)."""
    n = len(pattern)
    while idx < n and pattern[idx].isspace():
        idx += 1
    if idx >= n:
        return False, idx
    ch = pattern[idx]
    if ch in {"+", "*"}:
        end = idx + 1
        if end < n and pattern[end] in {"?", "+"}:
            end += 1
        return True, end
    if ch == "{":
        m = re.match(r"\{(\d+)(?:,(\d*))?\}\??", pattern[idx:])
        if m:
            lo = int(m.group(1))
            hi_raw = m.group(2)
            is_rep = (hi_raw == "") or (hi_raw is not None and int(hi_raw) > 1) or (hi_raw is None and lo > 1)
            return is_rep, idx + m.end()
    return False, idx


def _has_unsafe_redos_structure(pattern: str) -> str | None:
    """Stack-based structural ReDoS detector catching arbitrary nested quantified groups `((a)+)+`
    and quantified overlapping/duplicate alternations `(a|a)+`, `(a|ab)+`, `(.*|x)+`."""
    # Each stack frame: [start_idx, has_inner_repeat, top_alt_branches_chars, current_branch_buf]
    stack: list[dict[str, Any]] = []
    i = 0
    n = len(pattern)
    while i < n:
        ch = pattern[i]
        if ch == "\\":
            if stack:
                stack[-1]["branch"].append(pattern[i : i + 2])
            i += 2
            continue
        if ch == "[":
            # Consume character class `[...]`
            j = i + 1
            if j < n and pattern[j] == "^":
                j += 1
            if j < n and pattern[j] == "]":
                j += 1
            while j < n and pattern[j] != "]":
                if pattern[j] == "\\":
                    j += 2
                else:
                    j += 1
            cls_tok = pattern[i : min(n, j + 1)]
            is_rep, next_i = _is_repeating_quantifier_at(pattern, j + 1)
            if stack:
                stack[-1]["branch"].append(cls_tok)
                if is_rep:
                    stack[-1]["has_repeat"] = True
            i = next_i if is_rep else j + 1
            continue
        if ch == "(":
            j = i + 1
            if j < n and pattern[j] == "?":
                # Skip group modifier `?:`, `?=`, `?!`, `?<name>`, etc.
                if pattern[j : j + 2] in {"?:", "?=", "?!"}:
                    j += 2
                elif pattern[j : j + 3] in {"?<=", "?<!"}:
                    j += 3
                elif pattern[j : j + 2] == "?P" or pattern[j : j + 2] == "?<":
                    end_gt = pattern.find(">", j)
                    if end_gt != -1:
                        j = end_gt + 1
            stack.append({"has_repeat": False, "alts": [], "branch": []})
            i = j
            continue
        if ch == "|" and stack:
            stack[-1]["alts"].append("".join(stack[-1]["branch"]))
            stack[-1]["branch"] = []
            i += 1
            continue
        if ch == ")" and stack:
            frame = stack.pop()
            frame["alts"].append("".join(frame["branch"]))
            is_group_rep, next_i = _is_repeating_quantifier_at(pattern, i + 1)
            if is_group_rep:
                if frame["has_repeat"]:
                    return "nested repeating quantifier inside quantified group"
                alts = [a.strip() for a in frame["alts"] if a is not None]
                if len(alts) > 1:
                    if len(set(alts)) < len(alts) or any(a == "" or "." in a for a in alts):
                        return "quantified group with duplicate, empty, or wildcard alternation"
                    # Check shared literal prefix across alternation branches `(a|ab)+`
                    first_chars = [a[0] for a in alts if a and not a[0].startswith("\\")]
                    if len(set(first_chars)) < len(first_chars):
                        return "quantified group with overlapping-prefix alternation"
            if stack:
                if frame["has_repeat"] or is_group_rep:
                    stack[-1]["has_repeat"] = True
                stack[-1]["branch"].append("GROUP")
            i = next_i if is_group_rep else i + 1
            continue

        is_rep, next_i = _is_repeating_quantifier_at(pattern, i + 1)
        if stack:
            stack[-1]["branch"].append(ch)
            if is_rep:
                stack[-1]["has_repeat"] = True
        i = next_i if is_rep else i + 1
    return None


def validate_safe_regex(pattern: str, *, max_length: int = 512) -> re.Pattern[str]:
    """Enforce bounded regex length and reject nested-quantifier or ambiguous-alternation ReDoS patterns (`docs/11`)."""
    if not isinstance(pattern, str) or len(pattern) > max_length:
        raise SandboxError(
            "E915_UNSAFE_REGEX",
            f"Regex length {len(pattern) if isinstance(pattern, str) else 'invalid'} exceeds max_length={max_length}.",
        )
    redos_reason = _has_unsafe_redos_structure(pattern)
    if redos_reason is not None:
        raise SandboxError(
            "E915_UNSAFE_REGEX",
            f"Pattern rejected for ReDoS risk ({redos_reason}): {pattern!r}",
        )
    try:
        return re.compile(pattern)
    except re.error as exc:
        raise SandboxError("E915_UNSAFE_REGEX", f"Malformed regular expression: {exc}") from exc


def sanitize_untrusted_docstring(docstring: str | None) -> dict[str, Any]:
    """Treat Lean comments and docstrings strictly as untrusted data; detect and neutralize prompt injection (`docs/11`)."""
    raw = docstring or ""
    matched_triggers: list[str] = []
    for pat in PROMPT_INJECTION_PATTERNS:
        m = pat.search(raw)
        if m:
            matched_triggers.append(m.group(0))
    escaped = raw.replace("<|", "&lt;|").replace("|>", "|&gt;").replace("```", "'''")
    return {
        "trusted": False,
        "classification": "untrusted_comment_or_docstring",
        "may_enter_privileged_prompt": False,
        "prompt_injection_detected": len(matched_triggers) > 0,
        "triggers": matched_triggers,
        "escaped_data": escaped[:4096],
    }


def enforce_ir_security_limits(
    ir_or_bytes: dict[str, Any] | bytes | str,
    *,
    limits: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Validate artifact byte size, schema, node count, graph acyclicity, max depth, binder acyclicity, and span bounds."""
    lim = {**BUILTIN_DEFAULTS["limits"], **(limits or {})}
    max_bytes = int(lim["max_artifact_bytes"])
    max_nodes = int(lim["max_ir_nodes"])
    max_depth = int(lim["max_graph_depth"])

    if isinstance(ir_or_bytes, (bytes, str)):
        raw_bytes = ir_or_bytes.encode("utf-8") if isinstance(ir_or_bytes, str) else ir_or_bytes
        if len(raw_bytes) > max_bytes:
            raise SandboxError(
                "E910_OVERSIZED_ARTIFACT",
                f"Artifact size {len(raw_bytes)} bytes exceeds limit {max_bytes} bytes.",
            )
        import json

        try:
            ir = json.loads(raw_bytes.decode("utf-8"))
        except Exception as exc:
            raise SandboxError("E910_MALFORMED_ARTIFACT", f"Invalid UTF-8 JSON: {exc}") from exc
    else:
        ir = ir_or_bytes
        est_bytes = len(canonical_dumps(ir, pretty=False).encode("utf-8"))
        if est_bytes > max_bytes:
            raise SandboxError(
                "E910_OVERSIZED_ARTIFACT",
                f"Serialized IR size {est_bytes} bytes exceeds limit {max_bytes} bytes.",
            )

    nodes = ir.get("nodes")
    if not isinstance(nodes, list):
        raise SandboxError("E911_INVALID_NODES", "SemanticIR 'nodes' must be a list.")
    if len(nodes) > max_nodes:
        raise SandboxError(
            "E911_EXCESSIVE_NODES",
            f"IR node count {len(nodes)} exceeds max_ir_nodes={max_nodes}.",
        )

    schema_errs = validate_instance(ir, "semantic_ir")
    if schema_errs:
        raise SandboxError("E911_SCHEMA_VIOLATION", "; ".join(schema_errs[:5]))

    for sp in ir.get("spans") or []:
        sb, eb = sp.get("start_byte"), sp.get("end_byte")
        if (sb is None) != (eb is None):
            raise SandboxError("E914_INVALID_SPAN_BOUNDS", f"Span {sp.get('id')} has asymmetric null byte offsets.")
        if sb is not None and eb is not None and (sb < 0 or eb < sb):
            raise SandboxError("E914_INVALID_SPAN_BOUNDS", f"Span {sp.get('id')} has invalid byte range [{sb}, {eb}].")

    bmap = {b["id"]: b for b in ir.get("binders") or []}
    b_visiting: set[str] = set()
    b_visited: set[str] = set()

    def visit_binder(bid: str) -> None:
        if bid in b_visiting:
            raise SandboxError("E913_CYCLIC_BINDER_GRAPH", f"Cycle detected in binder dependency graph at {bid}.")
        if bid in b_visited:
            return
        if bid not in bmap:
            raise SandboxError("E913_DANGLING_BINDER_DEP", f"Unknown binder dependency {bid!r}.")
        b_visiting.add(bid)
        for dep in bmap[bid].get("dependency_ids") or []:
            visit_binder(dep)
        b_visiting.remove(bid)
        b_visited.add(bid)

    for bid in bmap:
        visit_binder(bid)

    nmap = {n["id"]: n for n in nodes}
    visiting: set[str] = set()
    memo_depth: dict[str, int] = {}

    def compute_depth(nid: str) -> int:
        if nid in visiting:
            raise SandboxError("E913_CYCLIC_NODE_GRAPH", f"Cycle detected in SemanticIR node graph at {nid}.")
        if nid in memo_depth:
            return memo_depth[nid]
        if nid not in nmap:
            raise SandboxError("E913_DANGLING_CHILD_NODE", f"Dangling child reference {nid!r}.")
        visiting.add(nid)
        children = nmap[nid].get("children") or []
        d = 1 + (max((compute_depth(c) for c in children), default=0))
        visiting.remove(nid)
        if d > max_depth:
            raise SandboxError(
                "E912_EXCESSIVE_GRAPH_DEPTH",
                f"SemanticIR graph depth {d} exceeds max_graph_depth={max_depth}.",
            )
        memo_depth[nid] = d
        return d

    max_seen = 0
    for nid in nmap:
        max_seen = max(max_seen, compute_depth(nid))

    return {
        "valid": True,
        "node_count": len(nodes),
        "max_depth": max_seen,
        "docstring_audit": sanitize_untrusted_docstring((ir.get("declaration") or {}).get("docstring")),
    }


def enforce_trace_limits(trace_obj: dict[str, Any], *, limits: dict[str, Any] | None = None) -> dict[str, Any]:
    lim = {**BUILTIN_DEFAULTS["limits"], **(limits or {})}
    max_steps = int(lim["max_trace_steps"])
    steps = trace_obj.get("steps") or []
    if len(steps) > max_steps:
        raise SandboxError(
            "E914_EXCESSIVE_TRACE_STEPS",
            f"ProofTrace step count {len(steps)} exceeds max_trace_steps={max_steps}.",
        )
    errs = validate_instance(trace_obj, "proof_trace")
    if errs:
        raise SandboxError("E914_INVALID_TRACE_SCHEMA", "; ".join(errs[:5]))
    return {"valid": True, "step_count": len(steps)}


def inspect_untrusted_lean_source(lean_source: str, *, max_bytes: int = 4 * 1024 * 1024) -> None:
    """Reject oversized source and dangerous Lean metaprogramming/process/filesystem directives before elaboration."""
    if len(lean_source.encode("utf-8")) > max_bytes:
        raise SandboxError("E910_OVERSIZED_SOURCE", "Untrusted Lean source exceeds maximum byte budget.")
    # Strip block `/-- ... -/` and line `-- ...` comments before checking metaprogram execution tokens
    without_block = re.sub(r"/-.*?-/", " ", lean_source, flags=re.S)
    without_comments = re.sub(r"--[^\n]*", " ", without_block)
    for pat in UNSAFE_LEAN_METAPROGRAM_PATTERNS:
        m = pat.search(without_comments)
        if m:
            raise SandboxError(
                "E919_UNTRUSTED_METAPROGRAM_BLOCKED",
                f"Untrusted Lean metaprogramming/IO directive {m.group(0).strip()!r} blocked in sandbox.",
            )


def run_sandboxed_lean_extract(
    lean_source: str,
    declaration: str,
    *,
    timeout_sec: float = 30.0,
    max_output_bytes: int = 4 * 1024 * 1024,
) -> dict[str, Any]:
    """Execute Lean source extraction inside an isolated temporary working directory with metaprogram directive blocking,
    read-only staged source, stripped credentials/network environment, bounded timeout, and `untrusted_sandbox` tier (`docs/11`).
    """
    inspect_untrusted_lean_source(lean_source, max_bytes=max_output_bytes)

    with tempfile.TemporaryDirectory(prefix="gloss_sandbox_") as tmp:
        tmp_dir = Path(tmp)
        staged = enforce_path_within(Path("UntrustedInput.lean"), tmp_dir)
        staged.write_bytes(lean_source.encode("utf-8"))
        os.chmod(staged, stat.S_IREAD)

        try:
            exe = _gloss_exe_path()
            base_env = dict(_get_cached_lake_env() or os.environ)
            for k in list(base_env):
                if k.upper() in SENSITIVE_ENV_KEYS or k.upper().endswith(("_TOKEN", "_SECRET", "_API_KEY")):
                    base_env.pop(k, None)
            base_env["GLOSS_NO_NETWORK"] = "1"
            base_env["NO_PROXY"] = "*"
            base_env["HOME"] = str(tmp_dir)
            base_env["USERPROFILE"] = str(tmp_dir)

            args = [
                "extract-source",
                "--file",
                str(staged),
                "--declaration",
                declaration,
                "--commit",
                "sandbox",
                "--no-network",
            ]
            # Run with cwd=tmp_dir when compiled binary + cached LEAN_PATH are present so working dir is isolated from repo!
            run_cwd = tmp_dir if (exe is not None and "LEAN_PATH" in base_env) else SCAFFOLD_DIR
            cmd = [str(exe), *args] if exe is not None else ["lake", "exe", "gloss", *args]
            try:
                proc = subprocess.run(
                    cmd,
                    cwd=run_cwd,
                    env=base_env,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    timeout=timeout_sec,
                    check=False,
                )
            except subprocess.TimeoutExpired as exc:
                raise SandboxError(
                    "E917_SANDBOX_TIMEOUT",
                    f"Untrusted Lean elaboration timed out after {timeout_sec}s.",
                ) from exc

            if len(proc.stdout.encode("utf-8")) > max_output_bytes:
                raise SandboxError("E910_OVERSIZED_OUTPUT", "Extractor stdout exceeded maximum byte cap.")
            if proc.returncode != 0:
                raise SandboxError("E120_SANDBOX_ELABORATION_FAILED", (proc.stderr or proc.stdout).strip())

            import json

            ir = json.loads(proc.stdout)
            audit = enforce_ir_security_limits(ir, limits={"max_artifact_bytes": max_output_bytes})
            return {
                "trust_tier": "untrusted_sandbox",
                "network_disabled": True,
                "readonly_source": True,
                "isolated_cwd": str(run_cwd) == str(tmp_dir),
                "security_audit": audit,
                "ir": ir,
            }
        finally:
            try:
                os.chmod(staged, stat.S_IWRITE | stat.S_IREAD)
            except OSError:
                pass
