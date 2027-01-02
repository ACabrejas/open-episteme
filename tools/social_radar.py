#!/usr/bin/env python3
"""Read-only X discovery, thread expansion, and snowball triage."""
from __future__ import annotations

import argparse
from calendar import monthrange
from collections import Counter
from datetime import date, datetime, timedelta, timezone
import html
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import NamedTemporaryFile
from typing import Any

from news_backquery import (
    canonicalize_url, date_slices, extract_domain, load_archived_urls,
    parse_x_date, positive_int, temporal_stats, x_search_args,
)

ROOT = Path(__file__).resolve().parents[1]
OUT_NAMES = {"hop1": "hop1", "expand": "expand", "snowball": "hop2"}
X_HOSTS = ("x.com", "twitter.com", "t.co", "twimg.com")
URL_RE = re.compile(r'https?://[^\s<>"\x60]+', re.IGNORECASE)
ID_RE = re.compile(r"/status(?:es)?/(\d+)(?:[/?#]|$)")
ARTICLE_RE = re.compile(r"/(?:i/)?article/\d+(?:[/?#]|$)")
METRIC_KEYS = {
    "likes": ("likes", "favorite_count", "favoriteCount", "like_count", "likeCount"),
    "retweets": ("retweets", "rts", "retweet_count", "retweetCount"),
    "replies": ("replies", "reply_count", "replyCount"),
    "views": ("views", "view_count", "viewCount", "impression_count", "impressionCount"),
}


def is_x(url: str) -> bool:
    host = extract_domain(url)
    return any(host == domain or host.endswith("." + domain) for domain in X_HOSTS)


def url_key(value: Any) -> str | None:
    if isinstance(value, str):
        try:
            return canonicalize_url(value)
        except ValueError:
            pass
    return None


def tweet_id(value: Any) -> str | None:
    if isinstance(value, (str, int)) and not isinstance(value, bool):
        value = str(value).strip()
        if re.fullmatch(r"[0-9]+", value):
            return value
        match = ID_RE.search(value) if is_x(value) else None
        if match:
            return match.group(1)
    return None


def text_urls(text: str):
    for match in URL_RE.finditer(html.unescape(text)):
        url = match.group().rstrip(".,;:!?]}")
        while url.endswith(")") and url.count(")") > url.count("("):
            url = url[:-1]
        yield url


def candidate_urls(node: Any):
    """Read tweet URL fields, including nested entities and quoted tweets."""
    if isinstance(node, dict):
        for key in ("expanded_url", "expandedUrl", "unwound_url", "unwoundUrl", "url",
                    "article_url", "articleUrl"):
            if isinstance(node.get(key), str):
                yield node[key]
        for key in ("full_text", "fullText", "text", "article_text", "articleText", "markdown"):
            if isinstance(node.get(key), str):
                yield from text_urls(node[key])
        for key in ("entities", "urls", "quoted_tweet", "quotedTweet", "article", "note_tweet", "noteTweet"):
            yield from candidate_urls(node.get(key))
    elif isinstance(node, list):
        for item in node:
            yield from candidate_urls(item)
    elif isinstance(node, str):
        yield node


def tweet_nodes(payload: Any):
    if isinstance(payload, list):
        for value in payload:
            yield from tweet_nodes(value)
    elif isinstance(payload, dict):
        if any(key in payload for key in ("id", "id_str", "rest_id", "tweet_id", "tweetId", "url")):
            yield payload
        for key in ("data", "tweets", "results", "tweet", "root", "thread", "replies", "conversation"):
            value = payload.get(key)
            if isinstance(value, (dict, list)):
                yield from tweet_nodes(value)


def metric(tweet: dict, aliases: tuple[str, ...]) -> int:
    for source in (tweet, tweet.get("metrics"), tweet.get("public_metrics"), tweet.get("publicMetrics")):
        if not isinstance(source, dict):
            continue
        for alias in aliases:
            value = source.get(alias)
            if isinstance(value, dict):
                value = value.get("count")
            try:
                return max(0, int(value))
            except (TypeError, ValueError, OverflowError):
                continue
    return 0


