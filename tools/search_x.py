"""Read-only, globally rate-limited wrapper around twitter-cli using repo .env cookies."""
from __future__ import annotations

import os
from pathlib import Path
import random
import subprocess
import sys
import time

from filelock import FileLock

ROOT = Path(__file__).resolve().parents[1]
ENV_FILE = ROOT / ".env"
STATE_DIR = ROOT / ".local"
LOCK_FILE = STATE_DIR / "x_rate.lock"
STAMP_FILE = STATE_DIR / "x_rate.stamp"
TWITTER_BIN = Path.home() / ".local" / "bin" / ("twitter.exe" if os.name == "nt" else "twitter")

ALLOWED_COMMANDS = {
    "search",
    "tweet",
    "article",
    "user",
    "user-posts",
    "list",
    "status",
    "whoami",
}
MIN_GAP_SEC = 18.0
MAX_GAP_SEC = 25.0


def load_env(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        values[k.strip()] = v.strip().strip("'\"")
    return values


def main(argv: list[str]) -> int:
    if not TWITTER_BIN.exists():
        sys.exit(f"twitter-cli binary not found at {TWITTER_BIN}. Run: uv tool install twitter-cli")
    if not argv or argv[0] in ("-h", "--help"):
        print(
            "Usage: python tools/search_x.py [-c|--compact|--no-compact] <command> [args...]\n"
            f"Allowed read-only commands: {', '.join(sorted(ALLOWED_COMMANDS))}\n"
            "Examples:\n"
            '  python tools/search_x.py search "Epoch Capabilities Index" --max 10 --json\n'
            "  python tools/search_x.py tweet https://x.com/user/status/123456 --json\n"
            "  python tools/search_x.py user-posts EpochAIResearch --max 10 --json\n"
            "  python tools/search_x.py article 123456 --markdown"
        )
        return 0

    global_opts: list[str] = []
    compact_default = True
    idx = 0
    while idx < len(argv) and argv[idx].startswith("-"):
        if argv[idx] in ("-c", "--compact", "-v", "--verbose"):
            global_opts.append(argv[idx])
            idx += 1
        elif argv[idx] == "--no-compact":
            compact_default = False
            idx += 1
        elif argv[idx] == "--time" and idx + 1 < len(argv):
            global_opts.extend(argv[idx : idx + 2])
            idx += 2
        else:
            break

    if idx >= len(argv) or argv[idx] not in ALLOWED_COMMANDS:
        cmd = argv[idx] if idx < len(argv) else "<missing>"
        sys.exit(f"Blocked command {cmd!r}. Only read-only commands are permitted: {sorted(ALLOWED_COMMANDS)}")

    subcmd = argv[idx]
    rest = argv[idx + 1 :]
    is_help = any(a in ("-h", "--help") for a in rest)

    dotenv = load_env(ENV_FILE)
    auth = dotenv.get("TWITTER_AUTH_TOKEN") or os.environ.get("TWITTER_AUTH_TOKEN")
    ct0 = dotenv.get("TWITTER_CT0") or os.environ.get("TWITTER_CT0")
    if not is_help and (not auth or not ct0):
        sys.exit("Missing TWITTER_AUTH_TOKEN or TWITTER_CT0 in .env")

    env = dict(os.environ)
    if auth and ct0:
        env["TWITTER_AUTH_TOKEN"] = auth
        env["TWITTER_CT0"] = ct0
    env["PYTHONUTF8"] = "1"

    if compact_default and not global_opts and not is_help and subcmd != "article":
        global_opts = ["--compact"]

    STATE_DIR.mkdir(parents=True, exist_ok=True)
    if is_help:
        proc = subprocess.run([str(TWITTER_BIN), *global_opts, subcmd, *rest], env=env)
        return proc.returncode

    with FileLock(str(LOCK_FILE), timeout=180):
        if STAMP_FILE.exists():
            try:
                last = float(STAMP_FILE.read_text(encoding="utf-8").strip())
                target_gap = random.uniform(MIN_GAP_SEC, MAX_GAP_SEC)
                wait = target_gap - (time.time() - last)
                if wait > 0:
                    time.sleep(wait)
            except ValueError:
                pass
        try:
            proc = subprocess.run([str(TWITTER_BIN), *global_opts, subcmd, *rest], env=env)
            return proc.returncode
        finally:
            STAMP_FILE.write_text(f"{time.time():.3f}", encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
