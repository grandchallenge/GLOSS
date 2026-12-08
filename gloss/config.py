"""Configuration loader (.gloss.toml precedence), content-addressed cache, and privacy-safe structured telemetry (`WP10`)."""
from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import time
import tomllib
from typing import Any

from gloss import SCHEMA_VERSION, SUPPORTED_LEAN_VERSION, SUPPORTED_MATHLIB_VERSION, __version__
from gloss.canonical_json import canonical_dumps, canonical_sha256

EXIT_SUCCESS = 0
EXIT_INVALID_CONFIG = 2
EXIT_LEAN_FAILURE = 3
EXIT_SCHEMA_FAILURE = 4
EXIT_DISALLOWED_PARTIAL = 5
EXIT_EQUIVALENCE_FAILURE = 6
EXIT_COMPATIBILITY_MISMATCH = 7
EXIT_INTERNAL_ERROR = 8

BUILTIN_DEFAULTS: dict[str, Any] = {
    "mode": "canonical",
    "profile": "mathematical_standard",
    "speech_verbosity": "standard",
    "deterministic": True,
    "no_network": True,
    "disallow_partial": False,
    "fail_on_warning_codes": [],
    "log_level": "info",
    "telemetry_exclude_source_and_english": True,
    "cache_enabled": True,
    "cache_dir": ".gloss_cache",
    "limits": {
        "max_artifact_bytes": 4 * 1024 * 1024,
        "max_ir_nodes": 10000,
        "max_graph_depth": 512,
        "max_trace_steps": 2000,
        "max_regex_length": 512,
        "subprocess_timeout_sec": 120.0,
    },
}

VALID_MODES = {"canonical", "mathematical", "pedagogical", "summary", "spoken"}
VALID_PROFILES = {"surface_preserving", "logical_core", "mathematical_standard", "backtranslation_strict"}
VALID_VERBOSITIES = {"compact", "standard", "expanded", "debug"}
VALID_LOG_LEVELS = {"debug", "info", "warning", "error"}


class ConfigError(ValueError):
    """Raised on invalid configuration syntax or values (`exit code 2`)."""


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    out = dict(base)
    for k, v in override.items():
        if v is None:
            continue
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def _load_toml_file(path: Path) -> dict[str, Any]:
    try:
        raw = tomllib.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise ConfigError(f"Invalid TOML configuration in {path}: {exc}") from exc
    if not isinstance(raw, dict):
        raise ConfigError(f"Expected TOML mapping at root of {path}")
    return raw.get("gloss", raw) if isinstance(raw.get("gloss"), dict) else raw


def resolve_config(
    *,
    cli_overrides: dict[str, Any] | None = None,
    config_path: Path | None = None,
    project_root: Path | None = None,
    user_config_path: Path | None = None,
) -> dict[str, Any]:
    """Resolve configuration with normative precedence (`docs/10` §Configuration):
    CLI > explicit `--config` / project `.gloss.toml` > user config > built-in defaults.
    """
    resolved = dict(BUILTIN_DEFAULTS)
    resolved["limits"] = dict(BUILTIN_DEFAULTS["limits"])

    # 1. User config
    u_path = user_config_path or (Path.home() / ".config" / "gloss" / "config.toml")
    if u_path.exists():
        resolved = _deep_merge(resolved, _load_toml_file(u_path))

    # 2. Project `.gloss.toml` or explicit `--config`
    if config_path is not None:
        if not config_path.exists():
            raise ConfigError(f"Configuration file does not exist: {config_path}")
        resolved = _deep_merge(resolved, _load_toml_file(config_path))
    else:
        p_root = project_root or Path.cwd()
        proj_toml = p_root / ".gloss.toml"
        if proj_toml.exists():
            resolved = _deep_merge(resolved, _load_toml_file(proj_toml))

    # 3. CLI overrides (highest precedence)
    if cli_overrides:
        resolved = _deep_merge(resolved, cli_overrides)

    validate_config(resolved)
    resolved["config_hash"] = canonical_sha256(
        {k: v for k, v in resolved.items() if k != "config_hash"}
    )
    return resolved