def parse_tweets(payload: Any, archive: dict, archived_ids: dict, start: date, end: date):
    for node in tweet_nodes(payload):
        tid = next((tid for key in ("id_str", "id", "rest_id", "tweet_id", "tweetId", "url")
                    if (tid := tweet_id(node.get(key)))), None)
        if not tid:
            continue
        author = node.get("author") or node.get("user") or node.get("username") or ""
        if isinstance(author, dict):
            author = next((author[key] for key in ("screenName", "screen_name", "username", "handle", "name")
                           if isinstance(author.get(key), str)), "")
        author = author.lstrip("@") if isinstance(author, str) else ""
        handle = author if re.fullmatch(r"[a-zA-Z0-9_]{1,15}", author) else "i/web"
        original_url = url_key(node.get("url"))
        url = original_url if tweet_id(original_url) == tid else f"https://x.com/{handle}/status/{tid}"
        text = next((node[key] for key in ("full_text", "fullText", "text")
                     if isinstance(node.get(key), str) and node[key]), "")
        created = next((node[key] for key in ("createdAtISO", "created_at", "createdAt", "time", "date")
                        if isinstance(node.get(key), str) and node[key]), None)
        day = parse_x_date(created, start, end)
        urls = list(dict.fromkeys(url for value in candidate_urls(node) if (url := url_key(value))))
        article = any(node.get(key) for key in (
            "article", "article_title", "articleTitle", "article_text", "articleText",
            "article_url", "articleUrl", "is_article", "isArticle",
        )) or any(is_x(url) and ARTICLE_RE.search(url) for url in urls)
        src = archived_ids.get(tid) or archive.get(url)
        yield {
            "id": tid, "url": url, "author": author, "text": text,
            "created_at": created, "date": day.isoformat() if day else None,
            **{name: metric(node, keys) for name, keys in METRIC_KEYS.items()},
            "outbound_urls": [link_record(url, archive) for url in urls if not is_x(url)],
            "already_archived": bool(src), "archived_src_id": src, "has_article": bool(article),
        }


def link_record(url: str, archive: dict) -> dict:
    src = archive.get(url)
    return {"url": url, "already_archived": bool(src), "archived_src_id": src}


def three_month_windows(start: date, stop: date):
    """Yield up to three calendar months at a time, with an exclusive stop."""
    while start < stop:
        year, month = divmod(start.year * 12 + start.month - 1 + 3, 12)
        month += 1
        boundary = date(year, month, min(start.day, monthrange(year, month)[1]))
        end = min(boundary, stop)
        yield start, end - timedelta(days=1)
        start = end


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def read_lines(path: Path) -> list[str]:
    return [line for raw in path.read_text(encoding="utf-8-sig").splitlines()
            if (line := raw.strip()) and not line.startswith("#")]


def read_ids(path: Path) -> list[str]:
    contents = path.read_text(encoding="utf-8-sig").strip()
    if path.suffix.lower() == ".json" or contents.startswith(("[", "{", '"')):
        contents = json.loads(contents)

        def values(data):
            if isinstance(data, dict):
                for key in ("id", "id_str", "url", "tweet_id", "tweetId", "ids", "items", "tweets", "data"):
                    yield from values(data.get(key))
            elif isinstance(data, list):
                for item in data:
                    yield from values(item)
            elif data is not None:
                yield data

        ids = list(values(contents))
    else:
        ids = [line for raw in contents.splitlines() if (line := raw.strip()) and not line.startswith("#")]

    result = list(dict.fromkeys(tid for value in ids if (tid := tweet_id(value))))
    if not result:
        raise ValueError("the IDs file contains no tweet IDs or status URLs")
    return result


