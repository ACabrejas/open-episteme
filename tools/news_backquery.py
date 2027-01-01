#!/usr/bin/env python3
"""Stateless, on-demand multilingual news & feed back-query CLI.

Discovery-only tool: queries configured RSS/Atom feeds, Google News RSS (tagged
`radar_only` with `url: null` to avoid EU consent-wall redirects), Hacker News
Algolia API, OpenAlex Works API, and optional sequential X search via
`tools/search_x.py`. Outputs a compact, deduplicated triage digest under
`.local/` (never writing to `raw/` or `kb/`).
"""
from __future__ import annotations

import argparse
from collections import defaultdict, deque
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta, timezone
from difflib import SequenceMatcher
from email.utils import parsedate_to_datetime
import html
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from typing import Any
from urllib.parse import parse_qsl, urlencode, urldefrag, urljoin, urlsplit, urlunsplit
import xml.etree.ElementTree as ET

import httpx

ROOT = Path(__file__).resolve().parents[1]
VALID_ADAPTERS = ("rss", "gnews", "hn", "openalex", "x")
USER_AGENT = "OpenEpisteme-NewsBackquery/1.0 (+https://github.com/ACabrejas/open-episteme)"
HTTP_TIMEOUT = 15.0
STALE_FEED_DAYS = 180
FUZZY_TITLE_THRESHOLD = 0.86
FUZZY_DAY_WINDOW = 3

TRACKING_PARAMS = {
    "fbclid", "gclid", "mc_cid", "mc_eid", "ref", "ref_src", "source",
    "si", "s", "oc", "ved", "usg", "utm_source", "utm_medium",
    "utm_campaign", "utm_term", "utm_content", "utm_id",
}

COMMON_FEED_PATHS = (
    "/feed",
    "/feed/",
    "/rss.xml",
    "/atom.xml",
    "/feed.xml",
    "/rss",
    "/index.xml",
    "/blog/rss.xml",
    "/blog/feed",
)

HTML_TAG_RE = re.compile(r"<[^>]+>")
WS_RE = re.compile(r"\s+")
NON_ALNUM_RE = re.compile(r"[^\w\s]", re.UNICODE)
ALT_LINK_RE = re.compile(
    r"<link\b[^>]*>",
    re.IGNORECASE,
)
ATTR_RE = re.compile(
    r"""([a-zA-Z_:][-a-zA-Z0-9_:.]*)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'=<>`]+))""",
    re.IGNORECASE,
)
MONTH_DAY_RE = re.compile(
    r"^(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+(\d{1,2})(?:\s+\d{1,2}:\d{2})?$",
    re.IGNORECASE,
)
MONTH_NUM = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}


def _archive_url_key(value: str) -> str:
    """Matches tools/archive.py url_key() semantics without hard import failure."""
    parts = urlsplit(urldefrag(value.strip())[0])
    if parts.scheme not in ("https", "http") or not parts.hostname or parts.username is not None:
        return value.strip()
    return parts._replace(netloc=parts.netloc.lower(), path=parts.path or "/").geturl()


def canonicalize_url(url: str | None) -> str | None:
    if not url or not isinstance(url, str):
        return None
    raw = url.strip()
    if not raw:
        return None
    parts = urlsplit(urldefrag(raw)[0])
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return None
    scheme = parts.scheme.lower()
    host = parts.hostname.lower()
    if host.startswith("www."):
        host = host[4:]
    port = parts.port
    netloc = f"{host}:{port}" if port and not ((scheme == "http" and port == 80) or (scheme == "https" and port == 443)) else host
    path = parts.path or "/"
    if path != "/" and path.endswith("/"):
        path = path.rstrip("/")
    kept_q = [
        (k, v)
        for k, v in parse_qsl(parts.query, keep_blank_values=False)
        if k.lower() not in TRACKING_PARAMS and not k.lower().startswith("utm_")
    ]
    query = urlencode(sorted(kept_q))
    return urlunsplit((scheme, netloc, path, query, ""))


def extract_domain(url: str | None) -> str:
    if not url:
        return ""
    try:
        host = (urlsplit(url).hostname or "").lower()
        return host[4:] if host.startswith("www.") else host
    except Exception:
        return ""


def clean_snippet(text: str | None, max_len: int = 240) -> str:
    if not text:
        return ""
    unescaped = html.unescape(text)
    stripped = HTML_TAG_RE.sub(" ", unescaped)
    compact = WS_RE.sub(" ", stripped).strip()
    if len(compact) <= max_len:
        return compact
    return compact[: max_len - 1].rstrip() + "…"


def normalize_title(title: str) -> str:
    text = html.unescape(title or "").lower()
    text = NON_ALNUM_RE.sub(" ", text)
    return WS_RE.sub(" ", text).strip()


