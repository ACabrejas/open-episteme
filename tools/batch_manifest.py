"""Concurrency-safe batch ledger (.local/batches.json), ~120 KB batcher & stub sweeper."""
import argparse
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
import sys

from filelock import FileLock

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "raw/sources.jsonl"
LOCAL_DIR = ROOT / ".local"
LEDGER_PATH = LOCAL_DIR / "batches.json"
BATCH_LOCK = LOCAL_DIR / "batches.lock"
ORGANIZER_LOCK = LOCAL_DIR / "organizer.lock"
DEFAULT_LEASE_MINUTES = 45
DEFAULT_MAX_BYTES = 120 * 1024
BACKSTOP_MAX_UNPROCESSED = 40
BACKSTOP_MAX_PRIMARY_HUBS = 60
BACKSTOP_MAX_OPEN_QUESTIONS = 35
DEFAULT_PRIMARY_HUB_DIR = "kb/mechanisms"
TERMINAL_STATUSES = ("extracted", "analyzed", "triaged_skip", "scrape_failed")


def load_project_settings() -> dict:
    """Load optional config/project.json backstop and hub settings with safe defaults."""
    settings = {
        "max_unprocessed": BACKSTOP_MAX_UNPROCESSED,
        "max_primary_hubs": BACKSTOP_MAX_PRIMARY_HUBS,
        "max_open_question_files": BACKSTOP_MAX_OPEN_QUESTIONS,
        "lease_minutes": DEFAULT_LEASE_MINUTES,
        "primary_hub_dir": DEFAULT_PRIMARY_HUB_DIR,
    }
    cfg_path = ROOT / "config/project.json"
    if not cfg_path.exists():
        return settings
    try:
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return settings
    if not isinstance(cfg, dict):
        return settings

    backstops = cfg.get("backstops")
    if isinstance(backstops, dict):
        for key in ("max_unprocessed", "max_primary_hubs", "max_open_question_files", "lease_minutes"):
            val = backstops.get(key)
            if isinstance(val, int) and not isinstance(val, bool) and val > 0:
                settings[key] = val

    primary = cfg.get("primary_hub_dir")
    if isinstance(primary, str) and primary.strip():
        settings["primary_hub_dir"] = primary.strip().replace("\\", "/").strip("/")
    else:
        hub_dirs = cfg.get("hub_directories")
        if isinstance(hub_dirs, list):
            first = next((d.strip() for d in hub_dirs if isinstance(d, str) and d.strip()), None)
            if first:
                settings["primary_hub_dir"] = first.replace("\\", "/").strip("/")

    return settings


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: datetime) -> str:
    return dt.isoformat(timespec="seconds")


def load_ledger() -> dict:
    if not LEDGER_PATH.exists():
        return {"updated_at": iso(utc_now()), "sources": {}}
    return json.loads(LEDGER_PATH.read_text(encoding="utf-8"))