def selection(value: str | None) -> list[str]:
    return [word.strip() for word in (value or "").split(",") if word.strip()]


def weekly_windows(start: date, end: date, days: int, week_range: str | None):
    windows = list(date_slices(start, end, days))
    if not week_range:
        return windows
    left, right = week_range.split(":", 1)
    if left.isdecimal() and right.isdecimal():
        lo, hi = int(left), int(right)
        if not 1 <= lo <= hi <= len(windows):
            raise ValueError("week range must select existing one-based slices")
        return windows[lo - 1:hi]

    def week_date(value, weekday):
        return date.fromisoformat(f"{value}-{weekday}" if re.fullmatch(r"\d{4}-W\d{2}", value) else value)

    lo, hi = week_date(left, 1), week_date(right, 7)
    if lo > hi:
        raise ValueError("week range is reversed")
    return [(max(a, lo), min(b, hi)) for a, b in windows if a <= hi and b >= lo]


def search_plan(args, config: dict, start: date, stop: date, days: int) -> list[dict]:
    jobs = []

    def add(group, options, start, end):
        options = {**options, "max_results": args.max_per_query or options.get("max_results", 20)}
        jobs.append({"group": group, "from": start.isoformat(), "to": end.isoformat(),
                     "argv": x_search_args(options, start, end)})

    if args.mode == "hop1":
        selected = set(selection(args.only_clusters))
        clusters = config.get("x_clusters", config.get("clusters", []))
        authors = config.get("author_groups", [])
        enabled_ids = {row["id"] for row in [*clusters, *authors] if row.get("enabled", True)}
        if not selected <= enabled_ids:
            raise ValueError("only-clusters includes an unknown or disabled group")
        windows = weekly_windows(start, stop - timedelta(days=1), days, args.week_range)
        for group in clusters:
            if not group.get("enabled", True) or (selected and group["id"] not in selected):
                continue
            for left, right in windows:
                for query in group.get("queries", []):
                    options = {"query": query} if isinstance(query, str) else query
                    if options.get("enabled", True):
                        add(group["id"], {**group, **options}, left, right)
        for group in authors:
            if not group.get("enabled", True) or (selected and group["id"] not in selected):
                continue
            handles = group.get("from_users") or group.get("handles")
            if not handles:
                raise ValueError("an enabled author group requires handles")
            for left, right in three_month_windows(start, stop):
                add(group["id"], {"type": "top", "exclude": ["retweets"], **group,
                                  "from_users": handles}, left, right)
    else:
        handles = selection(args.handles)
        queries = read_lines(Path(args.queries_file)) if args.queries_file else []
        if not handles and not queries:
            handles = config.get("seed_handles", [])
        if not handles and not queries:
            raise ValueError("snowball requires handles, query terms, or configured seed_handles")
        floor = args.min_likes if args.min_likes is not None else config.get("engagement_floors", {}).get("snowball", 50)
        options = {"type": "top", "min_likes": floor, "exclude": ["retweets", "replies"]}
        for left, right in date_slices(start, stop - timedelta(days=1), days):
            for handle in dict.fromkeys(handles):
                add("author:" + handle.lstrip("@"), {**options, "from_users": [handle]}, left, right)
            for index, query in enumerate(dict.fromkeys(queries), 1):
                add(f"term:{index}", {**options, "query": query}, left, right)
    return jobs


def command(root: Path, argv: list[str]) -> list[str]:
    return [sys.executable, str(root / "tools/search_x.py"), "--no-compact", *argv]


def run_x(root: Path, argv: list[str]) -> str:
    proc = subprocess.run(command(root, argv), cwd=root, capture_output=True, encoding="utf-8",
                          errors="replace", timeout=240, check=True)
    return proc.stdout


