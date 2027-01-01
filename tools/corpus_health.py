#!/usr/bin/env python3
"""Zero-token portfolio health, epistemic-balance, drift, and staleness auditor.

Complements `tools/batch_manifest.py` (which enforces WIP/hub/backlog counts) by
detecting silent structural drift that never trips mechanical backstops:
  - Epistemic band/tier starvation (e.g., T3 fast signals or Band 3 forecasts dropping near 0%)
  - Source-host / genre concentration ("path-of-least-resistance" drift toward one PDF host)
  - Control-document staleness (hypotheses/backlog/escalations lagging behind CURRENT_SYNTHESIS)
  - Hub & landscape-map byte bloat requiring a zero-discovery consolidation dream
  - Frontmatter schema drift (e.g., legacy `tier:` key instead of `maturity_tier:`)
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import date
from email.utils import parsedate_to_datetime
import json
from pathlib import Path
import re
import sys
from typing import Any
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]

DREAM_RE = re.compile(r"\bDream[-_\s]+(\d+)\b", re.IGNORECASE)
MATURITY_RE = re.compile(r"^maturity_tier:\s*['\"]?([^'\"\r\n]+)", re.MULTILINE)
LEGACY_TIER_RE = re.compile(r"^tier:\s*['\"]?([^'\"\r\n]+)", re.MULTILINE)

DEFAULT_THRESHOLDS = {
    "min_t3_fast_signal_pct": 8.0,
    "min_sources_for_band_check": 25,
    "max_single_host_recent_pct": 40.0,
    "recent_window": 150,
    "max_control_doc_dream_lag": 5,
    "max_hub_kb": 95.0,
    "max_landscape_map_kb": 150.0,
}


def _load_project_config(root: Path) -> dict[str, Any]:
    cfg_path = root / "config/project.json"
    if not cfg_path.exists():
        return {}
    try:
        data = json.loads(cfg_path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _extract_max_dream(path: Path) -> int | None:
    if not path.exists() or not path.is_file():
        return None
    text = path.read_text(encoding="utf-8", errors="replace")[:16000]
    nums = [int(m.group(1)) for m in DREAM_RE.finditer(text)]
    return max(nums) if nums else None


def _count_band_tags(text: str) -> dict[str, int]:
    return {
        "observed": text.count("[OBSERVED:"),
        "signal": text.count("[INFERENCE: SIGNAL]"),
        "forecast": text.count("[INFERENCE: FORECAST]"),
    }


CHANNELS = {
    "x_twitter": ("x.com", "twitter.com", "fxtwitter.com", "vxtwitter.com", "fixupx.com", "t.co"),
    "substack_blog": (
        "substack.com", "medium.com", "wordpress.com", "blogspot.com", "lesswrong.com",
        "alignmentforum.org", "interconnects.ai", "oneusefulthing.org", "understandingai.org",
        "normaltech.ai", "newsletter.semianalysis.com", "dwarkesh.com", "chinatalk.media",
        "pekingnology.com", "latent.space", "construction-physics.com", "astralcodexten.com",
    ),
    "academic_preprint": (
        "arxiv.org", "biorxiv.org", "medrxiv.org", "openreview.net", "papers.ssrn.com",
        "researchsquare.com", "aclanthology.org", "chemrxiv.org", "osf.io", "zenodo.org",
        "doi.org", "nber.org", "repec.org", "econstor.eu", "nature.com", "science.org",
        "springer.com", "mdpi.com", "sciencedirect.com", "pnas.org",
    ),
    "official_gov_eu": (
        "gov", "gov.uk", "gov.cn", "gov.au", "gov.cz", "gov.pl", "gov.ie", "gouv.fr",
        "europa.eu", "eib.org", "bund.de", "bundestag.de", "parliament.uk", "boe.es",
        "overheid.nl", "canada.ca", "go.jp", "admin.ch",
    ),
    "code_model_repo": (
        "github.com", "github.io", "githubusercontent.com", "gitlab.com", "codeberg.org",
        "bitbucket.org", "huggingface.co", "hf.co", "modelscope.cn",
    ),
    "news_trade_other": (),
}


def read_manifest(root: Path) -> list[dict[str, Any]]:
    path = root / "raw/sources.jsonl"
    if not path.is_file():
        return []
    rows = []
    with path.open(encoding="utf-8-sig", errors="replace") as handle:
        for line in handle:
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(row, dict):
                rows.append(row)
    return rows


def infer_channel(row: dict[str, Any]) -> str:
    if str(row.get("kind", "")).lower() in {"x", "twitter", "tweet"}:
        return "x_twitter"
    urls = []
    for field in ("resolved_url", "url"):
        value = row.get(field)
        if isinstance(value, str):
            try:
                parsed = urlparse(value)
                if parsed.hostname:
                    urls.append(parsed)
            except ValueError:
                continue
    for url in urls:
        host = url.hostname.lower()
        for channel, domains in CHANNELS.items():
            if any(host == domain or host.endswith("." + domain) for domain in domains):
                return channel
        if host.startswith("blog.") or "/blog/" in url.path.lower():
            return "substack_blog"
    return "news_trade_other"


def publication_month(row: dict[str, Any]) -> str:
    for key in ("pub_date", "publication_date", "published_at", "published"):
        value = row.get(key)
        if not isinstance(value, str):
            continue
        value = value.strip()
        try:
            if re.fullmatch(r"[0-9]{4}-[0-9]{2}", value):
                return date.fromisoformat(value + "-01").isoformat()[:7]
            if re.match(r"[0-9]{4}-[0-9]{2}-[0-9]{2}(?:$|[T ])", value):
                return date.fromisoformat(value[:10]).isoformat()[:7]
            return parsedate_to_datetime(value).date().isoformat()[:7]
        except (ValueError, TypeError, OverflowError):
            continue
    return "unknown"


def channel_breakdown(rows: list[dict[str, Any]]) -> dict[str, Any]:
    channels = dict.fromkeys(CHANNELS, 0)
    months: Counter[str] = Counter()
    channel_months: dict[str, Counter] = {}
    for row in rows:
        channel, month = infer_channel(row), publication_month(row)
        channels[channel] += 1
        months[month] += 1
        channel_months.setdefault(month, Counter())[channel] += 1
    return {
        "raw_manifest_records": len(rows),
        "by_channel": channels,
        "by_publication_month": dict(sorted(months.items())),
        "by_month_and_channel": {month: {channel: channel_months[month][channel] for channel in CHANNELS}
                                 for month in sorted(channel_months)},
    }


def render_channel_audit(report: dict[str, Any]) -> str:
    channels = report["by_channel"]
    lines = [
        "## Corpus Channel Audit", "",
        f"Archived manifest rows: {report['raw_manifest_records']}", "",
        "| Channel | Sources | Share |", "| --- | ---: | ---: |",
    ]
    total = report["raw_manifest_records"]
    lines.extend(f"| {channel} | {count} | {count / total if total else 0:.1%} |"
                 for channel, count in channels.items())
    lines.extend(["", "| Publication month | Total | " + " | ".join(channels) + " |",
                  "| --- | ---: |" + " ---: |" * len(channels)])
    for month, counts in report["by_month_and_channel"].items():
        lines.append(f"| {month} | {report['by_publication_month'][month]} | "
                     + " | ".join(str(counts[channel]) for channel in channels) + " |")
    return "\n".join(lines)


def analyze_corpus_health(
    root: Path, recent_window: int | None = None, *, channel_audit: bool = False,
) -> dict[str, Any]:
    cfg = _load_project_config(root)
    bands = cfg.get("epistemic_bands") or {}
    ch_floors = bands.get("channel_floors") or {}
    lifecycle = cfg.get("lifecycle") or {}

    min_t3_pct = float(ch_floors.get("min_t3_fast_signal_pct", DEFAULT_THRESHOLDS["min_t3_fast_signal_pct"]))
    max_host_pct = float(ch_floors.get("max_single_host_recent_pct", DEFAULT_THRESHOLDS["max_single_host_recent_pct"]))
    max_hub_kb = float(lifecycle.get("max_hub_kb", DEFAULT_THRESHOLDS["max_hub_kb"]))
    max_map_kb = float(lifecycle.get("max_landscape_map_kb", DEFAULT_THRESHOLDS["max_landscape_map_kb"]))
    max_dream_lag = int(lifecycle.get("max_control_doc_dream_lag", DEFAULT_THRESHOLDS["max_control_doc_dream_lag"]))
    win_n = int(recent_window or DEFAULT_THRESHOLDS["recent_window"])
    band2_enabled = bool(bands.get("band2_fast_signals", False))
    band3_enabled = bool(bands.get("band3_conditioned_forecasts", False))

    alerts: list[dict[str, Any]] = []

    # 1. Source maturity tiers & schema drift (overall + recent window)
    tier_counts: Counter[str] = Counter()
    legacy_tier_files: list[str] = []
    sources_dir = root / "kb/sources"
    def _src_num(p: Path) -> int:
        m = re.search(r"SRC-(\d+)", p.name)
        return int(m.group(1)) if m else 0
    source_files = sorted(sources_dir.glob("SRC-*.md"), key=_src_num) if sources_dir.is_dir() else []
    recent_tiers: Counter[str] = Counter()
    recent_cutoff = max(0, len(source_files) - win_n)
    for idx, p in enumerate(source_files):
        head = p.read_text(encoding="utf-8", errors="replace")[:1200]
        m = MATURITY_RE.search(head)
        if m:
            tval = m.group(1).strip()
            tier_counts[tval] += 1
            if idx >= recent_cutoff:
                recent_tiers[tval] += 1
        else:
            tier_counts["UNKNOWN"] += 1
            if idx >= recent_cutoff:
                recent_tiers["UNKNOWN"] += 1
            if LEGACY_TIER_RE.search(head):
                legacy_tier_files.append(p.name)

    total_sources = len(source_files)
    t3_count = tier_counts.get("T3_FAST_SIGNAL", 0)
    t3_pct = round((t3_count / total_sources) * 100.0, 2) if total_sources else 0.0
    recent_total = sum(recent_tiers.values())
    recent_t3_count = recent_tiers.get("T3_FAST_SIGNAL", 0)
    recent_t3_pct = round((recent_t3_count / recent_total) * 100.0, 2) if recent_total else 0.0

    if legacy_tier_files:
        alerts.append(
            {
                "code": "SCHEMA_TIER_DRIFT",
                "severity": "MEDIUM",
                "message": f"{len(legacy_tier_files)} source note(s) use legacy 'tier:' instead of 'maturity_tier:'.",
                "sample": legacy_tier_files[:10],
            }
        )
    if (
        band2_enabled
        and total_sources >= DEFAULT_THRESHOLDS["min_sources_for_band_check"]
        and (t3_pct < min_t3_pct or (recent_total >= DEFAULT_THRESHOLDS["min_sources_for_band_check"] and recent_t3_pct < min_t3_pct))
    ):
        alerts.append(
            {
                "code": "BAND2_FAST_SIGNAL_STARVATION",
                "severity": "HIGH",
                "message": (
                    f"T3_FAST_SIGNAL share is {t3_pct:.1f}% overall ({t3_count}/{total_sources}) and "
                    f"{recent_t3_pct:.1f}% in the last {recent_total} sources ({recent_t3_count}/{recent_total}), "
                    f"below configured floor {min_t3_pct:.1f}%. Isolate fast-signal tracks from academic PDF sweeps."
                ),
            }
        )

    # 2. Host concentration in raw/sources.jsonl (recent window)
    raw_records = read_manifest(root)
    recent_slice = raw_records[-win_n:] if raw_records else []
    recent_hosts: Counter[str] = Counter()
    for rec in recent_slice:
        url = str(rec.get("url") or "").strip()
        host = urlparse(url).netloc.lower() if url else ""
        if host:
            recent_hosts[host] += 1

    top_hosts = []
    if recent_slice:
        denom = sum(recent_hosts.values()) or 1
        for host, cnt in recent_hosts.most_common(10):
            pct = round((cnt / denom) * 100.0, 1)
            top_hosts.append({"host": host, "count": cnt, "pct": pct})
        if top_hosts and denom >= 20 and top_hosts[0]["pct"] > max_host_pct:
            alerts.append(
                {
                    "code": "HOST_CONCENTRATION_DRIFT",
                    "severity": "MEDIUM",
                    "message": (
                        f"Recent {denom} archived records are {top_hosts[0]['pct']:.1f}% from a single host "
                        f"'{top_hosts[0]['host']}' (> {max_host_pct:.1f}% cap) — check for path-of-least-resistance drift."
                    ),
                }
            )

    # 3. Hub bloat & epistemic tag balance across hubs + landscape map
    hub_dirs = cfg.get("hub_directories") or ["kb/mechanisms"]
    hub_tags = {"observed": 0, "signal": 0, "forecast": 0}
    oversized_hubs: list[dict[str, Any]] = []
    hub_count = 0
    for rel_dir in hub_dirs:
        hdir = root / str(rel_dir)
        if not hdir.is_dir():
            continue
        for p in sorted(hdir.glob("*.md")):
            hub_count += 1
            size_kb = round(p.stat().st_size / 1024.0, 1)
            if size_kb > max_hub_kb:
                oversized_hubs.append({"path": p.relative_to(root).as_posix(), "size_kb": size_kb})
            txt = p.read_text(encoding="utf-8", errors="replace")
            c = _count_band_tags(txt)
            for k in hub_tags:
                hub_tags[k] += c[k]

    if oversized_hubs:
        alerts.append(
            {
                "code": "HUB_SIZE_BLOAT",
                "severity": "MEDIUM",
                "message": f"{len(oversized_hubs)} hub file(s) exceed {max_hub_kb:.0f} KB — split or consolidate in next Consolidation Dream.",
                "files": oversized_hubs,
            }
        )

    map_path = root / "notes/LANDSCAPE_MAP.md"
    if not map_path.exists() and (root / "notes/STRATEGIC_MAP.md").exists():
        map_path = root / "notes/STRATEGIC_MAP.md"
    map_size_kb = round(map_path.stat().st_size / 1024.0, 1) if map_path.exists() else 0.0
    map_tags = _count_band_tags(map_path.read_text(encoding="utf-8", errors="replace")) if map_path.exists() else {"observed": 0, "signal": 0, "forecast": 0}

    if map_size_kb > max_map_kb:
        alerts.append(
            {
                "code": "LANDSCAPE_MAP_BLOAT",
                "severity": "MEDIUM",
                "message": (
                    f"{map_path.relative_to(root).as_posix()} is {map_size_kb:.1f} KB (> {max_map_kb:.0f} KB threshold) — "
                    "distill chronological wake entries into thematic pillars."
                ),
            }
        )

    if band3_enabled and hub_tags["observed"] >= 100 and (hub_tags["forecast"] + map_tags["forecast"]) < 5:
        alerts.append(
            {
                "code": "BAND3_FORECAST_STARVATION",
                "severity": "HIGH",
                "message": (
                    f"Only {hub_tags['forecast'] + map_tags['forecast']} [INFERENCE: FORECAST] tags across hubs/map "
                    f"despite {hub_tags['observed']} [OBSERVED:] baseline tags. Run explicit scenario extrapolation."
                ),
            }
        )

    # 4. Control-document Dream staleness
    cur_dream = _extract_max_dream(root / "notes/CURRENT_SYNTHESIS.md")
    if cur_dream is None:
        cur_dream = _extract_max_dream(map_path)
    doc_dreams: dict[str, int | None] = {
        "current_synthesis": cur_dream,
        "landscape_map": _extract_max_dream(map_path),
        "hypotheses": _extract_max_dream(root / "kb/hypotheses.md"),
        "backlog": _extract_max_dream(root / "kb/open_questions/_backlog.md"),
        "escalations": _extract_max_dream(root / "kb/escalations.md"),
    }
    stale_docs: list[dict[str, Any]] = []
    if cur_dream is not None:
        for name in ("landscape_map", "hypotheses", "backlog", "escalations"):
            d = doc_dreams.get(name)
            if d is not None and (cur_dream - d) > max_dream_lag:
                stale_docs.append({"doc": name, "dream": d, "lag_dreams": cur_dream - d})
    if stale_docs:
        alerts.append(
            {
                "code": "CONTROL_DOC_STALE",
                "severity": "MEDIUM",
                "message": (
                    f"{len(stale_docs)} control doc(s) lag > {max_dream_lag} Dreams behind Dream-{cur_dream} — "
                    "schedule a zero-discovery Consolidation Dream."
                ),
                "stale_docs": stale_docs,
            }
        )

    severities = {a["severity"] for a in alerts}
    if "HIGH" in severities:
        status = "ACTION_REQUIRED_REBALANCE"
    elif alerts:
        status = "CONSOLIDATION_RECOMMENDED"
    else:
        status = "HEALTHY"

    report = {
        "status": status,
        "raw_manifest_records": len(raw_records),
        "kb_sources_total": total_sources,
        "maturity_tiers": dict(tier_counts),
        "t3_fast_signal_pct": t3_pct,
        "recent_t3_fast_signal_pct": recent_t3_pct,
        "recent_window": len(recent_slice),
        "top_recent_hosts": top_hosts[:8],
        "hub_count": hub_count,
        "hub_tags": hub_tags,
        "landscape_map_kb": map_size_kb,
        "landscape_map_tags": map_tags,
        "control_doc_dreams": doc_dreams,
        "alerts": alerts,
    }
    if channel_audit:
        report.update(channel_breakdown(raw_records))
    return report


def render_markdown(report: dict[str, Any]) -> str:
    lines = [
        f"## Corpus Portfolio Health & Drift Audit (`{report['status']}`)",
        "",
        f"- **Archived Manifest Rows:** `{report['raw_manifest_records']}` | **KB Source Notes:** `{report['kb_sources_total']}` | **Hubs Scanned:** `{report['hub_count']}`",
        f"- **Maturity Tiers:** `{report['maturity_tiers']}` (`T3_FAST_SIGNAL`: `{report['t3_fast_signal_pct']:.1f}%` overall, `{report['recent_t3_fast_signal_pct']:.1f}%` recent)",
        f"- **Epistemic Tags (Hubs):** `OBSERVED={report['hub_tags']['observed']}`, `SIGNAL={report['hub_tags']['signal']}`, `FORECAST={report['hub_tags']['forecast']}`",
        f"- **Landscape Map:** `{report['landscape_map_kb']:.1f} KB` (`OBSERVED={report['landscape_map_tags']['observed']}`, `SIGNAL={report['landscape_map_tags']['signal']}`, `FORECAST={report['landscape_map_tags']['forecast']}`)",
        f"- **Control-Doc Dream Stamps:** `{report['control_doc_dreams']}`",
    ]
    if report["top_recent_hosts"]:
        host_str = ", ".join(f"{h['host']} ({h['pct']:.1f}%)" for h in report["top_recent_hosts"][:5])
        lines.append(f"- **Top Recent Hosts (last {report['recent_window']}):** {host_str}")
    if report["alerts"]:
        lines.append("")
        lines.append("### Alerts")
        for a in report["alerts"]:
            lines.append(f"- **[{a['severity']}] `{a['code']}`:** {a['message']}")
    else:
        lines.append("- **Alerts:** None — portfolio balance, host diversity, and control-doc freshness healthy.")
    if "by_channel" in report:
        lines.extend(["", render_channel_audit(report)])
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="Emit JSON report.")
    parser.add_argument("--root", help="Override workspace root directory.")
    parser.add_argument("--recent-window", type=int, default=None, help="Recent manifest slice for host concentration.")
    parser.add_argument("--channel-audit", action="store_true", help="Break down archive sources by inferred channel and publication month.")
    args = parser.parse_args(argv)

    target_root = Path(args.root).resolve() if args.root else ROOT
    report = analyze_corpus_health(target_root, recent_window=args.recent_window,
                                   channel_audit=args.channel_audit)
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(render_markdown(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