def validate_config(cfg: dict[str, Any]) -> None:
    if cfg.get("mode") not in VALID_MODES:
        raise ConfigError(f"Unsupported mode {cfg.get('mode')!r}; must be one of {sorted(VALID_MODES)}")
    if cfg.get("profile") not in VALID_PROFILES:
        raise ConfigError(f"Unsupported normalization profile {cfg.get('profile')!r}")
    if cfg.get("speech_verbosity") not in VALID_VERBOSITIES:
        raise ConfigError(f"Unsupported speech_verbosity {cfg.get('speech_verbosity')!r}")
    if cfg.get("log_level") not in VALID_LOG_LEVELS:
        raise ConfigError(f"Unsupported log_level {cfg.get('log_level')!r}")
    limits = cfg.get("limits")
    if not isinstance(limits, dict):
        raise ConfigError("Configuration 'limits' must be a table/dict")
    for k in ("max_artifact_bytes", "max_ir_nodes", "max_graph_depth", "max_trace_steps", "max_regex_length"):
        val = limits.get(k)
        if not isinstance(val, int) or val <= 0:
            raise ConfigError(f"Limit {k!r} must be a positive integer, got {val!r}")


class ContentAddressedCache:
    """Deterministic content-addressed rendering cache with corrupt-entry quarantine/eviction (`WP10`, `WP11`)."""

    def __init__(self, cache_dir: Path, *, enabled: bool = True) -> None:
        self.cache_dir = cache_dir
        self.enabled = enabled
        self.hits = 0
        self.misses = 0
        self.corrupt_evictions = 0

    def make_key(
        self,
        *,
        ir_hash: str,
        renderer_version: str,
        registry_hash: str,
        mode: str,
        config_hash: str,
    ) -> str:
        return canonical_sha256(
            {
                "ir_hash": ir_hash,
                "renderer_version": renderer_version,
                "registry_hash": registry_hash,
                "mode": mode,
                "config_hash": config_hash,
            }
        ).split(":", 1)[1]

    def get(self, key: str) -> dict[str, Any] | None:
        if not self.enabled:
            return None
        path = self.cache_dir / f"{key}.json"
        if not path.exists():
            self.misses += 1
            return None
        try:
            wrapper = json.loads(path.read_text(encoding="utf-8"))
            payload = wrapper["payload"]
            expected_digest = wrapper["payload_sha256"]
            if canonical_sha256(payload) != expected_digest:
                raise ValueError("cache digest mismatch")
            self.hits += 1
            return payload
        except Exception:
            self.corrupt_evictions += 1
            self.misses += 1
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass
            return None

    def put(self, key: str, payload: dict[str, Any]) -> None:
        if not self.enabled:
            return
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        wrapper = {
            "cache_key": key,
            "payload_sha256": canonical_sha256(payload),
            "payload": payload,
        }
        path = self.cache_dir / f"{key}.json"
        path.write_bytes(canonical_dumps(wrapper, pretty=False).encode("utf-8"))


class StructuredLogger:
    """Privacy-safe structured event logger and operational metrics accumulator (`docs/10` §Logs and metrics)."""

    def __init__(self, *, run_id: str = "gloss-local", commit: str = "local", exclude_content: bool = True) -> None:
        self.run_id = run_id
        self.commit = commit
        self.exclude_content = exclude_content
        self.events: list[dict[str, Any]] = []
        self.metrics: dict[str, Any] = {
            "schema_version": SCHEMA_VERSION,
            "gloss_version": __version__,
            "extraction_count": 0,
            "rendering_count": 0,
            "schema_failures": 0,
            "opaque_node_count": 0,
            "unrendered_node_count": 0,
            "cache_hits": 0,
            "cache_misses": 0,
            "corrupt_cache_evictions": 0,
            "latencies_ms": [],
        }

    def record(
        self,
        *,
        severity: str,
        component: str,
        event_code: str,
        declaration: str = "<none>",
        duration_ms: float = 0.0,
        node_id: str | None = None,
        rule_id: str | None = None,
    ) -> dict[str, Any]:
        evt = {
            "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "severity": severity,
            "run_id": self.run_id,
            "declaration": declaration,
            "component": component,
            "event_code": event_code,
            "duration_ms": round(duration_ms, 3),
            "toolchain": f"lean:{SUPPORTED_LEAN_VERSION}/mathlib:{SUPPORTED_MATHLIB_VERSION}",
            "commit": self.commit,
            "node_id": node_id,
            "rule_id": rule_id,
        }
        # Note: raw Lean source and generated English prose are strictly excluded by default (`docs/10`).
        self.events.append(evt)
        self.metrics["latencies_ms"].append(round(duration_ms, 3))
        return evt

    def measure(self):
        start = time.perf_counter()
        return lambda: (time.perf_counter() - start) * 1000.0
