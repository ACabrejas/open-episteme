#!/usr/bin/env python3
"""Pre-flight readiness gate before Wave 1 can unlock."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys
from typing import Any

ROOT = Path(__file__).resolve().parents[1]

SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,62}$")
HUB_DIR_RE = re.compile(r"^kb/[a-z0-9][a-z0-9_-]+$")
PLACEHOLDER_RE = re.compile(r"\{\{|\}\}|<TBD>|TODO:")

REQUIRED_FILES = (
    "AGENTS.md",
    "WORKFLOW_SPEC.md",
    "kb/_schema.md",
    "kb/DECISIONS.md",
    "kb/_index.md",
)

REQUIRED_ROLES = (
    "chief_coordinator",
    "mechanical_workhorse",
    "discovery_multimodal_workhorse",
    "stateless_red_teamer",
)


def _is_int(val: Any) -> bool:
    return isinstance(val, int) and not isinstance(val, bool)


def _is_number(val: Any) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool)


def _is_nonempty_str(val: Any, min_len: int = 1) -> bool:
    return isinstance(val, str) and len(val.strip()) >= min_len


def _load_json_object(path: Path, label: str, errors: list[str]) -> dict[str, Any] | None:
    if not path.exists():
        errors.append(f"Missing required file: {label}")
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        errors.append(f"Invalid JSON in {label}: {exc}")
        return None
    if not isinstance(data, dict):
        errors.append(f"{label} must be a JSON object")
        return None
    return data


def _validate_against_schema(
    data: Any,
    schema: dict[str, Any],
    root_schema: dict[str, Any],
    path: str,
    errors: list[str],
) -> None:
    """Minimal stdlib JSON Schema validator covering the subset used by config/*.schema.json."""
    if "$ref" in schema:
        ref = schema["$ref"]
        if isinstance(ref, str) and ref.startswith("#/$defs/"):
            def_name = ref.split("/", 2)[2]
            target = (root_schema.get("$defs") or {}).get(def_name)
            if isinstance(target, dict):
                _validate_against_schema(data, target, root_schema, path, errors)
        return

    if "const" in schema:
        expected = schema["const"]
        if data != expected or type(data) is not type(expected):
            errors.append(f"{path}: must equal {expected!r}, got {data!r}")
            return

    if "enum" in schema:
        allowed = schema["enum"]
        if data not in allowed:
            errors.append(f"{path}: must be one of {allowed!r}, got {data!r}")
            return

    expected_type = schema.get("type")
    if expected_type is not None:
        types = expected_type if isinstance(expected_type, list) else [expected_type]
        matched = False
        for t in types:
            if t == "object" and isinstance(data, dict):
                matched = True
            elif t == "array" and isinstance(data, list):
                matched = True
            elif t == "string" and isinstance(data, str):
                matched = True
            elif t == "boolean" and isinstance(data, bool):
                matched = True
            elif t == "integer" and _is_int(data):
                matched = True
            elif t == "number" and _is_number(data):
                matched = True
            elif t == "null" and data is None:
                matched = True
        if not matched:
            errors.append(f"{path}: expected type {expected_type}, got {type(data).__name__}")
            return

    if isinstance(data, str):
        min_len = schema.get("minLength")
        if _is_int(min_len) and len(data) < min_len:
            errors.append(f"{path}: length {len(data)} < minLength {min_len}")
        pattern = schema.get("pattern")
        if isinstance(pattern, str) and re.search(pattern, data) is None:
            errors.append(f"{path}: value {data!r} does not match pattern {pattern!r}")

    if _is_number(data):
        minimum = schema.get("minimum")
        maximum = schema.get("maximum")
        if _is_number(minimum) and data < minimum:
            errors.append(f"{path}: value {data} < minimum {minimum}")
        if _is_number(maximum) and data > maximum:
            errors.append(f"{path}: value {data} > maximum {maximum}")

    if isinstance(data, list):
        min_items = schema.get("minItems")
        max_items = schema.get("maxItems")
        if _is_int(min_items) and len(data) < min_items:
            errors.append(f"{path}: item count {len(data)} < minItems {min_items}")
        if _is_int(max_items) and len(data) > max_items:
            errors.append(f"{path}: item count {len(data)} > maxItems {max_items}")
        item_schema = schema.get("items")
        if isinstance(item_schema, dict):
            for idx, item in enumerate(data):
                _validate_against_schema(item, item_schema, root_schema, f"{path}[{idx}]", errors)

    if isinstance(data, dict):
        for req_key in schema.get("required") or []:
            if req_key not in data:
                errors.append(f"{path}: missing required key '{req_key}'")
        props = schema.get("properties") or {}
        for key, prop_schema in props.items():
            if key in data and isinstance(prop_schema, dict):
                _validate_against_schema(data[key], prop_schema, root_schema, f"{path}.{key}", errors)


def _validate_project_fallback(cfg: dict[str, Any], errors: list[str]) -> None:
    req = (
        "project_slug", "title", "status", "language", "owner_signoff", "scale_profile",
        "drafting_gate", "epistemic_bands", "hub_directories", "synthesis_docs",
        "backstops", "discovery_tracks", "anti_drift_reject_examples", "red_team",
    )
    for key in req:
        if key not in cfg:
            errors.append(f"project.json: missing required key '{key}'")
    slug = cfg.get("project_slug")
    if "project_slug" in cfg and (not isinstance(slug, str) or not SLUG_RE.match(slug)):
        errors.append(f"project.json.project_slug: invalid slug {slug!r}")
    if "title" in cfg and not _is_nonempty_str(cfg.get("title"), 5):
        errors.append("project.json.title: must be a string of length >= 5")
    valid_statuses = {"scoping", "ready_for_wave_1", "research_active", "drafting_unlocked"}
    if "status" in cfg and cfg.get("status") not in valid_statuses:
        errors.append(f"project.json.status: must be one of {sorted(valid_statuses)}")
    valid_profiles = {"focused_brief", "standard_investigation", "flagship_quarry", "custom"}
    if "scale_profile" in cfg and cfg.get("scale_profile") not in valid_profiles:
        errors.append(f"project.json.scale_profile: must be one of {sorted(valid_profiles)}")


def _validate_runtime_fallback(cfg: dict[str, Any], errors: list[str]) -> None:
    for key in ("transport", "budget_mode", "roles"):
        if key not in cfg:
            errors.append(f"runtime.json: missing required key '{key}'")
    valid_transports = {"standalone_cli", "mrmak_board", "hybrid"}
    if "transport" in cfg and cfg.get("transport") not in valid_transports:
        errors.append(f"runtime.json.transport: must be one of {sorted(valid_transports)}")
    valid_budgets = {"cli_subscriptions_zero_api", "mixed_subscription_and_api", "api_only", "local_models"}
    if "budget_mode" in cfg and cfg.get("budget_mode") not in valid_budgets:
        errors.append(f"runtime.json.budget_mode: must be one of {sorted(valid_budgets)}")


def check_readiness(root: Path, allow_unsigned: bool = False) -> dict[str, Any]:
    errors: list[str] = []
    checked_files: list[str] = []
    checked_dirs: list[str] = []

    project_path = root / "config/project.json"
    runtime_path = root / "config/runtime.json"
    project_cfg = _load_json_object(project_path, "config/project.json", errors)
    runtime_cfg = _load_json_object(runtime_path, "config/runtime.json", errors)

    # Validate project.json against schema (if present) plus critical semantic gates.
    if project_cfg is not None:
        p_schema_path = root / "config/project.schema.json"
        if p_schema_path.exists():
            try:
                p_schema = json.loads(p_schema_path.read_text(encoding="utf-8"))
                _validate_against_schema(project_cfg, p_schema, p_schema, "project.json", errors)
            except Exception as exc:
                errors.append(f"Failed to load config/project.schema.json: {exc}")
        else:
            _validate_project_fallback(project_cfg, errors)

        # Explicit pre-flight invariants.
        lang = project_cfg.get("language")
        if not isinstance(lang, dict) or not _is_nonempty_str(lang.get("working_language"), 2):
            errors.append("project.json.language.working_language must be a non-empty string (>= 2 chars)")

        dg = project_cfg.get("drafting_gate")
        if not isinstance(dg, dict) or dg.get("locked") is not True:
            errors.append("project.json.drafting_gate.locked must be true before Wave 1")
        if isinstance(dg, dict) and not _is_nonempty_str(dg.get("unlock_condition"), 10):
            errors.append("project.json.drafting_gate.unlock_condition must be a concrete string (>= 10 chars)")

        anti_drift = project_cfg.get("anti_drift_reject_examples")
        if (
            not isinstance(anti_drift, list)
            or len([x for x in anti_drift if _is_nonempty_str(x, 10)]) < 2
        ):
            errors.append("project.json.anti_drift_reject_examples must include >= 2 concrete examples (>= 10 chars)")

        tracks = project_cfg.get("discovery_tracks")
        if not isinstance(tracks, list) or len(tracks) < 1:
            errors.append("project.json.discovery_tracks must include >= 1 track")

        signoff = project_cfg.get("owner_signoff")
        if not allow_unsigned:
            if not isinstance(signoff, dict) or signoff.get("approved") is not True:
                errors.append(
                    "project.json.owner_signoff.approved must be true (or pass --allow-unsigned for pre-signoff check)"
                )

        # Optional news_backquery gate: zero checks when absent or enabled != true.
        nbq = project_cfg.get("news_backquery")
        if isinstance(nbq, dict) and nbq.get("enabled") is True:
            cfg_rel = str(nbq.get("config_file") or "config/news_feeds.json").strip().replace("\\", "/")
            checked_files.append(cfg_rel)
            feeds_path = root / cfg_rel
            feeds_cfg = _load_json_object(feeds_path, cfg_rel, errors)
            if feeds_cfg is not None:
                nf_schema_path = root / "config/news_feeds.schema.json"
                if nf_schema_path.exists():
                    try:
                        nf_schema = json.loads(nf_schema_path.read_text(encoding="utf-8"))
                        _validate_against_schema(feeds_cfg, nf_schema, nf_schema, cfg_rel, errors)
                    except Exception as exc:
                        errors.append(f"Failed to load config/news_feeds.schema.json: {exc}")
                raw_text = feeds_path.read_text(encoding="utf-8", errors="replace")
                for lineno, line in enumerate(raw_text.splitlines(), 1):
                    match = PLACEHOLDER_RE.search(line)
                    if match:
                        errors.append(f"{cfg_rel}:{lineno}: unfilled placeholder {match.group(0)!r}")
                enabled_count = sum(
                    1
                    for section in ("feeds", "queries", "x_queries")
                    for entry in (feeds_cfg.get(section) or [])
                    if isinstance(entry, dict) and entry.get("enabled", True) is True
                )
                if enabled_count < 1:
                    errors.append(
                        f"{cfg_rel}: must include at least 1 enabled entry in feeds, queries, or x_queries when news_backquery.enabled is true"
                    )

    # Validate runtime.json against schema (if present) plus all 4 required roles.
    if runtime_cfg is not None:
        r_schema_path = root / "config/runtime.schema.json"
        if r_schema_path.exists():
            try:
                r_schema = json.loads(r_schema_path.read_text(encoding="utf-8"))
                _validate_against_schema(runtime_cfg, r_schema, r_schema, "runtime.json", errors)
            except Exception as exc:
                errors.append(f"Failed to load config/runtime.schema.json: {exc}")
        else:
            _validate_runtime_fallback(runtime_cfg, errors)

        roles = runtime_cfg.get("roles")
        if not isinstance(roles, dict):
            errors.append("runtime.json.roles must be an object binding all 4 roles")
        else:
            for role in REQUIRED_ROLES:
                binding = roles.get(role)
                if not isinstance(binding, dict):
                    errors.append(f"runtime.json.roles.{role}: missing role binding")
                    continue
                for field in ("provider", "cli_or_runtime", "model", "delegation_method"):
                    if not _is_nonempty_str(binding.get(field), 2):
                        errors.append(f"runtime.json.roles.{role}.{field}: must be a non-empty string (>= 2 chars)")

    # Check required compiled files and scan for unfilled placeholders.
    files_to_check = list(REQUIRED_FILES)
    if project_cfg is not None:
        rt = project_cfg.get("red_team")
        if isinstance(rt, dict) and rt.get("enabled") is True:
            persona = rt.get("persona_file")
            if _is_nonempty_str(persona):
                files_to_check.append(str(persona).strip().replace("\\", "/"))
            else:
                errors.append("project.json.red_team.persona_file must be set when red_team.enabled is true")

    for rel in files_to_check:
        fpath = root / rel
        checked_files.append(rel)
        if not fpath.exists() or not fpath.is_file():
            errors.append(f"Missing required compiled file: {rel}")
            continue
        text = fpath.read_text(encoding="utf-8", errors="replace")
        if not text.strip():
            errors.append(f"Required compiled file is empty: {rel}")
            continue
        for lineno, line in enumerate(text.splitlines(), 1):
            match = PLACEHOLDER_RE.search(line)
            if match:
                errors.append(f"{rel}:{lineno}: unfilled placeholder {match.group(0)!r}")
        if rel == "kb/DECISIONS.md" and "NO_PREMATURE_DRAFTING" not in text:
            errors.append("kb/DECISIONS.md must explicitly record NO_PREMATURE_DRAFTING")

    # Check every hub directory listed in project.json exists on disk.
    if project_cfg is not None:
        hub_dirs = project_cfg.get("hub_directories")
        if isinstance(hub_dirs, list):
            for entry in hub_dirs:
                if not isinstance(entry, str) or not entry.strip():
                    errors.append(f"Invalid hub_directories entry: {entry!r}")
                    continue
                norm = entry.strip().replace("\\", "/").strip("/")
                checked_dirs.append(norm)
                if not HUB_DIR_RE.match(norm):
                    errors.append(f"hub_directories entry '{norm}' must match ^kb/[a-z0-9][a-z0-9_-]+$")
                    continue
                dpath = root / norm
                if not dpath.exists() or not dpath.is_dir():
                    errors.append(f"Missing hub directory on disk: {norm}")

    return {
        "ok": len(errors) == 0,
        "allow_unsigned": allow_unsigned,
        "checked_files": checked_files,
        "checked_dirs": checked_dirs,
        "error_count": len(errors),
        "errors": errors,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--allow-unsigned",
        action="store_true",
        help="Validate everything except owner_signoff.approved == true.",
    )
    parser.add_argument("--json", action="store_true", help="Output structured JSON.")
    parser.add_argument("--root", help="Override workspace root directory.")
    args = parser.parse_args()

    target_root = Path(args.root).resolve() if args.root else ROOT
    result = check_readiness(target_root, allow_unsigned=args.allow_unsigned)

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        if result["ok"]:
            mode = " (unsigned pre-check)" if args.allow_unsigned else ""
            print(
                f"PASS: Workspace is ready for Wave 1{mode} "
                f"({len(result['checked_files'])} files, {len(result['checked_dirs'])} hub dirs checked)."
            )
        else:
            print(f"FAIL: {result['error_count']} readiness error(s):", file=sys.stderr)
            for err in result["errors"]:
                print(f"  - {err}", file=sys.stderr)
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