def parse_iso_date(value: str | None) -> date | None:
    if not value:
        return None
    s = value.strip()
    if not s:
        return None
    # Fast path YYYY-MM-DD prefix
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})", s)
    if m:
        try:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            return None
    # RFC 2822 / RSS pubDate
    try:
        dt = parsedate_to_datetime(s)
        if dt.tzinfo is not None:
            dt = dt.astimezone(timezone.utc)
        return dt.date()
    except Exception:
        pass
    # General ISO 8601 fallback
    try:
        iso = s.replace("Z", "+00:00")
        dt = datetime.fromisoformat(iso)
        if dt.tzinfo is not None:
            dt = dt.astimezone(timezone.utc)
        return dt.date()
    except Exception:
        pass
    # Twitter-style "Mon Dec 23 17:03:00 +0000 2026"
    for fmt in ("%a %b %d %H:%M:%S %z %Y", "%b %d, %Y", "%d %b %Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def parse_x_date(value: str | None, from_d: date, to_d: date) -> date | None:
    """Parse twitter-cli date strings including compact 'Dec 23 17:03' without year."""
    direct = parse_iso_date(value)
    if direct is not None:
        return direct
    if not value:
        return None
    m = MONTH_DAY_RE.match(value.strip())
    if not m:
        return None
    month = MONTH_NUM[m.group(1).lower()]
    day = int(m.group(2))
    candidates: list[date] = []
    for yr in range(from_d.year, to_d.year + 1):
        try:
            cand = date(yr, month, day)
        except ValueError:
            continue
        if from_d <= cand <= to_d:
            candidates.append(cand)
    if candidates:
        return candidates[-1]
    # Try to_d.year and to_d.year - 1 as fallback for out-of-window reporting
    for yr in (to_d.year, to_d.year - 1):
        try:
            cand = date(yr, month, day)
            if cand <= to_d:
                return cand
        except ValueError:
            continue
    return None


def _local_name(tag: str) -> str:
    if "}" in tag:
        return tag.rsplit("}", 1)[1].lower()
    return tag.lower()


def _child_text(elem: ET.Element, *names: str) -> str:
    wanted = {n.lower() for n in names}
    for child in elem:
        if _local_name(child.tag) in wanted:
            text = "".join(child.itertext()).strip()
            if text:
                return text
    return ""


def _atom_link(entry: ET.Element) -> str:
    fallback = ""
    for child in entry:
        if _local_name(child.tag) == "link":
            href = (child.attrib.get("href") or "").strip()
            rel = (child.attrib.get("rel") or "alternate").strip().lower()
            if href:
                if rel == "alternate":
                    return href
                if not fallback:
                    fallback = href
            elif child.text and child.text.strip():
                fallback = child.text.strip()
    return fallback


def parse_feed_xml(xml_bytes: bytes) -> tuple[str, list[dict[str, Any]]]:
    """Parse RSS 2.0, Atom 1.0, or RDF/RSS 1.0 bytes into normalized raw entries."""
    head = xml_bytes[:4096].lstrip().lower()
    if head.startswith(b"<!doctype html") or head.startswith(b"<html"):
        raise ValueError("Received HTML page instead of RSS/Atom XML")
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError as exc:
        raise ValueError(f"Malformed XML: {exc}") from exc

    root_tag = _local_name(root.tag)
    entries: list[dict[str, Any]] = []

    if root_tag == "feed":
        feed_kind = "atom"
        for child in root:
            if _local_name(child.tag) != "entry":
                continue
            title = html.unescape(_child_text(child, "title"))
            link = _atom_link(child)
            pub = _child_text(child, "published", "updated", "date")
            summary = _child_text(child, "summary", "content")
            entries.append({
                "title": WS_RE.sub(" ", title).strip(),
                "link": link,
                "pub_raw": pub,
                "snippet": clean_snippet(summary),
                "source_name": "",
                "source_url": "",
            })
        return feed_kind, entries

    if root_tag in ("rss", "rdf"):
        feed_kind = "rss" if root_tag == "rss" else "rdf"
        items: list[ET.Element] = []
        for elem in root.iter():
            if _local_name(elem.tag) == "item":
                items.append(elem)
        for item in items:
            title = html.unescape(_child_text(item, "title"))
            link = _child_text(item, "link", "guid")
            pub = _child_text(item, "pubdate", "date", "published", "updated")
            desc = _child_text(item, "description", "encoded", "summary")
            src_name = ""
            src_url = ""
            for child in item:
                if _local_name(child.tag) == "source":
                    src_name = "".join(child.itertext()).strip()
                    src_url = (child.attrib.get("url") or "").strip()
                    break
            entries.append({
                "title": WS_RE.sub(" ", title).strip(),
                "link": link,
                "pub_raw": pub,
                "snippet": clean_snippet(desc),
                "source_name": src_name,
                "source_url": src_url,
            })
        return feed_kind, entries

    raise ValueError(f"Unsupported XML root element <{root_tag}> (expected rss, feed, or rdf)")


def _http_get(
    client: httpx.Client,
    url: str,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
) -> httpx.Response:
    req_headers = {"User-Agent": USER_AGENT, "Accept": "application/rss+xml, application/atom+xml, application/xml, application/json, text/xml, */*;q=0.8"}
    if headers:
        req_headers.update(headers)
    resp = client.get(url, params=params, headers=req_headers, follow_redirects=True, timeout=HTTP_TIMEOUT)
    resp.raise_for_status()
    return resp


def _is_consent_redirect(url: str) -> bool:
    host = extract_domain(url)
    return host.startswith("consent.google.") or host == "consent.yahoo.com"


# ---------- Feed Discovery & Live Validation ----------

def _parse_html_feed_links(html_text: str, base_url: str) -> list[str]:
    found: list[str] = []
    seen: set[str] = set()
    for m in ALT_LINK_RE.finditer(html_text):
        tag = m.group(0)
        attrs: dict[str, str] = {}
        for am in ATTR_RE.finditer(tag):
            key = am.group(1).lower()
            val = am.group(2) or am.group(3) or am.group(4) or ""
            attrs[key] = html.unescape(val).strip()
        rel = attrs.get("rel", "").lower().split()
        ltype = attrs.get("type", "").lower()
        href = attrs.get("href", "")
        if not href:
            continue
        if "alternate" in rel and any(k in ltype for k in ("rss+xml", "atom+xml", "application/xml", "text/xml")):
            resolved = urljoin(base_url, href)
            if resolved not in seen:
                seen.add(resolved)
                found.append(resolved)
    return found


def validate_single_feed(
    client: httpx.Client,
    feed: dict[str, Any],
    today_d: date | None = None,
) -> dict[str, Any]:
    today_d = today_d or datetime.now(timezone.utc).date()
    url = feed.get("url", "")
    result: dict[str, Any] = {
        "id": feed.get("id", ""),
        "name": feed.get("name", ""),
        "url": url,
        "http_status": None,
        "feed_kind": None,
        "item_count": 0,
        "latest_date": None,
        "status": "error",
        "error": None,
    }
    try:
        resp = _http_get(client, url)
        result["http_status"] = resp.status_code
        if _is_consent_redirect(str(resp.url)):
            result["error"] = f"Redirected to consent wall ({resp.url})"
            return result
        kind, entries = parse_feed_xml(resp.content)
        result["feed_kind"] = kind
        result["item_count"] = len(entries)
        dates = [d for d in (parse_iso_date(e.get("pub_raw")) for e in entries) if d is not None]
        if dates:
            latest = max(dates)
            result["latest_date"] = latest.isoformat()
            age = (today_d - latest).days
            result["status"] = "stale" if age > STALE_FEED_DAYS else "ok"
        elif entries:
            result["status"] = "ok"
        else:
            result["status"] = "stale"
            result["error"] = "Feed parsed but contains 0 items"
    except Exception as exc:
        result["error"] = str(exc)
    return result


def discover_feeds_for_url(client: httpx.Client, site_url: str) -> list[dict[str, Any]]:
    html_candidates: list[str] = []
    seen: set[str] = set()
    working: list[dict[str, Any]] = []
    try:
        resp = _http_get(client, site_url, headers={"Accept": "text/html,application/xhtml+xml,*/*;q=0.8"})
        if not _is_consent_redirect(str(resp.url)):
            # Check if the given URL is already a feed!
            try:
                kind, entries = parse_feed_xml(resp.content)
                if entries:
                    res = validate_single_feed(client, {"id": "probe", "name": site_url, "url": str(resp.url)})
                    if res["status"] in ("ok", "stale") and res["item_count"] > 0:
                        return [res]
            except ValueError:
                for link in _parse_html_feed_links(resp.text, str(resp.url)):
                    if link not in seen:
                        seen.add(link)
                        html_candidates.append(link)
    except Exception:
        pass

    for cand in html_candidates:
        res = validate_single_feed(client, {"id": "probe", "name": site_url, "url": cand})
        if res["status"] in ("ok", "stale") and res["item_count"] > 0:
            working.append(res)
            if len(working) >= 3:
                return working
    if working:
        return working

    parts = urlsplit(site_url)
    origin = f"{parts.scheme}://{parts.netloc}" if parts.scheme and parts.netloc else site_url.rstrip("/")
    for suffix in COMMON_FEED_PATHS:
        cand = origin + suffix
        if cand in seen:
            continue
        seen.add(cand)
        res = validate_single_feed(client, {"id": "probe", "name": site_url, "url": cand})
        if res["status"] in ("ok", "stale") and res["item_count"] > 0:
            working.append(res)
            break
    return working


# ---------- Adapters ----------

def fetch_rss_feed(client: httpx.Client, feed: dict[str, Any]) -> tuple[list[dict[str, Any]], list[str]]:
    items: list[dict[str, Any]] = []
    errors: list[str] = []
    url = feed["url"]
    fid = feed.get("id") or extract_domain(url)
    fname = feed.get("name") or fid
    try:
        resp = _http_get(client, url)
        if _is_consent_redirect(str(resp.url)):
            errors.append(f"rss:{fid}: redirected to consent wall")
            return items, errors
        _, raw_entries = parse_feed_xml(resp.content)
        kw_patterns = [
            re.compile(rf"(?<!\w){re.escape(str(k).strip())}(?!\w)", re.IGNORECASE)
            for k in (feed.get("keywords") or [])
            if str(k).strip()
        ]
        for e in raw_entries:
            canon = canonicalize_url(e.get("link"))
            if not canon:
                continue
            if kw_patterns:
                haystack = f"{e.get('title', '')} {e.get('snippet', '')}"
                if not any(pat.search(haystack) for pat in kw_patterns):
                    continue
            items.append({
                "date": parse_iso_date(e.get("pub_raw")),
                "title": e["title"],
                "url": canon,
                "url_mode": "direct",
                "publisher_name": fname,
                "publisher_domain": extract_domain(canon) or extract_domain(url),
                "search_hint": None,
                "snippet": e.get("snippet", ""),
                "adapter": "rss",
                **({"cadence": feed["cadence"]} if "cadence" in feed else {}),
                "source_key": f"rss:{fid}",
                "found_by": [f"rss:{fid}"],
                "category": feed.get("category", "general"),
                "lang": feed.get("lang", "en"),
                "tier_hint": feed.get("tier_hint", "T3_FAST_SIGNAL"),
                "score_hint": {},
            })
    except Exception as exc:
        errors.append(f"rss:{fid}: {exc}")
    return items, errors


def fetch_gnews_query(
    client: httpx.Client,
    qobj: dict[str, Any],
    from_d: date,
    to_d: date,
    default_locales: list[dict[str, str]],
) -> tuple[list[dict[str, Any]], list[str]]:
    items: list[dict[str, Any]] = []
    errors: list[str] = []
    qid = qobj.get("id") or "adhoc"
    query = qobj["query"]
    locale = qobj.get("gnews_locale") or (default_locales[0] if default_locales else {"hl": "en-US", "gl": "US", "ceid": "US:en"})
    # Google News `before:` is exclusive in practice; add +1 day so `to_d` is inclusive.
    before_s = (to_d + timedelta(days=1)).isoformat()
    full_q = f"{query} after:{from_d.isoformat()} before:{before_s}"
    params = {
        "q": full_q,
        "hl": locale["hl"],
        "gl": locale["gl"],
        "ceid": locale["ceid"],
    }
    try:
        try:
            resp = _http_get(client, "https://news.google.com/rss/search", params=params)
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 429:
                time.sleep(2.5)
                resp = _http_get(client, "https://news.google.com/rss/search", params=params)
            else:
                raise
        _, raw_entries = parse_feed_xml(resp.content)
        for e in raw_entries:
            pub_name = (e.get("source_name") or "").strip()
            pub_domain = extract_domain(e.get("source_url"))
            title = e["title"]
            # Google News titles typically end with " - Publisher Name"
            if pub_name and title.endswith(f" - {pub_name}"):
                title = title[: -(len(pub_name) + 3)].strip()
            elif not pub_name and " - " in title:
                parts = title.rsplit(" - ", 1)
                if 2 <= len(parts[1]) <= 60:
                    title, pub_name = parts[0].strip(), parts[1].strip()
            if not title:
                continue
            search_hint = f'"{title}"' + (f" site:{pub_domain}" if pub_domain else (f" {pub_name}" if pub_name else ""))
            items.append({
                "date": parse_iso_date(e.get("pub_raw")),
                "title": title,
                "url": None,  # Structural EU consent.google.com safeguard: NEVER expose redirect URL
                "url_mode": "radar_only",
                "publisher_name": pub_name or pub_domain or "Google News",
                "publisher_domain": pub_domain,
                "search_hint": search_hint,
                "snippet": "",
                "adapter": "gnews",
                "source_key": f"gnews:{pub_domain or qid}",
                "found_by": [f"gnews:{qid}"],
                "category": qobj.get("category", "general"),
                "lang": qobj.get("lang", locale["hl"].split("-")[0]),
                "tier_hint": "T3_FAST_SIGNAL",
                "score_hint": {"locale": locale["ceid"]},
            })
    except Exception as exc:
        errors.append(f"gnews:{qid}: {exc}")
    return items, errors


def fetch_hn_query(
    client: httpx.Client,
    qobj: dict[str, Any],
    from_d: date,
    to_d: date,
) -> tuple[list[dict[str, Any]], list[str]]:
    items: list[dict[str, Any]] = []
    errors: list[str] = []
    qid = qobj.get("id") or "adhoc"
    from_ts = int(datetime(from_d.year, from_d.month, from_d.day, 0, 0, 0, tzinfo=timezone.utc).timestamp())
    to_ts = int(datetime(to_d.year, to_d.month, to_d.day, 23, 59, 59, tzinfo=timezone.utc).timestamp())
    min_points = int(qobj.get("min_points", 30))
    params = {
        "query": qobj["query"],
        "tags": "story",
        "numericFilters": f"created_at_i>={from_ts},created_at_i<={to_ts},points>={min_points}",
        "hitsPerPage": 50,
    }
    try:
        resp = _http_get(client, "https://hn.algolia.com/api/v1/search", params=params)
        data = resp.json()
        for hit in data.get("hits") or []:
            title = (hit.get("title") or "").strip()
            oid = str(hit.get("objectID") or "").strip()
            if not title or not oid:
                continue
            hn_url = f"https://news.ycombinator.com/item?id={oid}"
            target_url = canonicalize_url(hit.get("url")) or hn_url
            created = parse_iso_date(hit.get("created_at"))
            points = int(hit.get("points") or 0)
            comments = int(hit.get("num_comments") or 0)
            domain = extract_domain(target_url)
            items.append({
                "date": created,
                "title": title,
                "url": target_url,
                "url_mode": "direct",
                "publisher_name": domain or "Hacker News",
                "publisher_domain": domain or "news.ycombinator.com",
                "search_hint": None,
                "snippet": f"HN {points} pts, {comments} comments ({hn_url})",
                "adapter": "hn",
                "source_key": f"hn:{qid}",
                "found_by": [f"hn:{qid}"],
                "category": qobj.get("category", "general"),
                "lang": qobj.get("lang", "en"),
                "tier_hint": "T3_FAST_SIGNAL",
                "score_hint": {"points": points, "comments": comments, "hn_url": hn_url},
            })
    except Exception as exc:
        errors.append(f"hn:{qid}: {exc}")
    return items, errors


def _reconstruct_openalex_abstract(inv_index: dict[str, list[int]] | None) -> str:
    if not isinstance(inv_index, dict) or not inv_index:
        return ""
    pos_map: dict[int, str] = {}
    for word, positions in inv_index.items():
        if not isinstance(positions, list):
            continue
        for pos in positions:
            if isinstance(pos, int) and pos < 80:
                pos_map[pos] = word
    if not pos_map:
        return ""
    words = [pos_map[i] for i in sorted(pos_map)]
    return clean_snippet(" ".join(words), max_len=240)


def fetch_openalex_query(
    client: httpx.Client,
    qobj: dict[str, Any],
    from_d: date,
    to_d: date,
) -> tuple[list[dict[str, Any]], list[str]]:
    items: list[dict[str, Any]] = []
    errors: list[str] = []
    qid = qobj.get("id") or "adhoc"
    params = {
        "search": qobj["query"],
        "filter": f"from_publication_date:{from_d.isoformat()},to_publication_date:{to_d.isoformat()}",
        "per-page": 25,
    }
    try:
        resp = _http_get(client, "https://api.openalex.org/works", params=params)
        data = resp.json()
        for work in data.get("results") or []:
            title = (work.get("display_name") or work.get("title") or "").strip()
            if not title:
                continue
            oa = work.get("open_access") or {}
            prim = work.get("primary_location") or {}
            raw_url = oa.get("oa_url") or prim.get("landing_page_url") or work.get("doi")
            canon = canonicalize_url(raw_url)
            if not canon:
                continue
            pub_date = parse_iso_date(work.get("publication_date"))
            venue = ((prim.get("source") or {}).get("display_name") or "").strip()
            cited = int(work.get("cited_by_count") or 0)
            snippet = _reconstruct_openalex_abstract(work.get("abstract_inverted_index"))
            if not snippet and venue:
                snippet = f"Venue: {venue}; cited_by: {cited}"
            items.append({
                "date": pub_date,
                "title": WS_RE.sub(" ", html.unescape(title)).strip(),
                "url": canon,
                "url_mode": "direct",
                "publisher_name": venue or extract_domain(canon) or "OpenAlex",
                "publisher_domain": extract_domain(canon),
                "search_hint": None,
                "snippet": snippet,
                "adapter": "openalex",
                "source_key": f"openalex:{qid}",
                "found_by": [f"openalex:{qid}"],
                "category": qobj.get("category", "general"),
                "lang": work.get("language") or qobj.get("lang", "en"),
                "tier_hint": "T2_PREPRINT_LAB_POLICY",
                "score_hint": {"cited_by_count": cited, "is_oa": bool(oa.get("is_oa"))},
            })
    except Exception as exc:
        errors.append(f"openalex:{qid}: {exc}")
    return items, errors


def _has_x_credentials(root: Path) -> bool:
    if os.environ.get("TWITTER_AUTH_TOKEN") and os.environ.get("TWITTER_CT0"):
        return True
    env_file = root / ".env"
    if not env_file.exists():
        return False
    vals: dict[str, str] = {}
    for raw in env_file.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        vals[k.strip()] = v.strip().strip("'\"")
    return bool(vals.get("TWITTER_AUTH_TOKEN") and vals.get("TWITTER_CT0"))


def parse_x_json_payload(
    payload: Any,
    xq: dict[str, Any],
    from_d: date,
    to_d: date,
) -> list[dict[str, Any]]:
    """Parse both compact list and verbose dict payloads from tools/search_x.py --json."""
    if isinstance(payload, list):
        tweets = payload
    elif isinstance(payload, dict):
        tweets = payload.get("tweets") or payload.get("data") or payload.get("results") or []
    else:
        tweets = []

    qid = xq.get("id") or "x-query"
    items: list[dict[str, Any]] = []
    for tw in tweets:
        if not isinstance(tw, dict):
            continue
        tid = str(tw.get("id") or tw.get("rest_id") or "").strip()
        author_raw = tw.get("author")
        if isinstance(author_raw, dict):
            handle = str(author_raw.get("screenName") or author_raw.get("username") or author_raw.get("handle") or "").lstrip("@")
        else:
            handle = str(author_raw or tw.get("username") or "").lstrip("@")
        text = WS_RE.sub(" ", str(tw.get("text") or tw.get("full_text") or "")).strip()
        if not text:
            continue
        url = canonicalize_url(tw.get("url"))
        if not url and tid and handle:
            url = f"https://x.com/{handle}/status/{tid}"
        elif not url and tid:
            url = f"https://x.com/i/web/status/{tid}"
        if not url:
            continue
        dt_raw = tw.get("created_at") or tw.get("createdAt") or tw.get("time") or tw.get("date")
        pub_d = parse_x_date(str(dt_raw) if dt_raw is not None else None, from_d, to_d)
        likes = int(tw.get("likes") or tw.get("favoriteCount") or tw.get("like_count") or 0)
        rts = int(tw.get("rts") or tw.get("retweetCount") or tw.get("retweet_count") or 0)
        title_text = text if len(text) <= 120 else text[:119].rstrip() + "…"
        items.append({
            "date": pub_d,
            "title": f"@{handle}: {title_text}" if handle else title_text,
            "url": url,
            "url_mode": "direct",
            "publisher_name": f"@{handle} (X)" if handle else "X",
            "publisher_domain": "x.com",
            "search_hint": None,
            "snippet": f"X likes={likes}, rts={rts} — {clean_snippet(text, 180)}",
            "adapter": "x",
            "source_key": f"x:{qid}",
            "found_by": [f"x:{qid}"],
            "category": xq.get("category", "general"),
            "lang": xq.get("lang", "en"),
            "tier_hint": "T3_FAST_SIGNAL",
            "score_hint": {"likes": likes, "rts": rts},
        })
    return items


def positive_int(value: str | int) -> int:
    result = int(value)
    if result < 1:
        raise ValueError("expected a positive integer")
    return result


def date_slices(start: date, end: date, days: int | None = None) -> Iterator[tuple[date, date]]:
    """Yield adjacent inclusive date windows."""
    step = positive_int(days) if days is not None else (end - start).days + 1
    while start <= end:
        stop = start + timedelta(days=min(step - 1, (end - start).days))
        yield start, stop
        if stop == end:
            break
        start = stop + timedelta(days=1)


def x_search_args(options: dict[str, Any], start: date, end: date, *, legacy_dates: bool = False) -> list[str]:
    """Build native twitter-cli options, with an inclusive Python end date."""
    query = options.get("query", "").strip()
    users = options.get("from_users") or []
    if isinstance(users, str):
        users = [users]
    users = list(dict.fromkeys(user.strip().lstrip("@") for user in users if user.strip().lstrip("@")))
    if any(not re.fullmatch(r"[a-zA-Z0-9_]{1,15}", user) for user in users):
        raise ValueError("invalid X handle")
    if len(users) > 1:
        group = "(" + " OR ".join(f"from:{user}" for user in users) + ")"
        query = f"{query} {group}".strip()
    until = (end + timedelta(days=1)).isoformat()
    if legacy_dates:
        query = f"{query} since:{start.isoformat()} until:{until}"
    positional = ["--", query] if query.startswith("-") else []
    args = ["search", query] if query and not positional else ["search"]
    if len(users) == 1:
        args.extend(["--from", users[0]])
    if not legacy_dates:
        args.extend(["--since", start.isoformat(), "--until", until])
    for key in ("type", "min_likes", "min_retweets"):
        if options.get(key) is not None:
            args.extend(["--" + key.replace("_", "-"), str(options[key])])
    if options.get("has_links"):
        args.extend(["--has", "links"])
    for value in options.get("exclude") or []:
        args.extend(["--exclude", value])
    args.extend(["--max", str(positive_int(options.get("max_results", 10))), "--json"])
    return args + positional


def fetch_x_query_sequential(
    root: Path,
    xq: dict[str, Any],
    from_d: date,
    to_d: date,
) -> tuple[list[dict[str, Any]], list[str]]:
    qid = xq.get("id") or "x-query"
    script = root / "tools/search_x.py"
    if not script.exists():
        return [], [f"x:{qid}: tools/search_x.py not found"]
    if not _has_x_credentials(root):
        return [], [f"x:{qid}: skipped (TWITTER_AUTH_TOKEN/TWITTER_CT0 not configured in .env)"]
    native_keys = {"type", "min_likes", "min_retweets", "has_links", "exclude", "from_users", "slice_days"}
    try:
        args = x_search_args(xq, from_d, to_d, legacy_dates=not native_keys.intersection(xq))
        proc = subprocess.run(
            [sys.executable, str(script), *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=90,
            cwd=str(root),
        )
        if proc.returncode != 0:
            err = (proc.stderr or proc.stdout or f"exit {proc.returncode}").strip().splitlines()[-1]
            return [], [f"x:{qid}: {err}"]
        raw_out = proc.stdout.strip()
        if not raw_out:
            return [], []
        payload = json.loads(raw_out)
        return parse_x_json_payload(payload, xq, from_d, to_d), []
    except Exception as exc:
        return [], [f"x:{qid}: {exc}"]


# ---------- Archive Cross-Check, Dedup & Ranking ----------

def load_archived_urls(root: Path) -> dict[str, str]:
    manifest = root / "raw/sources.jsonl"
    mapping: dict[str, str] = {}
    if not manifest.exists():
        return mapping
    for line in manifest.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(row, dict):
            continue
        sid = row.get("id")
        if not sid:
            continue
        for field in ("url", "resolved_url"):
            val = row.get(field)
            if not isinstance(val, str) or not val.strip():
                continue
            try:
                mapping[_archive_url_key(val)] = sid
                canon = canonicalize_url(val)
            except ValueError:
                continue
            if canon:
                mapping[canon] = sid
    return mapping


def _merge_records(winner: dict[str, Any], loser: dict[str, Any]) -> dict[str, Any]:
    merged_found = list(dict.fromkeys([*winner.get("found_by", []), *loser.get("found_by", [])]))
    winner["found_by"] = merged_found
    w_urls = list(winner.get("_all_urls") or ([winner["url"]] if winner.get("url") else []))
    for u in loser.get("_all_urls") or ([loser["url"]] if loser.get("url") else []):
        if u and u not in w_urls:
            w_urls.append(u)
    winner["_all_urls"] = w_urls
    if not winner.get("snippet") and loser.get("snippet"):
        winner["snippet"] = loser["snippet"]
    # Merge signal hints without clobbering winner's values
    w_hint = dict(winner.get("score_hint") or {})
    for k, v in (loser.get("score_hint") or {}).items():
        if k not in w_hint or (isinstance(v, (int, float)) and isinstance(w_hint.get(k), (int, float)) and v > w_hint[k]):
            w_hint[k] = v
    winner["score_hint"] = w_hint
    return winner


def _item_rank_score(item: dict[str, Any]) -> tuple[float, str, str]:
    score = 0.0
    adapters_seen = {tag.split(":", 1)[0] for tag in item.get("found_by", [])}
    if len(adapters_seen) >= 2:
        score += 60.0
    elif len(item.get("found_by", [])) >= 2:
        score += 25.0
    score += 25.0 if item.get("url_mode") == "direct" else 18.0
    adapter = item.get("adapter", "")
    hint = item.get("score_hint") or {}
    if adapter == "rss":
        score += 10.0
    elif adapter == "hn":
        score += min(30.0, float(hint.get("points", 0)) / 10.0)
    elif adapter == "openalex":
        score += 12.0 + min(25.0, float(hint.get("cited_by_count", 0)) / 5.0)
    elif adapter == "x":
        score += 10.0 + min(25.0, float(hint.get("likes", 0)) / 50.0)
    dt_str = item["date"].isoformat() if isinstance(item.get("date"), date) else str(item.get("date") or "")
    return (score, dt_str, item.get("title", "").lower())


def temporal_stats(items: list[dict[str, Any]], start: date, end: date, slice_days: int | None = None) -> dict[str, Any]:
    windows = list(date_slices(start, end, slice_days)) if slice_days else []
    buckets = {f"{left}:{right}": 0 for left, right in windows}
    dated = tail = 0
    span = (end - start).days + 1
    for item in items:
        day = item.get("date")
        if day is None:
            continue
        dated += 1
        if start <= day <= end and 5 * (end - day).days < span:
            tail += 1
        if windows and start <= day <= end:
            left, right = windows[(day - start).days // slice_days]
            key = f"{left}:{right}"
        else:
            key = day.strftime("%Y-%m")
        buckets[key] = buckets.get(key, 0) + 1
    share = tail / dated if dated else 0.0
    return {
        "date_buckets": dict(sorted(buckets.items())),
        "tail_20pct_share": share,
        "crowding_warning": len(items) >= 10 and span >= 14 and share > 0.50,
    }


def _round_robin(groups, limit: int = 0):
    """Consume ordered groups fairly and redistribute unused slots."""
    pending = deque(iter(group) for group in groups)
    emitted = []
    while pending and (limit <= 0 or len(emitted) < limit):
        group = pending.popleft()
        item = next(group, None)
        if item is not None:
            emitted.append(item)
            pending.append(group)
    return emitted


def _slice_rank(items, start: date, days: int):
    buckets = defaultdict(list)
    for item in items:
        buckets[(item["date"] - start).days // days].append(item)
    return _round_robin(buckets.values())


def filter_dedup_rank(
    raw_items: list[dict[str, Any]],
    from_d: date,
    to_d: date,
    archived_map: dict[str, str],
    *,
    max_per_source: int = 10,
    max_items: int = 120,
    hide_archived: bool = False,
    slice_days: int | None = None,
    isolate_cadence: bool = False,
    source_slice_days: dict[str, int] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    stats = {
        "raw_total": len(raw_items),
        "dropped_no_date": 0,
        "dropped_out_of_window": 0,
        "deduped_total": 0,
        "already_archived_total": 0,
        "capped_by_per_source": 0,
        "emitted_total": 0,
    }

    in_window: list[dict[str, Any]] = []
    for item in raw_items:
        d = item.get("date")
        if d is None:
            stats["dropped_no_date"] += 1
            continue
        if d < from_d or d > to_d:
            stats["dropped_out_of_window"] += 1
            continue
        in_window.append(item)

    # Sort direct items ahead of radar_only before dedup so direct always anchors clusters.
    in_window.sort(key=lambda x: (0 if x.get("url_mode") == "direct" else 1, -x["date"].toordinal(), x.get("title", "").lower()))

    by_url: dict[str, dict[str, Any]] = {}
    by_url_date: dict[str, dict[str, Any]] = {}
    deduped: list[dict[str, Any]] = []
    norm_titles: list[tuple[str, date, dict[str, Any]]] = []

    for item in in_window:
        url = item.get("url")
        d = item["date"]
        norm_t = normalize_title(item.get("title", ""))

        # Layer 1 & 2: exact canonical URL and url|date event key
        if url:
            if url in by_url:
                _merge_records(by_url[url], item)
                continue
            ev_key = f"{url}|{d.isoformat()}"
            if ev_key in by_url_date:
                _merge_records(by_url_date[ev_key], item)
                continue

        # Layer 3: fuzzy title collapse within +-3 days (preferring direct over radar_only).
        # Never falsely collapse two distinct direct URLs on the exact same domain (e.g. numbered weekly series).
        matched: dict[str, Any] | None = None
        item_dom = extract_domain(url) if url else ""
        if len(norm_t) >= 18:
            for prev_t, prev_d, prev_item in norm_titles:
                if abs((d - prev_d).days) > FUZZY_DAY_WINDOW:
                    continue
                prev_url = prev_item.get("url")
                if url and prev_url and url != prev_url and item_dom and item_dom == extract_domain(prev_url):
                    continue
                if SequenceMatcher(None, norm_t, prev_t).ratio() >= FUZZY_TITLE_THRESHOLD:
                    matched = prev_item
                    break
        if matched is not None:
            if matched.get("url_mode") == "radar_only" and item.get("url_mode") == "direct":
                # Promote direct item over radar_only
                _merge_records(item, matched)
                idx = deduped.index(matched)
                deduped[idx] = item
                if url:
                    by_url[url] = item
                    by_url_date[f"{url}|{d.isoformat()}"] = item
                for i, (pt, pd, pi) in enumerate(norm_titles):
                    if pi is matched:
                        norm_titles[i] = (norm_t, d, item)
                        break
            else:
                _merge_records(matched, item)
            continue

        deduped.append(item)
        norm_titles.append((norm_t, d, item))
        if url:
            by_url[url] = item
            by_url_date[f"{url}|{d.isoformat()}"] = item

    # Cross-check raw/sources.jsonl across canonical URL and any merged alias URLs
    for item in deduped:
        urls_to_check = item.pop("_all_urls", None) or ([item["url"]] if item.get("url") else [])
        src_id = None
        for u in urls_to_check:
            if not u:
                continue
            src_id = archived_map.get(u) or archived_map.get(_archive_url_key(u))
            if src_id:
                break
        item["already_archived"] = bool(src_id)
        item["archived_src_id"] = src_id
        if src_id:
            stats["already_archived_total"] += 1

    stats["deduped_total"] = len(deduped)

    candidates = [x for x in deduped if not (hide_archived and x["already_archived"])]
    candidates.sort(key=_item_rank_score, reverse=True)

    # Give each fetched time slice a turn before the per-source cap.
    if slice_days or source_slice_days:
        source_lists = defaultdict(list)
        for item in candidates:
            source_lists[item["source_key"]].append(item)
        candidates = []
        for key, group in source_lists.items():
            days = (source_slice_days or {}).get(key)
            if days is None and group[0]["adapter"] in {"gnews", "hn", "x"}:
                days = slice_days
            candidates.extend(_slice_rank(group, from_d, days) if days else group)

    # Per-source diversity cap before balanced global cap
    per_source_counts: dict[str, int] = defaultdict(int)
    diversified: list[dict[str, Any]] = []
    for item in candidates:
        skey = item.get("source_key") or item.get("adapter") or "unknown"
        if max_per_source > 0 and per_source_counts[skey] >= max_per_source:
            stats["capped_by_per_source"] += 1
            continue
        per_source_counts[skey] += 1
        diversified.append(item)

    diversified.sort(key=_item_rank_score, reverse=True)
    if max_items > 0 and len(diversified) > max_items:
        # The outer cadence lanes prevent many daily categories from outvoting slower feeds.
        lanes = defaultdict(lambda: defaultdict(list))
        for item in diversified:
            lane = "all"
            if isolate_cadence:
                if item["adapter"] == "rss":
                    lane = "daily_rss" if item.get("cadence") == "daily" else "slower_rss"
                else:
                    lane = "other"
            bucket = (item.get("category") or "general", item.get("adapter") or "rss")
            lanes[lane][bucket].append(item)
        lane_items = []
        # Give the slower RSS lane the first slot when the global cap is tiny.
        for lane in sorted(lanes, key=lambda lane: lane != "slower_rss"):
            groups = []
            for group in lanes[lane].values():
                adapter = group[0]["adapter"]
                days = slice_days if adapter in {"hn", "gnews", "x"} else None
                if adapter == "x" and days is None and source_slice_days:
                    days = min(source_slice_days.values())
                groups.append(_slice_rank(group, from_d, days) if days else group)
            lane_items.append(_round_robin(groups, max_items))
        emitted = _round_robin(lane_items, max_items)
        emitted.sort(key=_item_rank_score, reverse=True)
    else:
        emitted = diversified
    stats["emitted_total"] = len(emitted)
    stats.update(temporal_stats(emitted, from_d, to_d, slice_days))
    return emitted, stats


# ---------- Output Formatting & State ----------

def serialize_item(item: dict[str, Any]) -> dict[str, Any]:
    out = dict(item)
    if isinstance(out.get("date"), date):
        out["date"] = out["date"].isoformat()
    return out


def render_markdown_digest(
    items: list[dict[str, Any]],
    meta: dict[str, Any],
) -> str:
    stats = meta["stats"]
    lines = [
        f"# News & Feed Back-Query Digest ({meta['from']} to {meta['to']})",
        "",
        f"- **Generated (UTC):** `{meta['generated_at']}` | **Trigger:** `{meta['trigger']}`",
        f"- **Adapters:** `{', '.join(meta['adapters'])}` | **Config:** `{meta['config'] or 'ad-hoc'}`",
        (
            f"- **Counts:** `{stats['raw_total']}` raw -> `{stats['deduped_total']}` unique in-window "
            f"(`{stats['already_archived_total']}` already archived in `raw/sources.jsonl`) -> "
            f"**`{stats['emitted_total']}` emitted** (`max_per_source={meta['max_per_source']}`, `max_items={meta['max_items']}`)"
        ),
        "- **Triage rule:** Discovery-only digest. Apply Negative Anti-Drift Filter + Value-Add Primary Rule before passing winners to `tools/ingest_source.py`. **Never** fetch `news.google.com` redirects for `radar_only` items—resolve the direct publisher URL via web search.",
    ]
    if "date_buckets" in stats:
        buckets = ", ".join(f"{key}={value}" for key, value in stats["date_buckets"].items()) or "none"
        lines.append(f"- **Date buckets:** {buckets}. **Final 20% share:** {stats['tail_20pct_share']:.1%}.")
    if stats.get("crowding_warning"):
        lines.append("- **[CROWDING WARNING]** More than half of dated results are in the final 20% of the window. Try `--slice-days 7` or `--slice-days 14`.")
    if meta.get("errors"):
        lines.append(f"- **Adapter warnings ({len(meta['errors'])}):**")
        for err in meta["errors"][:20]:
            lines.append(f"  - `{err}`")
    lines.append("")

    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in items:
        grouped[item.get("category") or "general"].append(item)

    if not grouped:
        lines.append("_No items matched the configured window and filters._")
        return "\n".join(lines) + "\n"

    for cat in sorted(grouped.keys()):
        cat_items = grouped[cat]
        lines.append(f"## {cat} ({len(cat_items)})")
        lines.append("")
        for it in cat_items:
            d_str = it["date"].isoformat() if isinstance(it.get("date"), date) else str(it.get("date") or "")
            badge = f"[ARCHIVED: {it['archived_src_id']}]" if it.get("already_archived") else "[NEW]"
            found = ", ".join(it.get("found_by", []))
            if it.get("url_mode") == "direct":
                lines.append(
                    f"- {badge} `{d_str}` **{it['title']}** — *{it['publisher_name']}* "
                    f"(`direct`; `{found}`) — {it['url']}"
                )
            else:
                dom = it.get("publisher_domain") or "publisher-domain-unknown"
                lines.append(
                    f"- {badge} `{d_str}` **{it['title']}** — *{it['publisher_name']}* "
                    f"(`{dom}`; **`radar_only`**; `{found}`)"
                )
                lines.append(f"  - Resolve direct URL via web search: `{it.get('search_hint', it['title'])}`")
            if it.get("snippet"):
                lines.append(f"  - {it['snippet']}")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def load_state(root: Path) -> dict[str, Any]:
    path = root / ".local/backquery_state.json"
    if not path.exists():
        return {"last_run_at": None, "last_to_date": None, "runs": []}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {"last_run_at": None, "last_to_date": None, "runs": []}
    except Exception:
        return {"last_run_at": None, "last_to_date": None, "runs": []}


def save_state(root: Path, state: dict[str, Any]) -> None:
    path = root / ".local/backquery_state.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


# ---------- Main Execution ----------

def run_backquery(
    root: Path,
    cfg: dict[str, Any],
    *,
    from_d: date,
    to_d: date,
    adapters: list[str],
    only_ids: set[str] | None = None,
    adhoc_queries: list[str] | None = None,
    max_per_source: int = 10,
    max_items: int = 120,
    hide_archived: bool = False,
    trigger: str = "manual",
    config_label: str | None = None,
    slice_days: int | None = None,
    isolate_cadence: bool = False,
    client: httpx.Client | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    raw_items: list[dict[str, Any]] = []
    errors: list[str] = []
    default_locales = cfg.get("gnews_locales") or [{"hl": "en-US", "gl": "US", "ceid": "US:en"}]

    feeds = [
        f for f in (cfg.get("feeds") or [])
        if f.get("enabled", True) and (not only_ids or f.get("id") in only_ids)
    ]
    queries = [
        q for q in (cfg.get("queries") or [])
        if q.get("enabled", True) and (not only_ids or q.get("id") in only_ids)
    ]
    for idx, aq in enumerate(adhoc_queries or [], 1):
        queries.append({
            "id": f"adhoc-{idx}",
            "query": aq,
            "adapters": [a for a in adapters if a in ("gnews", "hn", "openalex")],
            "lang": "en",
            "category": "adhoc",
            "enabled": True,
        })
    x_queries = [
        xq for xq in (cfg.get("x_queries") or [])
        if xq.get("enabled", True) and (not only_ids or xq.get("id") in only_ids)
    ]
    if "x" in adapters and adhoc_queries and not x_queries:
        for idx, aq in enumerate(adhoc_queries, 1):
            x_queries.append({"id": f"adhoc-x-{idx}", "query": aq, "lang": "en", "category": "adhoc", "max_results": 10, "enabled": True})

    own_client = client is None
    http_client = client or httpx.Client(timeout=HTTP_TIMEOUT, follow_redirects=True)
    windows = list(date_slices(from_d, to_d, slice_days))
    gnews_queries = []
    try:
        tasks = []
        with ThreadPoolExecutor(max_workers=6) as pool:
            if "rss" in adapters:
                for feed in feeds:
                    tasks.append(pool.submit(fetch_rss_feed, http_client, feed))
            for qobj in queries:
                q_adapters = qobj.get("adapters") or ["gnews"]
                if "gnews" in adapters and "gnews" in q_adapters:
                    gnews_queries.extend((qobj, start, end) for start, end in windows)
                if "hn" in adapters and "hn" in q_adapters:
                    for start, end in windows:
                        tasks.append(pool.submit(fetch_hn_query, http_client, qobj, start, end))
                if "openalex" in adapters and "openalex" in q_adapters:
                    tasks.append(pool.submit(fetch_openalex_query, http_client, qobj, from_d, to_d))
            for fut in as_completed(tasks):
                try:
                    its, errs = fut.result()
                    raw_items.extend(its)
                    errors.extend(errs)
                except Exception as exc:
                    errors.append(f"worker: {exc}")
        # Polite paced gnews lane to avoid burst HTTP 429 from news.google.com
        for idx, (qobj, start, end) in enumerate(gnews_queries):
            if idx > 0 and own_client:
                time.sleep(1.1)
            its, errs = fetch_gnews_query(http_client, qobj, start, end, default_locales)
            raw_items.extend(its)
            errors.extend(errs)
    finally:
        if own_client:
            http_client.close()

    # Sequential single-lane X execution honoring tools/search_x.py FileLock
    x_slice_days = {}
    if "x" in adapters and x_queries:
        for xq in x_queries:
            days = slice_days if slice_days is not None else xq.get("slice_days")
            if days is not None:
                days = positive_int(days)
                x_slice_days[f"x:{xq.get('id') or 'x-query'}"] = days
                xq = {**xq, "slice_days": days}
            for start, end in date_slices(from_d, to_d, days):
                its, errs = fetch_x_query_sequential(root, xq, start, end)
                raw_items.extend(its)
                errors.extend(errs)

    archived_map = load_archived_urls(root)
    emitted, stats = filter_dedup_rank(
        raw_items,
        from_d,
        to_d,
        archived_map,
        max_per_source=max_per_source,
        max_items=max_items,
        hide_archived=hide_archived,
        slice_days=slice_days,
        isolate_cadence=isolate_cadence,
        source_slice_days=x_slice_days,
    )
    meta = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "from": from_d.isoformat(),
        "to": to_d.isoformat(),
        "trigger": trigger,
        "config": config_label,
        "adapters": adapters,
        "max_per_source": max_per_source,
        "max_items": max_items,
        "hide_archived": hide_archived,
        "stats": stats,
        "errors": errors,
    }
    return emitted, meta


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="config/news_feeds.json", help="Feed & query roster JSON path.")
    parser.add_argument("--from", dest="from_date", help="Inclusive start date YYYY-MM-DD.")
    parser.add_argument("--to", dest="to_date", help="Inclusive end date YYYY-MM-DD.")
    parser.add_argument("--since-last-run", action="store_true", help="Start from last_to_date - 2 days in .local/backquery_state.json.")
    parser.add_argument("--sources", help="Comma-separated adapter override: rss,gnews,hn,openalex,x.")
    parser.add_argument("--only-ids", help="Comma-separated feed/query IDs to execute selectively.")
    parser.add_argument("--query", action="append", help="Ad-hoc query string (repeatable).")
    parser.add_argument("--max-per-source", type=int, default=6, help="Per-source diversity cap before global cap (default 6).")
    parser.add_argument("--max-items", type=int, default=120, help="Global emitted digest cap (default 120).")
    parser.add_argument("--slice-days", type=positive_int, help="Query Google News, HN, and X in N-day slices.")
    parser.add_argument("--isolate-cadence", action="store_true", help="Budget daily RSS separately from slower RSS.")
    parser.add_argument("--hide-archived", action="store_true", help="Omit items already present in raw/sources.jsonl.")
    parser.add_argument("--validate-feeds", action="store_true", help="Dry-run live validation on all RSS/Atom feeds in config.")
    parser.add_argument("--update-status", action="store_true", help="With --validate-feeds, update last_validated/status in config file.")
    parser.add_argument("--discover-feed", action="append", help="Discover working RSS/Atom feed URL(s) for a site URL (repeatable).")
    parser.add_argument("--trigger", default="manual", choices=("initial_seed", "blind_spot_backfill", "pre_drafting_refresh", "manual"))
    parser.add_argument("--out", help="Output Markdown digest path (default .local/backquery-<YYYY-MM-DD>.md; JSON sidecar written alongside).")
    parser.add_argument("--no-state", action="store_true", help="Do not update .local/backquery_state.json.")
    parser.add_argument("--json", action="store_true", help="Print JSON summary to stdout.")
    parser.add_argument("--root", help="Override workspace root directory.")
    args = parser.parse_args(argv)

    root = Path(args.root).resolve() if args.root else ROOT
    today_d = datetime.now(timezone.utc).date()

    # Mode 1: --discover-feed
    if args.discover_feed:
        results: dict[str, list[dict[str, Any]]] = {}
        with httpx.Client(timeout=HTTP_TIMEOUT, follow_redirects=True) as client:
            for site in args.discover_feed:
                results[site] = discover_feeds_for_url(client, site)
        if args.json:
            print(json.dumps(results, ensure_ascii=False, indent=2))
        else:
            for site, hits in results.items():
                print(f"Discover {site}: {len(hits)} working feed(s)")
                for h in hits:
                    print(f"  [{h['status']}] {h['url']} ({h['feed_kind']}, {h['item_count']} items, latest={h['latest_date']})")
        return 0

    cfg_path = (root / args.config) if not Path(args.config).is_absolute() else Path(args.config)
    cfg: dict[str, Any] = {}
    config_label: str | None = None
    if cfg_path.exists():
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        try:
            config_label = cfg_path.relative_to(root).as_posix()
        except ValueError:
            config_label = str(cfg_path)
    elif not args.query:
        print(f"Error: config file not found: {cfg_path} (pass --config or --query)", file=sys.stderr)
        return 1

    # Mode 2: --validate-feeds
    if args.validate_feeds:
        feeds = cfg.get("feeds") or []
        only_ids = {x.strip() for x in args.only_ids.split(",") if x.strip()} if args.only_ids else None
        target_feeds = [f for f in feeds if not only_ids or f.get("id") in only_ids]
        val_results: list[dict[str, Any]] = []
        with httpx.Client(timeout=HTTP_TIMEOUT, follow_redirects=True) as client:
            with ThreadPoolExecutor(max_workers=6) as pool:
                futs = {pool.submit(validate_single_feed, client, f, today_d): f for f in target_feeds}
                for fut in as_completed(futs):
                    val_results.append(fut.result())
        val_results.sort(key=lambda r: r["id"])
        if args.update_status and cfg_path.exists():
            by_id = {r["id"]: r for r in val_results}
            for f in feeds:
                hit = by_id.get(f.get("id"))
                if hit:
                    f["last_validated"] = today_d.isoformat()
                    f["status"] = hit["status"]
            tmp = cfg_path.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            tmp.replace(cfg_path)

        ok_n = sum(1 for r in val_results if r["status"] == "ok")
        stale_n = sum(1 for r in val_results if r["status"] == "stale")
        err_n = sum(1 for r in val_results if r["status"] == "error")
        if args.json:
            print(json.dumps({"ok": ok_n, "stale": stale_n, "error": err_n, "results": val_results}, ensure_ascii=False, indent=2))
        else:
            print(f"Validated {len(val_results)} feed(s): {ok_n} ok, {stale_n} stale, {err_n} error")
            for r in val_results:
                detail = f"{r['feed_kind']} items={r['item_count']} latest={r['latest_date']}" if r["status"] != "error" else r["error"]
                print(f"  [{r['status'].upper():5}] {r['id']:32} {detail}")
        return 0 if err_n == 0 else 1

    # Mode 3: Back-query execution
    to_d = parse_iso_date(args.to_date) if args.to_date else today_d
    if to_d is None:
        print(f"Invalid --to date: {args.to_date}", file=sys.stderr)
        return 1

    state = load_state(root)
    default_days = int(cfg.get("default_lookback_days", 120))
    if args.since_last_run and state.get("last_to_date"):
        last_d = parse_iso_date(state["last_to_date"])
        from_d = (last_d - timedelta(days=2)) if last_d else (to_d - timedelta(days=default_days))
    elif args.from_date:
        from_d = parse_iso_date(args.from_date)
        if from_d is None:
            print(f"Invalid --from date: {args.from_date}", file=sys.stderr)
            return 1
    else:
        from_d = to_d - timedelta(days=default_days)

    if from_d > to_d:
        print(f"Invalid window: --from {from_d} is after --to {to_d}", file=sys.stderr)
        return 1

    if args.sources:
        adapters = [s.strip().lower() for s in args.sources.split(",") if s.strip()]
        invalid = [a for a in adapters if a not in VALID_ADAPTERS]
        if invalid:
            print(f"Unknown adapter(s): {invalid}. Valid: {VALID_ADAPTERS}", file=sys.stderr)
            return 1
    else:
        adapters = list(cfg.get("enabled_adapters") or ["gnews", "openalex"])

    only_ids = {x.strip() for x in args.only_ids.split(",") if x.strip()} if args.only_ids else None
    emitted, meta = run_backquery(
        root,
        cfg,
        from_d=from_d,
        to_d=to_d,
        adapters=adapters,
        only_ids=only_ids,
        adhoc_queries=args.query,
        max_per_source=args.max_per_source,
        max_items=args.max_items,
        hide_archived=args.hide_archived,
        trigger=args.trigger,
        config_label=config_label,
        slice_days=args.slice_days,
        isolate_cadence=args.isolate_cadence,
    )

    out_md = Path(args.out) if args.out else (root / f".local/backquery-{to_d.isoformat()}.md")
    if not out_md.is_absolute():
        out_md = root / out_md
    out_json = out_md.with_suffix(".json")
    out_md.parent.mkdir(parents=True, exist_ok=True)

    md_text = render_markdown_digest(emitted, meta)
    out_md.write_text(md_text, encoding="utf-8")
    json_payload = {
        "meta": meta,
        "items": [serialize_item(it) for it in emitted],
    }
    out_json.write_text(json.dumps(json_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    if not args.no_state:
        try:
            out_rel = out_md.relative_to(root).as_posix()
        except ValueError:
            out_rel = str(out_md)
        state["last_run_at"] = meta["generated_at"]
        state["last_to_date"] = to_d.isoformat()
        runs = state.get("runs") or []
        runs.append({
            "ran_at": meta["generated_at"],
            "from": from_d.isoformat(),
            "to": to_d.isoformat(),
            "trigger": args.trigger,
            "adapters": adapters,
            "raw_total": meta["stats"]["raw_total"],
            "deduped_total": meta["stats"]["deduped_total"],
            "already_archived_total": meta["stats"]["already_archived_total"],
            "emitted_total": meta["stats"]["emitted_total"],
            "out_md": out_rel,
        })
        state["runs"] = runs[-50:]
        save_state(root, state)

    summary = {
        "ok": True,
        "out_md": str(out_md),
        "out_json": str(out_json),
        "meta": meta,
    }
    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    else:
        st = meta["stats"]
        print(
            f"Back-query complete ({from_d} -> {to_d}): "
            f"{st['raw_total']} raw -> {st['deduped_total']} unique "
            f"({st['already_archived_total']} archived) -> {st['emitted_total']} emitted. "
            f"Digest: {out_md}"
        )
        if meta["errors"]:
            print(f"  Warnings ({len(meta['errors'])}): {'; '.join(meta['errors'][:5])}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
