#!/usr/bin/env python3
"""Authoritative GLOSS package, schema, governance, fixture, and test validator."""
from __future__ import annotations

from pathlib import Path
import json
import subprocess
import sys
import yaml
from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

errors: list[str] = []


def load_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        errors.append(f"{path}: invalid JSON: {exc}")
        return None


def load_yaml(path: Path):
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8"))
    except Exception as exc:
        errors.append(f"{path}: invalid YAML: {exc}")
        return None


def validate_data(instance, schema_path: Path, label: Path) -> None:
    schema = load_json(schema_path)
    if instance is None or schema is None:
        return
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    for err in sorted(validator.iter_errors(instance), key=lambda e: list(e.path)):
        loc = ".".join(map(str, err.path)) or "<root>"
        errors.append(f"{label}:{loc}: {err.message}")


required = [
    "README.md",
    "MASTER_SPEC.md",
    "VERSION",
    "INITIATION_REPORT.md",
    "docs/00_PRODUCT_CHARTER.md",
    "docs/13_WORK_PACKAGES.md",
    "docs/RISK_REGISTER.md",
    "docs/TERMINOLOGY.md",
    "docs/TRACEABILITY_MATRIX.md",
    "prompts/00_CODEX_INITIATOR.md",
    "schemas/semantic_ir.schema.json",
    "schemas/rendering.schema.json",
    "governance/agent_review.template.yaml",
    "governance/work_package.template.yaml",
    "scaffold/lean-toolchain",
]
for rel in required:
    if not (ROOT / rel).exists():
        errors.append(f"missing required artifact: {rel}")

# 1. Validate all JSON Schemas themselves
schema_files = sorted((ROOT / "schemas").glob("*.schema.json"))
for schema in schema_files:
    data = load_json(schema)
    if data is not None:
        try:
            Draft202012Validator.check_schema(data)
        except Exception as exc:
            errors.append(f"{schema}: schema error: {exc}")

# 2. Validate fixtures (WP0 requires >= 50 seed fixtures)
fixture_files = sorted((ROOT / "examples/fixtures").rglob("*.json"))
if len(fixture_files) < 50:
    errors.append(f"WP0 requires at least 50 fixtures, found {len(fixture_files)}")
seen_fixture_ids: set[str] = set()
for fpath in fixture_files:
    fdata = load_json(fpath)
    validate_data(fdata, ROOT / "schemas/fixture.schema.json", fpath)
    if isinstance(fdata, dict):
        fid = fdata.get("fixture_id")
        if fid in seen_fixture_ids:
            errors.append(f"duplicate fixture_id {fid!r} in {fpath}")
        if isinstance(fid, str):
            seen_fixture_ids.add(fid)

# 3. Validate rendering outputs & IR examples
for opath in sorted((ROOT / "examples/outputs").rglob("*.rendering.json")):
    validate_data(load_json(opath), ROOT / "schemas/rendering.schema.json", opath)
for irpath in sorted((ROOT / "examples/outputs").rglob("*.ir.json")):
    validate_data(load_json(irpath), ROOT / "schemas/semantic_ir.schema.json", irpath)
for trpath in sorted((ROOT / "examples/outputs").rglob("*.trace.json")):
    validate_data(load_json(trpath), ROOT / "schemas/proof_trace.schema.json", trpath)
for mpath in sorted((ROOT / "examples/outputs").rglob("*.manifest.json")):
    validate_data(load_json(mpath), ROOT / "schemas/experiment_manifest.schema.json", mpath)
for cpath in sorted((ROOT / "examples/outputs").rglob("*.corpus.json")):
    validate_data(load_json(cpath), ROOT / "schemas/corpus_record.schema.json", cpath)

# 4. Validate rules (examples/rules + rules/)
rule_files = sorted((ROOT / "examples/rules").rglob("*.yaml"))
if (ROOT / "rules").exists():
    rule_files.extend(sorted((ROOT / "rules").rglob("*.yaml")))
for rpath in rule_files:
    rdata = load_yaml(rpath)
    validate_data(rdata, ROOT / "schemas/rule.schema.json", rpath)

