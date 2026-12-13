"""Deterministic canonical JSON serialization and SHA-256 content addressing."""
from __future__ import annotations

import hashlib
import json
import math
from typing import Any


def _normalize_value(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): _normalize_value(value[k]) for k in sorted(value.keys(), key=str)}
    if isinstance(value, (list, tuple)):
        return [_normalize_value(item) for item in value]
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError(f"Non-finite float not permitted in canonical JSON: {value!r}")
        return round(value, 10)
    return value


def canonical_dumps(payload: Any, *, pretty: bool = False) -> str:
    """Serialize JSON deterministically with sorted keys and UTF-8 stability."""
    normalized = _normalize_value(payload)
    if pretty:
        return json.dumps(normalized, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    return json.dumps(normalized, separators=(",", ":"), sort_keys=True, ensure_ascii=False)


def canonical_sha256(payload: Any, *, exclude_keys: set[str] | None = None) -> str:
    """Compute a sha256:<hex> digest over canonicalized JSON."""
    if isinstance(payload, dict) and exclude_keys:
        filtered = {k: v for k, v in payload.items() if k not in exclude_keys}
    else:
        filtered = payload
    raw = canonical_dumps(filtered, pretty=False).encode("utf-8")
    return "sha256:" + hashlib.sha256(raw).hexdigest()