def merge_tweet(target: dict, incoming: dict) -> None:
    for field in METRIC_KEYS:
        target[field] = max(target[field], incoming[field])
    for field in ("author", "created_at", "date"):
        if not target[field]:
            target[field] = incoming[field]
    if len(incoming["text"]) > len(target["text"]):
        target["text"] = incoming["text"]
    target["has_article"] |= incoming["has_article"]
    known = {link["url"] for link in target["outbound_urls"]}
    target["outbound_urls"].extend(link for link in incoming["outbound_urls"] if link["url"] not in known)


def run_jobs(root, jobs, args, start, stop, days):
    archive = load_archived_urls(root)
    archived_ids = {tid: sid for url, sid in archive.items() if (tid := tweet_id(url))}
    items = {}
    articles = {}
    errors = []
    groups = {job["group"]: {"returned": 0, "ids": set()} for job in jobs}
    seen_ids, seen_urls = set(), set(archive)
    if args.mode == "snowball" and args.seen_json:
        for item in read_json(Path(args.seen_json)).get("items", []):
            if not isinstance(item, dict):
                continue
            if tid := tweet_id(item.get("id")) or tweet_id(item.get("url")):
                seen_ids.add(tid)
            for link in item.get("outbound_urls") or []:
                if url := url_key(link.get("url") if isinstance(link, dict) else link):
                    seen_urls.add(url)

    for job in jobs:
        group, argv = job["group"], job["argv"]
        cursor_seen = set()
        page_args = argv
        pages_fetched = 0
        max_pages = getattr(args, "max_pages", 2) or 2
        while True:
            try:
                payload = json.loads(run_x(root, page_args))
            except (OSError, ValueError, subprocess.SubprocessError) as exc:
                errors.append({"command": argv[0], "group": group, "error": type(exc).__name__})
                break
            pages_fetched += 1
            bounds = (date.fromisoformat(job["from"]), date.fromisoformat(job["to"])) if "from" in job else (start, stop)
            for tweet in parse_tweets(payload, archive, archived_ids, *bounds):
                if args.mode != "expand" and tweet["date"] and not job["from"] <= tweet["date"] <= job["to"]:
                    continue
                tid = tweet["id"]
                groups[group]["returned"] += 1
                groups[group]["ids"].add(tid)
                if tid not in items:
                    items[tid] = {**tweet, "found_by": []}
                else:
                    merge_tweet(items[tid], tweet)
                if group not in items[tid]["found_by"]:
                    items[tid]["found_by"].append(group)
            paging = payload.get("pagination") if isinstance(payload, dict) else None
            cursor = (paging.get("nextCursor") or paging.get("next_cursor")) if isinstance(paging, dict) else None
            if args.mode != "expand" or pages_fetched >= max_pages or not isinstance(cursor, str) or not cursor or cursor in cursor_seen:
                break
            cursor_seen.add(cursor)
            page_args = [*argv, "--cursor", cursor]

    if args.mode == "expand" and args.fetch_articles:
        for tid, item in items.items():
            if not item["has_article"]:
                continue
            try:
                articles[tid] = run_x(root, ["article", tid, "--markdown"]).strip()
            except (OSError, subprocess.SubprocessError) as exc:
                errors.append({"command": "article", "group": tid, "error": type(exc).__name__})
                continue
            links = {link["url"]: link for link in item["outbound_urls"]}
            for value in text_urls(articles[tid]):
                if (url := url_key(value)) and not is_x(url):
                    links[url] = link_record(url, archive)
            item["outbound_urls"] = list(links.values())

    emitted = []
    for item in items.values():
        if args.mode == "snowball":
            if item["already_archived"] or item["id"] in seen_ids:
                continue
            links = item["outbound_urls"]
            new_links = [link for link in links if link["url"] not in seen_urls]
            if links and not new_links:
                continue
            item["outbound_urls"] = new_links
            seen_urls.update(link["url"] for link in new_links)
        emitted.append(item)

    dated_items = [{"date": date.fromisoformat(row["date"]) if row["date"] else None} for row in emitted]
    if args.mode == "expand":
        stats = {"crowding_warning": False}
    else:
        stats = temporal_stats(dated_items, start, stop - timedelta(days=1), days)
    per_week = Counter(row["date"].strftime("%G-W%V") for row in dated_items if row["date"])
    eligible_ids = {item["id"] for item in emitted}
    stats.update(
        total_inspected=len(items), emitted_total=len(emitted),
        per_cluster={group: {"returned": record["returned"], "unique": len(record["ids"]),
                             "emitted": len(record["ids"] & eligible_ids)}
                     for group, record in groups.items()},
        per_week=dict(sorted(per_week.items())),
    )
    if args.mode == "snowball":
        stats.update(net_new=len(emitted), novelty_yield=len(emitted) / len(items) if items else 0.0)
    return {"mode": args.mode, "meta": {"stats": stats, "errors": errors},
            "items": emitted, "articles": articles}


