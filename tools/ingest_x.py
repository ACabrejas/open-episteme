"""Archive public X threads or exported bookmarks. stdout is a queue of outbound URLs."""
import argparse
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

from archive import fetch, lookup, register, url_key

STATUS = re.compile(r"https?://(?:(?:www|mobile|m)\.)?(?:x|twitter)\.com/"
                    r"(\w+|i/web)/status(?:es)?/(\d+)(?:[/?#]|$)", re.I)
LINK = re.compile(r'https?://[^\s<>"\]]+')
INTERNAL = ("x.com", "twitter.com", "twimg.com")


def items(obj):
    """Support URL arrays, harvested objects and common bookmark export wrappers."""
    if isinstance(obj, list):
        for item in obj:
            yield from items(item)
    elif isinstance(obj, str):
        yield {"url": obj}
    elif isinstance(obj, dict):
        for key in ("bookmarks", "tweets", "data", "bookmark", "tweet"):
            if isinstance(obj.get(key), (list, dict)):
                yield from items(obj[key])
                return
        yield obj
    else:
        raise ValueError("Invalid bookmark entry")


def origin(item):
    link = item.get("url") or item.get("tweetURL") or item.get("tweet_url")
    if not link:
        tid = item.get("id_str") or item.get("tweetId") or item.get("id")
        link = f"https://x.com/i/status/{tid}"
    match = STATUS.match(str(link).strip())
    if not match:
        raise ValueError("Expected an X/Twitter status URL or exported tweet ID")
    user, tid = match.groups()
    return user.split("/")[0].lower(), tid


def posts(obj):
    main = obj.get("status") or obj.get("tweet") or obj
    if not isinstance(main, dict):
        raise ValueError("Missing post")
    group = obj.get("thread") or []
    if not isinstance(group, list):
        group = []
    unique = {}
    for post in [*group, main]:
        if isinstance(post, dict) and (post.get("text") or post.get("full_text") or post.get("article")):
            key = post.get("id") or post.get("tweetID") or post.get("url")
            unique[str(key)] = post
    if not unique:
        raise ValueError("No accessible post text")
    return list(unique.values())


def retrieve(item, user, tid, offline):
    if not offline:
        for api in (f"https://api.fxtwitter.com/2/thread/{tid}",
                    f"https://api.fxtwitter.com/{user}/status/{tid}",
                    f"https://api.vxtwitter.com/{user}/status/{tid}"):
            try:
                data, _ = fetch(api, timeout=15)
                obj = json.loads(data)
                if not isinstance(obj, dict) or obj.get("code", 200) != 200:
                    raise ValueError("Service could not return a public post")
                return data, posts(obj), api
            except Exception as error:
                print(f"{api}: {error}", file=sys.stderr)
    return json.dumps(item, sort_keys=True, ensure_ascii=False).encode(), posts(item), "export"


def timestamp(post):
    value = post.get("created_at") or post.get("date") or post.get("timestamp")
    value = value or post.get("created_timestamp") or post.get("date_epoch")
    if not value:
        return None
    if isinstance(value, (float, int)) or str(value).isdigit():
        dt = datetime.fromtimestamp(int(value), tz=timezone.utc)
    else:
        try:
            dt = datetime.fromisoformat(value)
        except ValueError:
            dt = parsedate_to_datetime(value)
    return dt.isoformat()


def render(post, fallback):
    user = post.get("author") or post.get("user") or {}
    if isinstance(user, str):
        user = {"screen_name": user}
    handle = user.get("screen_name") or user.get("username") or post.get("user_screen_name")
    name = user.get("name") or post.get("user_name") or ""
    if handle:
        name = f"{name} @{handle.lstrip('@')}".strip()
    name = name or fallback
    text = post.get("full_text") or post.get("text") or ""
    article = post.get("article") or {}
    if isinstance(article, dict) and article:
        blocks = (article.get("content") or {}).get("blocks", []) if isinstance(article.get("content"), dict) else []
        text += "\n\n" + (article.get("title") or "") + "\n\n" + (
            article.get("plain_text") or article.get("text") or "\n".join(b.get("text", "") for b in blocks))
    entities = (post.get("entities") or {}).get("urls", [])
    facets = (post.get("raw_text") or {}).get("facets", [])
    links = []
    for entity in [*entities, *facets, *(post.get("urls") or [])]:
        if isinstance(entity, str):
            links.append(entity)
        elif entity.get("type", "url") == "url":
            long = entity.get("expanded_url") or entity.get("replacement") or entity.get("url")
            short = entity.get("original") or entity.get("url")
            if long:
                links.append(long)
                if short and short != long:
                    text = text.replace(short, long)
    for field in ("external", "card", "embed_card"):
        obj = post.get(field)
        if isinstance(obj, dict) and obj.get("url"):
            links.append(obj["url"])
    out = []
    for link in links + [s.rstrip(".,;:!?)") for s in LINK.findall(text)]:
        try:
            link = url_key(link)
        except ValueError:
            continue
        host = urlsplit(link).hostname
        if not any(host == domain or host.endswith("." + domain) for domain in INTERNAL):
            out.append(link)
    return name, timestamp(post), text.strip(), list(dict.fromkeys(out))


def ingest(item, offline):
    user, tid = origin(item)
    url = f"https://x.com/{user}/status/{tid}"
    if row := lookup(url):
        return row, False
    data, thread, api = retrieve(item, user, tid, offline)
    outbound, pages = {}, []
    author = published = None
    for n, post in enumerate(thread, 1):
        name, stamp, body, links = render(post, f"@{user}" if user != "i" else "Unknown")
        pid = str(post.get("id") or post.get("tweetID") or tid)
        if pid == tid or not author:
            author, published = name, stamp
        source = post.get("url") or post.get("tweetURL") or f"https://x.com/{user}/status/{pid}"
        pages.append(f"<!-- PAGE {n} -->\n[Page {n}]\n\n## {name} | {stamp or 'Undated'}\n\n{source}\n\n{body}")
        if links:
            pages.append("Outbound links\n\n" + "\n".join("- " + s for s in links))
            outbound.update(dict.fromkeys(links))
    title = f"X | {author} | {tid}"
    if "/2/thread/" not in api:
        print(f"{tid}: single post/export fallback, thread coverage unverified", file=sys.stderr)
    return register("x", data, "\n\n".join(["# " + title] + pages), title=title,
                    author=author, url=url, pub_date=published[:10] if published else None,
                    endpoint=api, pages=len(thread), outbound=list(outbound))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source", help="Status URL or bookmarks JSON file")
    cli.add_argument("--offline", action="store_true", help="Use exported text only")
    args = cli.parse_args()
    source = args.source if STATUS.match(args.source) else json.loads(
        Path(args.source).read_text(encoding="utf-8-sig"))
    emitted = set()
    failed = False
    for n, item in enumerate(items(source), 1):
        try:
            row, created = ingest(item, args.offline)
            print(row["id"], "archived" if created else "duplicate", row["url"], file=sys.stderr)
            for url in row.get("outbound", []):
                if url not in emitted:
                    print(url)
                    emitted.add(url)
        except Exception as error:
            failed = True
            print(f"Bookmark {n} failed: {error}", file=sys.stderr)
    return int(failed)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError) as error:
        sys.exit(f"Import failed: {error}")
