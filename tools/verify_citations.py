"""Deterministic 0-token citation locator and verbatim quote verifier."""
import argparse
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "raw/sources.jsonl"

TAG_PREFIX = r"(?:(?:OBSERVED|INFERENCE:\s*(?:SIGNAL|FORECAST))\s*[:|]\s*)?"
LOCATOR_RE = re.compile(
    rf"\[{TAG_PREFIX}(SRC-\d{{4}}),\s*p\.\s*(\d+)(?:\s*[-–]\s*(\d+))?(?:\s*\|[^\]]*)?\]"
)
# Some source notes group non-contiguous pages or several sources in one
# bracket. Keep the ordinary locator grammar and check each span separately.
GROUPED_RE = re.compile(
    rf"\[{TAG_PREFIX}(SRC-\d{{4}},\s*pp?\.\s*\d[^\[\]|]*)(?:\|[^\]]*)?\]"
)
SOURCE_PAGES_RE = re.compile(r"(SRC-\d{4}),\s*pp?\.\s*(.+)")
SPAN_RE = re.compile(r"(?:pp?\.\s*)?(\d+)(?:\s*[-–]\s*(\d+))?")
# Pair short strings too. Filtering by length before matching pairs can treat
# the closing quote of a short literal as the start of a long quotation.
QUOTE_RE = re.compile(r'“([^”\n]*)”|"([^"\n]*)"')
PAGE_SPLIT_RE = re.compile(r"<!--\s*PAGE\s+(\d+)\s*-->")
MD_STRIP_RE = re.compile(r"(?:~~|</?(?:u|sup|sub|em|strong|b|i)>|[*_`])")


def _skip_files() -> set[Path]:
    return {
        (ROOT / "kb/_schema.md").resolve(),
        (ROOT / "kb/SKILL.md").resolve(),
    }


def _archive_dir() -> Path:
    return (ROOT / "kb/archive").resolve()


def load_synthesis_docs() -> list[Path]:
    """Read optional synthesis_docs paths from config/project.json."""
    cfg_path = ROOT / "config/project.json"
    if not cfg_path.exists():
        return []
    try:
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    if not isinstance(cfg, dict):
        return []
    docs = cfg.get("synthesis_docs")
    if not isinstance(docs, list):
        return []
    out: list[Path] = []
    for item in docs:
        if isinstance(item, str) and item.strip():
            p = Path(item.strip())
            out.append(p if p.is_absolute() else (ROOT / p))
    return out


def normalize(text: str) -> str:
    text = text.replace("\u00ad", "").replace("\u2019", "'").replace("\u2018", "'")
    text = text.replace("\u201c", '"').replace("\u201d", '"')
    text = text.replace("\u2013", "-").replace("\u2014", "-")
    text = MD_STRIP_RE.sub("", text)
    # Remove markdown link URLs [label](url) -> label so linked PDF lines match quotes.
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    return re.sub(r"\s+", " ", text).strip().lower()


def load_manifest():
    if not MANIFEST.exists():
        return {}
    out = {}
    with MANIFEST.open(encoding="utf-8") as f:
        for line in f:
            if line.strip():
                row = json.loads(line)
                out[row["id"]] = row
    return out


def load_pages(row, cache):
    sid = row["id"]
    if sid in cache:
        return cache[sid]
    md_path = ROOT / row["md_path"]
    if not md_path.exists():
        cache[sid] = {}
        return cache[sid]
    raw_text = md_path.read_text(encoding="utf-8", errors="replace")
    parts = PAGE_SPLIT_RE.split(raw_text)
    pages = {}
    # parts = [header, page_num_1, page_body_1, page_num_2, page_body_2, ...]
    for i in range(1, len(parts) - 1, 2):
        pnum = int(parts[i])
        body = re.sub(r"^\s*\[Page\s+\d+\]\s*", "", parts[i + 1]).strip()
        pages[pnum] = body
    cache[sid] = pages
    return pages


def iter_markdown_files(targets):
    explicit = bool(targets)
    if not targets:
        targets = [ROOT / "kb", ROOT / "deliverables"] + load_synthesis_docs()
    skip_files = _skip_files()
    archive_dir = _archive_dir()
    seen: set[Path] = set()
    for t in targets:
        path = Path(t)
        if not path.is_absolute():
            path = (ROOT / path).resolve()
        else:
            path = path.resolve()
        if not path.exists():
            continue
        if path.is_file() and path.suffix.lower() == ".md":
            if path not in skip_files and path not in seen:
                seen.add(path)
                yield path
        elif path.is_dir():
            for child in sorted(path.rglob("*.md")):
                resolved = child.resolve()
                if resolved in skip_files or resolved in seen:
                    continue
                if not explicit and (resolved == archive_dir or archive_dir in resolved.parents):
                    continue
                seen.add(resolved)
                yield resolved