def render_digest(result: dict) -> str:
    stats = result["meta"]["stats"]
    lines = [f"# X social radar ({result['mode']})", "",
             f"{stats['total_inspected']} unique tweets inspected. {stats['emitted_total']} included."]
    if "novelty_yield" in stats:
        lines.append(f"- **Hop 2 Novelty Yield** {stats['net_new']}/{stats['total_inspected']} ({stats['novelty_yield']:.1%})")
    if "tail_20pct_share" in stats:
        lines.append(f"- **Final 20% share** {stats['tail_20pct_share']:.1%}")
    if stats["crowding_warning"]:
        lines.append("- **[CROWDING WARNING]** More than half of dated results are in the final 20% of the window. Try --slice-days 7 or 14.")
    if stats["per_week"]:
        lines.append("- **Weekly yield** " + ", ".join(f"{key} ({value})" for key, value in stats["per_week"].items()))
    if stats["per_cluster"]:
        lines.append("- **Group yield (included / unique)** " + ", ".join(
            f"{group} ({counts['emitted']}/{counts['unique']})" for group, counts in stats["per_cluster"].items()))
    for err in result["meta"]["errors"]:
        lines.append(f"- **Warning** {err['command']} for {err['group']} failed ({err['error']}).")
    for item in result["items"]:
        archived = f" [ARCHIVED {item['archived_src_id']}]" if item["already_archived"] else ""
        author = "@" + item["author"] if item["author"] else item["id"]
        lines.extend(["", f"## {author} ? {item['date'] or 'date unknown'}{archived}",
                      item["url"],
                      f"{item['likes']} likes ? {item['retweets']} reposts ? {item['replies']} replies ? {item['views']} views"])
        text = item["text"] if result["mode"] == "expand" else " ".join(item["text"].split())
        if text:
            lines.extend(["", *("> " + line for line in text.splitlines())])
        for link in item["outbound_urls"]:
            src = f" [ARCHIVED {link['archived_src_id']}]" if link["already_archived"] else ""
            lines.append(f"- {link['url']}{src}")
        if article := result["articles"].get(item["id"]):
            lines.extend(["", article])
    return "\n".join(lines) + "\n"


def output_paths(root: Path, out: str | None, mode: str) -> tuple[Path, Path]:
    path = root / (out or f".local/social-radar-x-{OUT_NAMES[mode]}.md")
    paths = (path, path.with_suffix(".json"))
    resolved_paths = [target.resolve() for target in paths]
    if len(set(resolved_paths)) != 2 or any(
        part.casefold() in {"raw", "kb"}
        for target in (*paths, *resolved_paths) for part in target.parts
    ):
        raise ValueError("outputs must be distinct and outside the archive and knowledge base")
    return paths


