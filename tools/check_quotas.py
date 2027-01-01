#!/usr/bin/env python3
"""Pluggable, model-agnostic CLI environment and quota prober (zero model tokens spent).

Probes installed local CLIs on PATH (`agy`, `codex`, `claude`, `opencode`),
queries live quota telemetry where a documented local CLI endpoint exists,
and reports boolean presence of optional integration environment variables.

Never echoes account IDs, tokens, URLs, paths of secret files, or credentials.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_HISTORY_PATH = ROOT / ".local/quota_history.jsonl"
KNOWN_CLIS = ("agy", "codex", "claude", "opencode")
DEFAULT_FLOOR_PCT = 5.0
DEFAULT_CAUTION_PCT = 15.0
PROBE_TIMEOUT_SEC = 12


def _local_tz():
    return datetime.now().astimezone().tzinfo or timezone.utc


def _fmt_local(dt_utc: datetime | None) -> str:
    if dt_utc is None:
        return "—"
    local_dt = dt_utc.astimezone(_local_tz())
    tz_label = local_dt.tzname() or "UTC"
    return local_dt.strftime(f"%Y-%m-%d %H:%M {tz_label}")


def _parse_iso_utc(raw: str | None) -> datetime | None:
    if not raw:
        return None
    try:
        return datetime.fromisoformat(raw.replace("Z", "+00:00")).astimezone(timezone.utc)
    except Exception:
        return None


def _which_cli(name: str) -> str | None:
    return shutil.which(f"{name}.exe") or shutil.which(name)


def _probe_version(exe: str) -> str | None:
    try:
        proc = subprocess.run(
            [exe, "--version"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
        )
    except Exception:
        return None
    if proc.returncode != 0:
        return None
    text = (proc.stdout or proc.stderr or "").strip().splitlines()
    return text[0][:80] if text else None


def _window_stats(
    remaining_pct: float | None,
    reset_dt: datetime | None,
    now_utc: datetime,
    is_weekly: bool,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    hours_left = (
        max((reset_dt - now_utc).total_seconds() / 3600.0, 0.0)
        if reset_dt is not None
        else None
    )
    days_left = hours_left / 24.0 if hours_left is not None else None
    daily_pp = (
        round(remaining_pct / max(days_left, 0.25), 2)
        if (remaining_pct is not None and days_left is not None and is_weekly)
        else None
    )
    out: dict[str, Any] = {
        "remaining_pct": remaining_pct,
        "reset_utc": reset_dt.isoformat().replace("+00:00", "Z") if reset_dt else None,
        "reset_local": _fmt_local(reset_dt),
        "hours_to_reset": round(hours_left, 2) if hours_left is not None else None,
        "days_to_reset": round(days_left, 2) if days_left is not None else None,
        "daily_headroom_pp": daily_pp,
    }
    if extra:
        out.update(extra)
    return out


def query_agy_quota(exe: str, now_utc: datetime) -> dict[str, Any]:
    try:
        proc = subprocess.run(
            [exe, "usage", "--json"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=PROBE_TIMEOUT_SEC,
        )
    except Exception as exc:
        return {"ok": False, "error": f"agy usage failed: {type(exc).__name__}"}

    if proc.returncode != 0:
        return {"ok": False, "error": f"agy usage exited {proc.returncode}"}
    try:
        payload = json.loads(proc.stdout)
    except Exception:
        return {"ok": False, "error": "invalid JSON from agy usage"}

    buckets: dict[str, dict[str, Any]] = {}
    groups = ((payload.get("command") or {}).get("data") or {}).get("groups") or []
    for grp in groups:
        for b in grp.get("buckets") or []:
            bid = b.get("id")
            if not bid:
                continue
            rem_frac = b.get("remaining_fraction")
            rem_pct = round(float(rem_frac) * 100.0, 1) if rem_frac is not None else None
            reset_dt = _parse_iso_utc(b.get("reset_time"))
            window = b.get("window")
            buckets[bid] = _window_stats(
                rem_pct,
                reset_dt,
                now_utc,
                is_weekly=(window == "weekly"),
                extra={"window": window} if window else None,
            )

    return {"ok": True, "buckets": buckets}


def query_codex_quota(exe: str, now_utc: datetime) -> dict[str, Any]:
    result_box: dict[str, Any] = {}

    def _run_rpc() -> None:
        proc: subprocess.Popen[str] | None = None
        try:
            proc = subprocess.Popen(
                [exe, "app-server", "--listen", "stdio://"],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            assert proc.stdin is not None and proc.stdout is not None

            def send(obj: dict[str, Any]) -> None:
                proc.stdin.write(json.dumps(obj) + "\n")
                proc.stdin.flush()

            send(
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "initialize",
                    "params": {
                        "clientInfo": {"name": "open-episteme-probe", "version": "1.0"},
                        "capabilities": {},
                    },
                }
            )
            init_line = proc.stdout.readline()
            if not init_line:
                result_box["data"] = {"ok": False, "error": "codex app-server closed before initialize"}
                return

            send({"jsonrpc": "2.0", "method": "initialized", "params": {}})
            send({"jsonrpc": "2.0", "id": 2, "method": "account/rateLimits/read", "params": {}})

            rate_resp: dict[str, Any] | None = None
            for _ in range(25):
                line = proc.stdout.readline()
                if not line:
                    break
                try:
                    msg = json.loads(line)
                except Exception:
                    continue
                if msg.get("id") == 2:
                    rate_resp = msg
                    break

            if rate_resp is None:
                result_box["data"] = {"ok": False, "error": "no account/rateLimits/read response"}
                return
            if "error" in rate_resp:
                result_box["data"] = {"ok": False, "error": "codex RPC returned an error"}
                return

            result = rate_resp.get("result") or {}
            rl = result.get("rateLimits") or {}

            def parse_window(win: dict[str, Any] | None) -> dict[str, Any] | None:
                if not win:
                    return None
                used_pct = win.get("usedPercent")
                rem_pct = round(100.0 - float(used_pct), 1) if used_pct is not None else None
                resets_at = win.get("resetsAt")
                reset_dt = (
                    datetime.fromtimestamp(int(resets_at), tz=timezone.utc)
                    if resets_at is not None
                    else None
                )
                dur_mins = win.get("windowDurationMins")
                is_weekly = dur_mins is not None and int(dur_mins) >= 1440
                return _window_stats(
                    rem_pct,
                    reset_dt,
                    now_utc,
                    is_weekly=is_weekly,
                    extra={
                        "used_pct": float(used_pct) if used_pct is not None else None,
                        "window_duration_mins": dur_mins,
                    },
                )

            buckets: dict[str, dict[str, Any]] = {}
            pri = parse_window(rl.get("primary"))
            sec = parse_window(rl.get("secondary"))
            if pri is not None:
                buckets["primary"] = pri
            if sec is not None:
                buckets["secondary"] = sec

            result_box["data"] = {
                "ok": True,
                "plan_type": rl.get("planType"),
                "ordinary_usage_allowed": result.get("ordinaryUsageAllowed"),
                "buckets": buckets,
            }
        except Exception as exc:
            result_box["data"] = {"ok": False, "error": f"codex probe failed: {type(exc).__name__}"}
        finally:
            if proc is not None:
                try:
                    if proc.stdin and not proc.stdin.closed:
                        proc.stdin.close()
                except Exception:
                    pass
                try:
                    proc.terminate()
                    proc.wait(timeout=2)
                except Exception:
                    try:
                        proc.kill()
                    except Exception:
                        pass

    thread = threading.Thread(target=_run_rpc, daemon=True)
    thread.start()
    thread.join(timeout=PROBE_TIMEOUT_SEC)
    if "data" in result_box:
        return result_box["data"]
    return {"ok": False, "error": "codex app-server query timed out"}


def probe_clis(now_utc: datetime, skip_live_quota: bool = False) -> dict[str, dict[str, Any]]:
    results: dict[str, dict[str, Any]] = {}
    for name in KNOWN_CLIS:
        exe = _which_cli(name)
        if not exe:
            results[name] = {
                "available": False,
                "version": None,
                "quota": {"ok": False, "reason": "not found on PATH"},
            }
            continue

        version = _probe_version(exe)
        if skip_live_quota:
            quota: dict[str, Any] = {"ok": False, "reason": "live quota check skipped"}
        elif name == "agy":
            quota = query_agy_quota(exe, now_utc)
        elif name == "codex":
            quota = query_codex_quota(exe, now_utc)
        else:
            quota = {"ok": False, "reason": "no local zero-token quota endpoint for this CLI"}

        results[name] = {
            "available": True,
            "version": version,
            "quota": quota,
        }
    return results


def probe_integrations() -> dict[str, dict[str, bool]]:
    """Return boolean env-var presence only — never echo values or secrets."""
    def _is_set(var: str) -> bool:
        return bool(os.environ.get(var, "").strip())

    return {
        "msgboard": {
            "MSGBOARD_URL_set": _is_set("MSGBOARD_URL"),
            "MSGBOARD_TOKEN_set": _is_set("MSGBOARD_TOKEN"),
        },
        "mrmak_cli": {
            "MRMAK_GEMINI_CLI_set": _is_set("MRMAK_GEMINI_CLI"),
            "MRMAK_CODEX_CLI_set": _is_set("MRMAK_CODEX_CLI"),
        },
    }


def load_quota_history(history_path: Path) -> list[dict[str, Any]]:
    if not history_path.exists() or not history_path.is_file():
        return []
    rows: list[dict[str, Any]] = []
    for line in history_path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
            if isinstance(obj, dict):
                rows.append(obj)
        except Exception:
            continue
    return rows


def record_quota_snapshot(
    history_path: Path,
    checked_utc: str,
    clis: dict[str, dict[str, Any]],
    wave_id: str | None = None,
) -> dict[str, Any]:
    buckets_flat: dict[str, dict[str, Any]] = {}
    for name, info in clis.items():
        q = info.get("quota") or {}
        if not q.get("ok"):
            continue
        for bid, stats in (q.get("buckets") or {}).items():
            buckets_flat[f"{name}:{bid}"] = {
                "remaining_pct": stats.get("remaining_pct"),
                "reset_utc": stats.get("reset_utc"),
                "hours_to_reset": stats.get("hours_to_reset"),
                "daily_headroom_pp": stats.get("daily_headroom_pp"),
            }
    entry: dict[str, Any] = {
        "checked_utc": checked_utc,
        "wave_id": wave_id,
        "buckets": buckets_flat,
    }
    history_path.parent.mkdir(parents=True, exist_ok=True)
    with history_path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, sort_keys=True) + "\n")
    return entry


def analyze_quota_history(
    clis: dict[str, dict[str, Any]],
    history: list[dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    """Compute empirical observed pp/wave burn & detect unconfirmed rolling resets."""
    out: dict[str, dict[str, Any]] = {}
    for name, info in clis.items():
        q = info.get("quota") or {}
        if not q.get("ok"):
            continue
        for bid, stats in (q.get("buckets") or {}).items():
            key = f"{name}:{bid}"
            rem = stats.get("remaining_pct")
            hrs = stats.get("hours_to_reset")
            cur_rst = stats.get("reset_utc")
            is_weekly = stats.get("daily_headroom_pp") is not None

            # Collect matching historical series for this bucket
            pts = [
                (r.get("wave_id"), r["buckets"][key])
                for r in history
                if isinstance(r.get("buckets"), dict) and key in r["buckets"]
            ]

            # Detect rolling unconfirmed reset (e.g., 100% with full 168h rolling reset or >= +30pp jump)
            reset_state = "LOCKED"
            if is_weekly and rem is not None:
                prev_rem = pts[-1][1].get("remaining_pct") if pts else None
                prev_rst = pts[-1][1].get("reset_utc") if pts else None
                if rem >= 99.9 and hrs is not None and hrs >= 167.9:
                    if prev_rst is None or prev_rst != cur_rst:
                        reset_state = "RESET_UNCONFIRMED_UNTIL_NEXT_CALL"
                elif prev_rem is not None and (rem - prev_rem) >= 30.0 and prev_rst != cur_rst:
                    reset_state = "RESET_DETECTED_LOCKED"

            # Empirical positive burn deltas within same reset window (excluding resets)
            deltas: list[float] = []
            wave_deltas: list[float] = []
            for idx in range(1, len(pts)):
                w_prev, p_prev = pts[idx - 1]
                w_cur, p_cur = pts[idx]
                r_prev = p_prev.get("remaining_pct")
                r_cur = p_cur.get("remaining_pct")
                if r_prev is None or r_cur is None:
                    continue
                if p_prev.get("reset_utc") != p_cur.get("reset_utc"):
                    continue
                burn = round(r_prev - r_cur, 2)
                if burn >= 0:
                    deltas.append(burn)
                    if w_cur and w_cur != w_prev:
                        wave_deltas.append(burn)

            avg_burn = round(sum(wave_deltas) / len(wave_deltas), 2) if wave_deltas else (
                round(sum(deltas) / len(deltas), 2) if deltas else None
            )
            est_waves_left = (
                round(rem / avg_burn, 1)
                if (rem is not None and avg_burn is not None and avg_burn > 0.05)
                else None
            )
            out[key] = {
                "reset_state": reset_state,
                "samples": len(pts),
                "observed_avg_burn_pp": avg_burn,
                "estimated_waves_remaining": est_waves_left,
            }
    return out


def summarize(
    clis: dict[str, dict[str, Any]],
    floor_pct: float = DEFAULT_FLOOR_PCT,
    caution_pct: float = DEFAULT_CAUTION_PCT,
    history_stats: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    available_clis = [name for name, info in clis.items() if info.get("available")]
    telemetry_clis: list[str] = []
    warnings: list[str] = []
    low_buckets: list[str] = []
    caution_buckets: list[str] = []

    for name, info in clis.items():
        if not info.get("available"):
            continue
        quota = info.get("quota") or {}
        if quota.get("ok"):
            telemetry_clis.append(name)
            for bid, stats in (quota.get("buckets") or {}).items():
                rem = stats.get("remaining_pct")
                if rem is None:
                    continue
                if rem <= floor_pct:
                    low_buckets.append(f"{name}:{bid} ({rem:.1f}%)")
                    warnings.append(
                        f"{name} bucket '{bid}' is at or below floor ({rem:.1f}% <= {floor_pct:.1f}%); "
                        f"resets {stats.get('reset_local') or 'unknown'}."
                    )
                elif rem <= caution_pct:
                    caution_buckets.append(f"{name}:{bid} ({rem:.1f}%)")
                    warnings.append(
                        f"{name} bucket '{bid}' is in caution range ({rem:.1f}% <= {caution_pct:.1f}%); "
                        f"resets {stats.get('reset_local') or 'unknown'}."
                    )
        elif quota.get("error"):
            warnings.append(f"{name} quota probe failed: {quota['error']}")

    for bkey, hst in (history_stats or {}).items():
        if hst.get("reset_state") == "RESET_UNCONFIRMED_UNTIL_NEXT_CALL":
            warnings.append(
                f"{bkey} reports 100% with a full rolling window (RESET_UNCONFIRMED_UNTIL_NEXT_CALL); "
                "confirm locked reset timestamp after the next live call before heavily rebalancing."
            )

    if not available_clis:
        guidance = "No known agent CLIs detected on PATH; configure runtime bindings manually."
    elif low_buckets:
        guidance = "One or more quota buckets reached the floor threshold; shift work or pause until reset."
    elif caution_buckets:
        guidance = "One or more quota buckets are approaching the floor threshold; prefer lower-cost workhorses."
    elif telemetry_clis:
        guidance = f"Live quota telemetry healthy for: {', '.join(telemetry_clis)}."
    else:
        guidance = "CLIs detected without live quota telemetry; pace work according to configured runtime limits."

    return {
        "available_clis": available_clis,
        "quota_telemetry_clis": telemetry_clis,
        "floor_pct": floor_pct,
        "caution_pct": caution_pct,
        "warnings": warnings,
        "guidance": guidance,
    }


def render_human(report: dict[str, Any]) -> str:
    lines = [
        f"## CLI Environment & Quota Probe (`{report['checked_local']}`)",
        "",
        "| CLI | Available | Version | Quota Telemetry |",
        "|---|---|---|---|",
    ]
    for name, info in report["clis"].items():
        avail = "yes" if info.get("available") else "no"
        ver = info.get("version") or "—"
        quota = info.get("quota") or {}
        if quota.get("ok"):
            parts = []
            for bid, stats in (quota.get("buckets") or {}).items():
                rem = stats.get("remaining_pct")
                rem_s = f"{rem:.1f}%" if rem is not None else "—"
                dpp = stats.get("daily_headroom_pp")
                dpp_s = f" ({dpp:.1f} pp/day)" if dpp is not None else ""
                parts.append(f"{bid}: {rem_s}{dpp_s}")
            q_summary = "; ".join(parts) if parts else "ok (no buckets)"
        else:
            q_summary = quota.get("error") or quota.get("reason") or "—"
        lines.append(f"| {name} | {avail} | {ver} | {q_summary} |")

    integrations = report["integrations"]
    lines.extend(
        [
            "",
            "| Optional Integration | Present |",
            "|---|---|",
            f"| MSGBOARD_URL | {'yes' if integrations['msgboard']['MSGBOARD_URL_set'] else 'no'} |",
            f"| MSGBOARD_TOKEN | {'yes' if integrations['msgboard']['MSGBOARD_TOKEN_set'] else 'no'} |",
            f"| MRMAK_GEMINI_CLI | {'yes' if integrations['mrmak_cli']['MRMAK_GEMINI_CLI_set'] else 'no'} |",
            f"| MRMAK_CODEX_CLI | {'yes' if integrations['mrmak_cli']['MRMAK_CODEX_CLI_set'] else 'no'} |",
        ]
    )

    summary = report["summary"]
    lines.extend(["", f"- **Guidance:** {summary['guidance']}"])
    for w in summary["warnings"]:
        lines.append(f"- **Warning:** {w}")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Probe available agent CLIs, optional integration flags, and live quotas (read-only)."
    )
    parser.add_argument("--json", action="store_true", help="Print structured JSON output.")
    parser.add_argument(
        "--skip-live-quota",
        action="store_true",
        help="Check CLI/env presence only without calling live quota endpoints.",
    )
    parser.add_argument("--floor-pct", type=float, default=DEFAULT_FLOOR_PCT)
    parser.add_argument("--caution-pct", type=float, default=DEFAULT_CAUTION_PCT)
    parser.add_argument(
        "--record-history",
        action="store_true",
        help="Append this snapshot to .local/quota_history.jsonl for empirical burn-rate tracking.",
    )
    parser.add_argument("--wave-id", default=None, help="Optional wave/dream tag when recording history.")
    parser.add_argument("--history-path", default=None, help="Override quota history JSONL path.")
    args = parser.parse_args()

    now_utc = datetime.now(timezone.utc)
    checked_utc = now_utc.isoformat().replace("+00:00", "Z")
    clis = probe_clis(now_utc, skip_live_quota=args.skip_live_quota)
    integrations = probe_integrations()

    hist_path = Path(args.history_path) if args.history_path else DEFAULT_HISTORY_PATH
    history = load_quota_history(hist_path)
    history_stats = analyze_quota_history(clis, history)
    if args.record_history:
        record_quota_snapshot(hist_path, checked_utc, clis, wave_id=args.wave_id)
    summary = summarize(
        clis,
        floor_pct=args.floor_pct,
        caution_pct=args.caution_pct,
        history_stats=history_stats,
    )

    report = {
        "checked_utc": checked_utc,
        "checked_local": _fmt_local(now_utc),
        "clis": clis,
        "integrations": integrations,
        "history_stats": history_stats,
        "summary": summary,
    }
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(render_human(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