def iter_locators(line, errors, location):
    """Yield (source, first, last) for each cited range, never filling gaps."""
    for bracket in GROUPED_RE.finditer(line):
        simple = LOCATOR_RE.fullmatch(bracket[0])
        if simple:
            yield simple.groups()
            continue
        for item in bracket[1].split(";"):
            source = SOURCE_PAGES_RE.fullmatch(item.strip())
            if not source:
                errors.append(f"{location}: Malformed source in {bracket[0]}")
                continue
            for pages in source[2].split(","):
                span = SPAN_RE.fullmatch(pages.strip())
                if not span:
                    errors.append(f"{location}: Malformed page span in {bracket[0]}")
                    continue
                yield source[1], span[1], span[2]


def verify_file(path: Path, manifest: dict, page_cache: dict):
    errors = []
    checked_locators = 0
    checked_quotes = 0
    rel = path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else str(path)
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    in_code_fence = False

    for lineno, line in enumerate(lines, 1):
        if line.strip().startswith("```"):
            in_code_fence = not in_code_fence
            continue
        if in_code_fence:
            continue
        if "SRC-" not in line:
            continue

        valid_page_texts = []
        for sid, p_start_s, p_end_s in iter_locators(line, errors, f"{rel}:{lineno}"):
            checked_locators += 1
            p_start = int(p_start_s)
            p_end = int(p_end_s) if p_end_s else p_start
            if sid not in manifest:
                errors.append(
                    f"{rel}:{lineno}: Unknown source ID '{sid}' (not in raw/sources.jsonl)."
                )
                continue
            row = manifest[sid]
            max_pages = int(row.get("pages", 1))
            empty_pages = set(row.get("empty_pages") or [])
            if p_start < 1 or p_end < p_start or p_end > max_pages:
                errors.append(
                    f"{rel}:{lineno}: Page out of range [{sid}, p. {p_start}"
                    + (f"-{p_end}" if p_end != p_start else "")
                    + f"] (source has 1..{max_pages} pages)."
                )
                continue
            pages = load_pages(row, page_cache)
            span_bodies = []
            for p in range(p_start, p_end + 1):
                body = pages.get(p, "")
                if p in empty_pages or not body.strip():
                    errors.append(
                        f"{rel}:{lineno}: Cited page [{sid}, p. {p}] has an empty text layer "
                        "(check visual page or page offset)."
                    )
                else:
                    span_bodies.append(body)
            if span_bodies:
                valid_page_texts.append(normalize(" ".join(span_bodies)))

        # Verify verbatim quotes (>12 chars) on lines that cite at least one valid locator.
        if valid_page_texts and "[unconfirmed]" not in line.lower():
            quotes = [q1 or q2 for q1, q2 in QUOTE_RE.findall(line)]
            for q in quotes:
                # Allow '...' ellipsis inside quotes by checking each contiguous segment >= 12 chars.
                segments = [
                    normalize(seg)
                    for seg in re.split(r"\.\.\.|…|\[[^\]]*\]", q)
                    if len(normalize(seg)) >= 12
                ]
                if not segments:
                    continue
                checked_quotes += 1
                if not any(all(seg in page_norm for seg in segments) for page_norm in valid_page_texts):
                    preview = q[:70] + ("..." if len(q) > 70 else "")
                    errors.append(
                        f'{rel}:{lineno}: Verbatim quote not found on cited page(s): "{preview}"'
                    )

    return checked_locators, checked_quotes, errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "paths",
        nargs="*",
        help="Files or folders to verify (default: kb/, deliverables/, plus config/project.json synthesis_docs)",
    )
    parser.add_argument("--json", action="store_true", help="Output structured JSON")
    args = parser.parse_args()

    manifest = load_manifest()
    page_cache = {}
    total_files = 0
    total_locators = 0
    total_quotes = 0
    all_errors = []

    for md_file in iter_markdown_files(args.paths):
        total_files += 1
        locs, quotes, errs = verify_file(md_file, manifest, page_cache)
        total_locators += locs
        total_quotes += quotes
        all_errors.extend(errs)

    result = {
        "ok": len(all_errors) == 0,
        "files_scanned": total_files,
        "locators_checked": total_locators,
        "quotes_checked": total_quotes,
        "error_count": len(all_errors),
        "errors": all_errors,
    }
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        if all_errors:
            for e in all_errors:
                print(f"ERROR: {e}", file=sys.stderr)
            print(
                f"FAILED: {len(all_errors)} error(s) across {total_files} files "
                f"({total_locators} locators, {total_quotes} quotes checked).",
                file=sys.stderr,
            )
        else:
            print(
                f"OK: {total_files} files verified ({total_locators} locators, "
                f"{total_quotes} quotes checked, 0 errors)."
            )
    return 0 if not all_errors else 1


if __name__ == "__main__":
    sys.exit(main())