def save_ledger(ledger: dict) -> None:
    LOCAL_DIR.mkdir(exist_ok=True)
    ledger["updated_at"] = iso(utc_now())
    tmp = LEDGER_PATH.with_suffix(".json.tmp")
    payload = (json.dumps(ledger, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")
    with tmp.open("wb") as f:
        f.write(payload)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, LEDGER_PATH)


def _restore_dispatch(entry: dict, now: datetime, lease_minutes: int) -> None:
    """Keep nonstandard reservation records visible to status and expiry checks.

    An assignment is never evidence that a note or an analysis was verified.
    Preserve the original owner, start, valid deadline and any worker metadata.
    """
    status = entry.get("status")
    if status in TERMINAL_STATUSES:
        return
    if status not in (None, "pending", "claimed", "leased", "in_progress"):
        raise ValueError(f"Unknown dispatch status for {entry.get('id')}: {status!r}")
    if not entry.get("owner"):
        entry.update(status="pending", owner=None, claimed_at=None, lease_expires_at=None)
        return
    entry["status"] = "in_progress"
    entry["claimed_at"] = entry.get("claimed_at") or entry.get("updated_at") or iso(now)
    if not entry.get("lease_expires_at"):
        start = datetime.fromisoformat(entry["claimed_at"])
        if start.tzinfo is None:
            start = start.replace(tzinfo=timezone.utc)
        entry["lease_expires_at"] = iso(start + timedelta(minutes=lease_minutes))


def sync_internal(ledger: dict, lease_minutes: int | None = None) -> dict:
    if lease_minutes is None:
        lease_minutes = load_project_settings()["lease_minutes"]
    now = utc_now()
    added = 0
    expired_unlocked = []
    sources = ledger.setdefault("sources", {})

    if MANIFEST.exists():
        with MANIFEST.open(encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                row = json.loads(line)
                sid = row["id"]
                md_rel = row["md_path"]
                md_file = ROOT / md_rel
                md_bytes = md_file.stat().st_size if md_file.exists() else 0
                if sid not in sources:
                    sources[sid] = {
                        "id": sid,
                        "kind": row.get("kind", "unknown"),
                        "title": row.get("title", ""),
                        "md_path": md_rel,
                        "md_bytes": md_bytes,
                        "pages": row.get("pages", 1),
                        "status": "pending",
                        "owner": None,
                        "claimed_at": None,
                        "lease_expires_at": None,
                        "updated_at": iso(now),
                    }
                    added += 1
                else:
                    entry = sources[sid]
                    _restore_dispatch(entry, now, lease_minutes)
                    entry["md_bytes"] = md_bytes
                    entry.setdefault("id", sid)
                    entry.setdefault("kind", row.get("kind", "unknown"))
                    entry.setdefault("title", row.get("title", ""))
                    entry.setdefault("md_path", md_rel)
                    entry.setdefault("pages", row.get("pages", 1))
                    entry.setdefault("updated_at", iso(now))

    for sid, entry in sources.items():
        if entry.get("status") == "in_progress" and entry.get("lease_expires_at"):
            try:
                exp = datetime.fromisoformat(entry["lease_expires_at"])
                if exp <= now:
                    entry["status"] = "pending"
                    entry["owner"] = None
                    entry["claimed_at"] = None
                    entry["lease_expires_at"] = None
                    entry["updated_at"] = iso(now)
                    expired_unlocked.append(sid)
            except ValueError:
                pass

    return {"added": added, "expired_unlocked": expired_unlocked, "total": len(sources)}


def find_source_notes(sid: str) -> list[str]:
    sources_dir = ROOT / "kb/sources"
    if not sources_dir.exists():
        return []
    hits = []
    for p in sources_dir.glob("*.md"):
        if p.name.upper().startswith(sid.upper()):
            hits.append(p.relative_to(ROOT).as_posix())
            continue
        text = p.read_text(encoding="utf-8", errors="replace")[:2048]
        if sid in text:
            hits.append(p.relative_to(ROOT).as_posix())
    return sorted(set(hits))


def cmd_sync(args):
    settings = load_project_settings()
    lease_minutes = args.lease_minutes if args.lease_minutes is not None else settings["lease_minutes"]
    LOCAL_DIR.mkdir(exist_ok=True)
    with FileLock(BATCH_LOCK, timeout=30):
        ledger = load_ledger()
        stats = sync_internal(ledger, lease_minutes)
        save_ledger(ledger)
    print(json.dumps(stats, ensure_ascii=False))
    return 0


def cmd_next(args):
    settings = load_project_settings()
    lease_minutes = args.lease_minutes if args.lease_minutes is not None else settings["lease_minutes"]
    LOCAL_DIR.mkdir(exist_ok=True)
    with FileLock(BATCH_LOCK, timeout=30):
        ledger = load_ledger()
        sync_internal(ledger, lease_minutes)
        pending = sorted(
            (s for s in ledger["sources"].values() if s["status"] == "pending"),
            key=lambda x: x["id"],
        )
        batch = []
        batch_bytes = 0
        for item in pending:
            size = int(item.get("md_bytes") or 0)
            if not batch:
                batch.append(item)
                batch_bytes += size
                if size >= args.max_bytes or len(batch) >= args.max_sources:
                    break
            elif batch_bytes + size <= args.max_bytes and len(batch) < args.max_sources:
                batch.append(item)
                batch_bytes += size
            else:
                break

        now = utc_now()
        exp = now + timedelta(minutes=lease_minutes)
        if args.claim and batch:
            if not args.owner:
                sys.exit("--owner is required when --claim is set")
            for item in batch:
                item["status"] = "in_progress"
                item["owner"] = args.owner
                item["claimed_at"] = iso(now)
                item["lease_expires_at"] = iso(exp)
                item["updated_at"] = iso(now)
        save_ledger(ledger)

    out = {
        "claimed": bool(args.claim and batch),
        "owner": args.owner if args.claim and batch else None,
        "lease_expires_at": iso(exp) if args.claim and batch else None,
        "count": len(batch),
        "total_bytes": batch_bytes,
        "large_single_doc": len(batch) == 1 and batch_bytes > args.max_bytes,
        "sources": batch,
    }
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


def cmd_complete(args):
    settings = load_project_settings()
    LOCAL_DIR.mkdir(exist_ok=True)
    with FileLock(BATCH_LOCK, timeout=30):
        ledger = load_ledger()
        sync_internal(ledger, settings["lease_minutes"])
        now = utc_now()
        missing = []
        updated = []
        for sid in args.source_ids:
            sid = sid.strip().upper()
            if sid not in ledger["sources"]:
                missing.append(f"{sid} (not in raw/sources.jsonl)")
                continue
            entry = ledger["sources"][sid]
            if args.stage in ("triaged_skip", "scrape_failed"):
                entry["status"] = args.stage
                entry["lease_expires_at"] = None
                entry["updated_at"] = iso(now)
                if args.reason:
                    reason = args.reason.strip()
                    entry["triage_reason"] = reason
                    if args.stage == "scrape_failed":
                        entry["scrape_failure_reason"] = reason
                if args.owner:
                    entry["owner"] = args.owner
                updated.append(sid)
                continue
            notes = find_source_notes(sid)
            if not notes:
                missing.append(f"{sid} (read-back failed: no note citing {sid} found in kb/sources/)")
                continue
            entry["status"] = args.stage
            entry["lease_expires_at"] = None
            entry["notes"] = notes
            entry["updated_at"] = iso(now)
            if args.owner:
                entry["owner"] = args.owner
            updated.append(sid)
        if missing:
            sys.exit("Refusing state transition; verification failed for: " + "; ".join(missing))
        save_ledger(ledger)

    print(json.dumps({"ok": True, "stage": args.stage, "updated": updated}, ensure_ascii=False))
    return 0


def cmd_status(args):
    settings = load_project_settings()
    max_unprocessed = settings["max_unprocessed"]
    max_primary_hubs = settings["max_primary_hubs"]
    max_open_questions = settings["max_open_question_files"]
    primary_hub_dir = settings["primary_hub_dir"]

    LOCAL_DIR.mkdir(exist_ok=True)
    with FileLock(BATCH_LOCK, timeout=30):
        ledger = load_ledger()
        sync_internal(ledger, settings["lease_minutes"])
        save_ledger(ledger)

    counts = {
        "pending": 0,
        "in_progress": 0,
        "extracted": 0,
        "analyzed": 0,
        "triaged_skip": 0,
        "scrape_failed": 0,
    }
    active = []
    for s in ledger["sources"].values():
        st = s.get("status", "pending")
        counts[st] = counts.get(st, 0) + 1
        if st == "in_progress":
            active.append(
                {"id": s["id"], "owner": s.get("owner"), "lease_expires_at": s.get("lease_expires_at")}
            )

    hub_dir = ROOT / primary_hub_dir
    oq_dir = ROOT / "kb/open_questions"
    active_primary_hubs = len(list(hub_dir.glob("*.md"))) if hub_dir.exists() else 0
    active_open_questions = len(list(oq_dir.glob("*.md"))) if oq_dir.exists() else 0
    unprocessed = counts["pending"] + counts["extracted"]

    backstop_reasons = []
    if unprocessed > max_unprocessed:
        backstop_reasons.append(f"unprocessed pending+extracted={unprocessed} > {max_unprocessed}")
    if active_primary_hubs > max_primary_hubs:
        backstop_reasons.append(f"active {primary_hub_dir}={active_primary_hubs} > {max_primary_hubs}")
    if active_open_questions > max_open_questions:
        backstop_reasons.append(
            f"active kb/open_questions={active_open_questions} > {max_open_questions}"
        )

    summary = {
        "updated_at": ledger["updated_at"],
        "total": len(ledger["sources"]),
        "counts": counts,
        "kb_health": {
            "unprocessed_pending_plus_extracted": unprocessed,
            "primary_hub_dir": primary_hub_dir,
            "active_primary_hubs": active_primary_hubs,
            "active_open_questions_files": active_open_questions,
            "limits": {
                "max_unprocessed": max_unprocessed,
                "max_primary_hubs": max_primary_hubs,
                "max_open_question_files": max_open_questions,
                "lease_minutes": settings["lease_minutes"],
            },
        },
        "backstop_triggered": bool(backstop_reasons),
        "backstop_reasons": backstop_reasons,
        "in_progress": active,
    }
    if args.markdown:
        lines = [
            f"### Corpus Batch Status (`{summary['updated_at']}`)",
            f"- **Total Archived:** {summary['total']} | **Pending:** {counts['pending']} | "
            f"**In Progress:** {counts['in_progress']} | **Extracted:** {counts['extracted']} | "
            f"**Analyzed:** {counts['analyzed']} | **Triaged Skip:** {counts['triaged_skip']} | "
            f"**Scrape Failed:** {counts['scrape_failed']}",
            f"- **KB Health:** Unprocessed (`pending+extracted`): {unprocessed}/{max_unprocessed} | "
            f"Active Hubs (`{primary_hub_dir}`): {active_primary_hubs}/{max_primary_hubs} | "
            f"Open-Question Files: {active_open_questions}/{max_open_questions}",
        ]
        if backstop_reasons:
            lines.append(
                "- **[BACKSTOP: DISCOVERY LOCKED — RUN TRIAGE/DREAM]** "
                + "; ".join(backstop_reasons)
                + " (Owner `inbox/` uploads still ingest immediately as TIER A.)"
            )
        if active:
            lines.append(
                "- **Active Leases:** "
                + ", ".join(f"`{a['id']}` ({a['owner']} until {a['lease_expires_at']})" for a in active)
            )
        print("\n".join(lines))
    else:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


def cmd_sweep_stubs(args):
    LOCAL_DIR.mkdir(exist_ok=True)
    stub_re = re.compile(r"^\s*MOVED\s+TO\s+\[\[([^\]]+)\]\]", re.I | re.M)
    kb_dir = ROOT / "kb"
    with FileLock(ORGANIZER_LOCK, timeout=60):
        md_files = list(kb_dir.rglob("*.md")) if kb_dir.exists() else []
        stubs = {}
        for f in md_files:
            body = f.read_text(encoding="utf-8", errors="replace")
            m = stub_re.search(body)
            if m and len(body.splitlines()) <= 15:
                stubs[f] = m.group(1).strip()

        removed = []
        blocked = []
        for stub_path, target in stubs.items():
            stem = stub_path.stem
            inbound = []
            for other in md_files:
                if other == stub_path:
                    continue
                txt = other.read_text(encoding="utf-8", errors="replace")
                if f"[[{stem}]]" in txt or f"[[{stub_path.relative_to(kb_dir).with_suffix('').as_posix()}]]" in txt:
                    inbound.append(other.relative_to(ROOT).as_posix())
            if inbound:
                blocked.append({"stub": stub_path.relative_to(ROOT).as_posix(), "target": target, "inbound": inbound})
            else:
                if args.apply:
                    stub_path.unlink()
                removed.append(stub_path.relative_to(ROOT).as_posix())

    print(json.dumps({"applied": args.apply, "swept": removed, "blocked_by_inbound_links": blocked}, indent=2))
    return 0


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)

    sp_sync = sub.add_parser("sync", help="Sync raw/sources.jsonl and unlock expired leases")
    sp_sync.add_argument("--lease-minutes", type=int, default=None)
    sp_sync.set_defaults(func=cmd_sync)

    sp_next = sub.add_parser("next", help="Get (and optionally claim) next ~120 KB pending batch")
    sp_next.add_argument("--claim", action="store_true", help="Atomically claim returned batch as in_progress")
    sp_next.add_argument("--owner", help="Handle claiming the batch (required with --claim)")
    sp_next.add_argument("--max-bytes", type=int, default=DEFAULT_MAX_BYTES)
    sp_next.add_argument("--max-sources", type=int, default=8)
    sp_next.add_argument("--lease-minutes", type=int, default=None)
    sp_next.set_defaults(func=cmd_next)

    sp_done = sub.add_parser("complete", help="Mark sources extracted, analyzed, triaged_skip, or scrape_failed")
    sp_done.add_argument("source_ids", nargs="+", help="SRC-xxxx identifiers")
    sp_done.add_argument("--stage", choices=TERMINAL_STATUSES, default="extracted")
    sp_done.add_argument("--owner", help="Optional handle recording completion")
    sp_done.add_argument("--reason", help="Optional reason (used with --stage triaged_skip or scrape_failed)")
    sp_done.set_defaults(func=cmd_complete)

    sp_stat = sub.add_parser("status", help="Show batch ledger summary")
    sp_stat.add_argument("--markdown", action="store_true", help="Format summary as Markdown")
    sp_stat.set_defaults(func=cmd_status)

    sp_sweep = sub.add_parser("sweep-stubs", help="Remove MOVED TO [[slug]] stubs once inbound links are repointed")
    sp_sweep.add_argument("--apply", action="store_true", help="Delete verified unreferenced stubs")
    sp_sweep.set_defaults(func=cmd_sweep_stubs)

    args = p.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
