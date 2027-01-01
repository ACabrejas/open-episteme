"""Initialize hub directories, MCP configs, and local Basic Memory registration."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,62}$")
DEFAULT_BMIGNORE = "archive/\nassets/\n"


def default_bm_bin(name: str) -> Path:
    exe = f"{name}.exe" if os.name == "nt" else name
    return Path.home() / ".local" / "bin" / exe


def write_codex_toml(path: Path, bm_path: str, project: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    toml = (
        "[mcp_servers.basic-memory]\n"
        f"command = '{bm_path}'\n"
        f'args = ["mcp","--project","{project}"]\n'
        "startup_timeout_sec = 120\n"
        "tool_timeout_sec = 120\n\n"
        "[mcp_servers.basic-memory.env]\n"
        'BASIC_MEMORY_DATABASE_BACKEND = "sqlite"\n'
        'BASIC_MEMORY_SEMANTIC_EMBEDDING_PROVIDER = "fastembed"\n'
        'BASIC_MEMORY_SEMANTIC_EMBEDDING_MODEL = "bge-small-en-v1.5"\n'
        'BASIC_MEMORY_CLOUD_MODE = "false"\n'
        'HF_HUB_DISABLE_TELEMETRY = "1"\n'
        'PYTHONUTF8 = "1"\n'
    )
    path.write_text(toml, encoding="utf-8")


def write_mcp_json(path: Path, bm_path: str, project: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "mcpServers": {
            "basic-memory": {
                "command": bm_path,
                "args": ["mcp", "--project", project],
                "env": {
                    "BASIC_MEMORY_DATABASE_BACKEND": "sqlite",
                    "BASIC_MEMORY_SEMANTIC_EMBEDDING_PROVIDER": "fastembed",
                    "BASIC_MEMORY_SEMANTIC_EMBEDDING_MODEL": "bge-small-en-v1.5",
                    "BASIC_MEMORY_CLOUD_MODE": "false",
                    "HF_HUB_DISABLE_TELEMETRY": "1",
                    "PYTHONUTF8": "1",
                },
            }
        }
    }
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def load_config(cfg_path: Path) -> dict:
    if not cfg_path.exists():
        sys.exit(f"Config file not found: {cfg_path}")
    try:
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    except Exception as exc:
        sys.exit(f"Invalid JSON in {cfg_path}: {exc}")
    if not isinstance(cfg, dict):
        sys.exit(f"Config file must be a JSON object: {cfg_path}")
    return cfg


def init_workspace(
    root: Path,
    slug: str,
    hub_directories: list[str] | None = None,
    bm_bin: str | None = None,
    skip_bm_register: bool = False,
) -> dict:
    if not SLUG_RE.match(slug):
        raise ValueError("Invalid project slug: use 2-63 lowercase letters, digits, hyphens, or underscores.")

    created_dirs: list[str] = []
    kb_dir = root / "kb"
    kb_dir.mkdir(parents=True, exist_ok=True)

    root_resolved = root.resolve()
    for entry in hub_directories or []:
        norm = entry.strip().replace("\\", "/").strip("/")
        target = (root / norm).resolve()
        if root_resolved not in target.parents:
            raise ValueError(f"Hub directory escapes workspace root: {entry!r}")
        target.mkdir(parents=True, exist_ok=True)
        created_dirs.append(norm)

    bmignore_path = kb_dir / ".bmignore"
    if not bmignore_path.exists():
        bmignore_path.write_text(DEFAULT_BMIGNORE, encoding="utf-8")

    bm_mcp = Path(bm_bin) if bm_bin else default_bm_bin("basic-memory")
    bm_cli = default_bm_bin("bm")
    bm_str = str(bm_mcp)

    write_codex_toml(root / ".codex/config.toml", bm_str, slug)
    write_mcp_json(root / ".agents/mcp_config.json", bm_str, slug)
    write_mcp_json(root / ".agents/plugins/research-kb/mcp_config.json", bm_str, slug)

    plugin_path = root / ".agents/plugins/research-kb/plugin.json"
    plugin_path.parent.mkdir(parents=True, exist_ok=True)
    plugin_path.write_text(
        json.dumps(
            {
                "$schema": "https://antigravity.google/schemas/v1/plugin.json",
                "name": "research-kb",
                "description": f"Local Basic Memory search and notes for the {slug} project.",
                "version": "2.0.0",
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    updated_skills: list[str] = []
    for rel_skill, placeholder in (
        (".agents/skills/research-loop/SKILL.md", "open-episteme-template"),
        (".agents/skills/research-kb/SKILL.md", "research-kb-template"),
    ):
        skill_path = root / rel_skill
        if skill_path.exists():
            text = skill_path.read_text(encoding="utf-8")
            if placeholder in text:
                skill_path.write_text(text.replace(placeholder, slug), encoding="utf-8")
                updated_skills.append(rel_skill)

    if not skip_bm_register and bm_cli.exists():
        subprocess.run([str(bm_cli), "project", "add", slug, str(kb_dir.resolve())], check=False)
        subprocess.run([str(bm_cli), "reindex", "-p", slug], check=False)

    return {
        "ok": True,
        "project": slug,
        "basic_memory_bin": bm_str,
        "kb_dir": str(kb_dir),
        "created_hub_directories": created_dirs,
        "bmignore_path": str(bmignore_path),
        "updated_skills": updated_skills,
    }


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--project", help="Lowercase Basic Memory project slug (e.g. my-research-kb)")
    p.add_argument("--from-config", help="Path to config/project.json to initialize slug and hub directories")
    p.add_argument("--bm-bin", help="Override path to basic-memory executable")
    p.add_argument("--root", help="Override workspace root directory")
    p.add_argument("--skip-bm-register", action="store_true", help="Write config files without calling bm project add")
    args = p.parse_args()

    target_root = Path(args.root).resolve() if args.root else ROOT
    if not args.project and not args.from_config:
        sys.exit("Specify --from-config <path> and/or --project <slug>.")

    hub_dirs: list[str] = []
    slug = args.project.strip() if args.project else ""
    working_language: str | None = None

    if args.from_config:
        cfg_path = Path(args.from_config)
        if not cfg_path.is_absolute():
            cfg_path = (target_root / cfg_path).resolve()
        cfg = load_config(cfg_path)
        if not slug:
            raw_slug = cfg.get("project_slug")
            if not isinstance(raw_slug, str) or not raw_slug.strip():
                sys.exit(f"Missing valid project_slug in {cfg_path}")
            slug = raw_slug.strip()
        raw_hubs = cfg.get("hub_directories")
        if isinstance(raw_hubs, list):
            hub_dirs = [h for h in raw_hubs if isinstance(h, str) and h.strip()]
        raw_lang = cfg.get("language")
        if isinstance(raw_lang, dict) and isinstance(raw_lang.get("working_language"), str):
            working_language = raw_lang["working_language"].strip() or None

    try:
        result = init_workspace(
            root=target_root,
            slug=slug,
            hub_directories=hub_dirs,
            bm_bin=args.bm_bin,
            skip_bm_register=args.skip_bm_register,
        )
    except ValueError as exc:
        sys.exit(str(exc))

    if working_language:
        result["working_language"] = working_language
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
