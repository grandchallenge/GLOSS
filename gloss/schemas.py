"""Centralized JSON Schema 2020-12 contract validation for GLOSS artifacts."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any
from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parents[1]
SCHEMAS_DIR = ROOT / "schemas"


@lru_cache(maxsize=32)
def load_schema(schema_name: str) -> dict[str, Any]:
    filename = schema_name if schema_name.endswith(".schema.json") else f"{schema_name}.schema.json"
    path = SCHEMAS_DIR / filename
    if not path.exists():
        raise FileNotFoundError(f"Unknown GLOSS schema: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def validate_instance(instance: Any, schema_name: str) -> list[str]:
    schema = load_schema(schema_name)
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    errs: list[str] = []
    for err in sorted(validator.iter_errors(instance), key=lambda e: list(e.path)):
        loc = ".".join(map(str, err.path)) or "<root>"
        errs.append(f"{loc}: {err.message}")
    return errs


def assert_valid(instance: Any, schema_name: str, context: str = "") -> None:
    errs = validate_instance(instance, schema_name)
    if errs:
        prefix = f"{context}: " if context else ""
        raise ValueError(prefix + "; ".join(errs))