def atomic_write(path: Path, value: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as handle:
        temp = Path(handle.name)
        try:
            handle.write(value)
        except BaseException:
            handle.close()
            temp.unlink(missing_ok=True)
            raise
    try:
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", required=True, choices=tuple(OUT_NAMES))
    parser.add_argument("--config", type=Path)
    parser.add_argument("--from", dest="from_date", type=date.fromisoformat)
    parser.add_argument("--to", dest="to_date", type=date.fromisoformat, help="Exclusive end date (YYYY-MM-DD).")
    parser.add_argument("--slice-days", type=positive_int)
    parser.add_argument("--only-clusters", help="Comma-separated cluster or author-group IDs.")
    parser.add_argument("--week-range", help="START:END for weekly searches, as slice numbers, dates, or ISO weeks.")
    parser.add_argument("--max-per-query", type=positive_int)
    parser.add_argument("--ids-file", type=Path)
    parser.add_argument("--fetch-articles", action="store_true")
    parser.add_argument("--max-pages", type=positive_int, default=2, help="Max reply pages per expanded tweet (default 2).")
    parser.add_argument("--handles")
    parser.add_argument("--queries-file", type=Path)
    parser.add_argument("--min-likes", type=int)
    parser.add_argument("--seen-json", type=Path)
    parser.add_argument("--out")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    root = ROOT.resolve()
    try:
        today = datetime.now(timezone.utc).date()
        if args.mode == "expand":
            if args.ids_file is None:
                parser.error("--mode expand requires --ids-file")
            start, stop, days = today - timedelta(days=90), today, 7
            jobs = [{"group": tid, "argv": ["tweet", tid, "--json"]} for tid in read_ids(args.ids_file)]
        else:
            config_path = args.config or (root / "config/social_radar.json")
            config = read_json(config_path) if args.config or config_path.exists() else {}
            if args.mode == "hop1" and not config:
                raise ValueError("hop1 requires a social radar configuration")
            stop = args.to_date or (date.fromisoformat(config["to"]) if config.get("to") else today + timedelta(days=1))
            start = args.from_date or (date.fromisoformat(config["from"]) if config.get("from") else
                                      stop - timedelta(days=positive_int(config.get("x_lookback_days", 90))))
            if not start < stop:
                raise ValueError("--from must precede the exclusive --to date")
            if args.min_likes is not None and args.min_likes < 0:
                raise ValueError("--min-likes must be nonnegative")
            days = args.slice_days or positive_int(config.get("slice_days", 7))
            jobs = search_plan(args, config, start, stop, days)

        if args.dry_run:
            commands = [{**job, "argv": command(root, job["argv"])} for job in jobs]
            if args.json:
                print(json.dumps({"mode": args.mode, "dry_run": True, "commands": commands,
                                  "fetch_articles": args.fetch_articles}, indent=2))
            else:
                print(f"Dry run ({args.mode}) ? {len(commands)} X commands")
                for job in commands:
                    print(f"{job['group']} {json.dumps(job['argv'])}")
                if args.fetch_articles:
                    print("Article calls are conditional on the returned tweets.")
            return 0

        out_md, out_json = output_paths(root, args.out, args.mode)
        result = run_jobs(root, jobs, args, start, stop, days)
        if args.mode != "expand":
            result["meta"].update({"from": start.isoformat(), "to_exclusive": stop.isoformat()})
        payload = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
        atomic_write(out_md, render_digest(result))
        atomic_write(out_json, payload)
        if args.json:
            print(json.dumps(result, indent=2))
        else:
            print(f"Wrote {out_md} and {out_json}")
            if result["meta"]["errors"]:
                print(f"{len(result['meta']['errors'])} X command(s) failed. See the digest for details.", file=sys.stderr)
        return int(bool(result["meta"]["errors"]) and not result["items"])
    except (OSError, ValueError, TypeError, KeyError) as exc:
        # Child failures and malformed inputs must never echo credentials or raw payloads.
        parser.error(f"social radar input or output error ({type(exc).__name__})")


if __name__ == "__main__":
    raise SystemExit(main())