# 5. Validate templates, ADRs, Work Packages, and Council Reviews
validate_data(
    load_yaml(ROOT / "governance/work_package.template.yaml"),
    ROOT / "schemas/work_package.schema.json",
    ROOT / "governance/work_package.template.yaml",
)
validate_data(
    load_yaml(ROOT / "governance/agent_review.template.yaml"),
    ROOT / "schemas/agent_review.schema.json",
    ROOT / "governance/agent_review.template.yaml",
)

adr_files = sorted((ROOT / "governance/decisions").glob("ADR-*.json"))
if len(adr_files) < 8:
    errors.append(f"docs/12 requires at least 8 ADRs, found {len(adr_files)}")
for apath in adr_files:
    validate_data(load_json(apath), ROOT / "schemas/decision_record.schema.json", apath)

wp_files = sorted((ROOT / "governance/work_packages").glob("WP*.yaml"))
wp_map: dict[str, list[str]] = {}
if len(wp_files) != 13:
    errors.append(f"expected 13 work packages (WP0-WP12), found {len(wp_files)}")
for wpath in wp_files:
    wdata = load_yaml(wpath)
    validate_data(wdata, ROOT / "schemas/work_package.schema.json", wpath)
    if isinstance(wdata, dict) and "id" in wdata:
        wp_map[wdata["id"]] = list(wdata.get("dependencies", []))

# Check WP DAG cycle-freedom
visiting: set[str] = set()
visited: set[str] = set()


def _visit_wp(node: str) -> None:
    if node in visiting:
        errors.append(f"work-package dependency cycle at {node}")
        return
    if node in visited:
        return
    visiting.add(node)
    for dep in wp_map.get(node, []):
        if dep not in wp_map:
            errors.append(f"work-package {node} depends on unknown {dep}")
        else:
            _visit_wp(dep)
    visiting.remove(node)
    visited.add(node)


for wp_id in sorted(wp_map):
    _visit_wp(wp_id)

review_files = sorted((ROOT / "governance/reviews").glob("*.agent_review.yaml"))
for revpath in review_files:
    validate_data(load_yaml(revpath), ROOT / "schemas/agent_review.schema.json", revpath)

# 6. Cross-artifact invariants & continuity check
version = (ROOT / "VERSION").read_text(encoding="utf-8").strip() if (ROOT / "VERSION").exists() else None
if version != "1.0.0":
    errors.append(f"VERSION must be 1.0.0, found {version!r}")
if "v4.32.0" not in (ROOT / "scaffold/lean-toolchain").read_text(encoding="utf-8"):
    errors.append("stable Lean pin must be v4.32.0")

try:
    from scripts.validate_agent_continuity_adoption import validate as validate_continuity

    validate_continuity(ROOT)
except Exception as exc:
    errors.append(f"continuity adoption validation failed: {exc}")

if errors:
    print("PACKAGE VALIDATION FAILED", file=sys.stderr)
    for item in errors:
        print(f"- {item}", file=sys.stderr)
    raise SystemExit(1)

# 7. Execute registered unit test suites (including GCL-CIR-001 routing guard)
contracts_only = "--contracts-only" in sys.argv[1:]
if contracts_only:
    subprocess.run(
        [
            sys.executable,
            "-m",
            "unittest",
            "tests/test_gcl_component_routing.py",
            "tests/test_gloss_wp0_foundations.py",
            "tests.test_gloss_wp12_release_and_cleanroom.GlossWP12ReleaseAndCleanroomTest.test_cross_package_version_and_pin_consistency",
            "tests.test_gloss_wp12_release_and_cleanroom.GlossWP12ReleaseAndCleanroomTest.test_all_13_work_packages_complete_and_staffing_reviews_compliant",
            "tests.test_gloss_wp12_release_and_cleanroom.GlossWP12ReleaseAndCleanroomTest.test_release_checklist_reports_and_manifest_sha256_integrity",
            "-v",
        ],
        cwd=ROOT,
        check=True,
    )
else:
    subprocess.run(
        [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-p", "test_*.py", "-v"],
        cwd=ROOT,
        check=True,
    )
print("PACKAGE VALIDATION PASSED")
print(
    f"Validated {len(schema_files)} schemas, {len(fixture_files)} fixtures, "
    f"{len(rule_files)} rules, {len(adr_files)} ADRs, and {len(wp_files)} work packages."
)
