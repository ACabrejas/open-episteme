"""Focused unit tests for Open Episteme parameterized tooling."""
from __future__ import annotations

from argparse import Namespace
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import batch_manifest as batches
import check_quotas
import check_readiness
import corpus_health
import init_project
import verify_citations

SCHEMAS_DIR = Path(__file__).resolve().parents[1] / "config"


def _sample_project_config(
    slug: str = "demo-topic",
    approved: bool = True,
    hub_dirs: list[str] | None = None,
    red_team_enabled: bool = True,
    locked: bool = True,
    anti_drift: list[str] | None = None,
) -> dict:
    dirs = hub_dirs if hub_dirs is not None else ["kb/claims", "kb/entities"]
    return {
        "project_slug": slug,
        "title": "Demo Topic Investigation",
        "status": "ready_for_wave_1",
        "language": {
            "working_language": "English",
            "source_languages": ["English"],
            "keep_verbatim_quotes_in_source_language": True,
        },
        "owner_signoff": {
            "approved": approved,
            "approved_at": "2026-12-31T12:00:00Z" if approved else None,
            "notes": "Test signoff",
        },
        "scale_profile": "standard_investigation",
        "drafting_gate": {
            "locked": locked,
            "unlock_condition": "Explicit owner command unlocking drafting phase",
        },
        "epistemic_bands": {
            "band1_hard_baseline": True,
            "band2_fast_signals": True,
            "band3_conditioned_forecasts": False,
        },
        "hub_directories": dirs,
        "primary_hub_dir": dirs[0],
        "synthesis_docs": ["notes/CURRENT_BRIEF.md"],
        "backstops": {
            "max_unprocessed": 20,
            "max_primary_hubs": 30,
            "max_open_question_files": 10,
            "max_backlog_items": 15,
            "lease_minutes": 30,
            "ttl_sprints": 2,
        },
        "discovery_tracks": [
            {
                "id": "track-1",
                "name": "Primary Literature",
                "focus": "Core peer-reviewed and institutional findings",
                "require_immediate_domain_hook": True,
            }
        ],
        "anti_drift_reject_examples": anti_drift
        if anti_drift is not None
        else [
            "Reject unrelated historical anecdotes with no causal link",
            "Reject unsourced opinion blogs duplicating press releases",
        ],
        "red_team": {
            "enabled": red_team_enabled,
            "cadence_dreams": 3,
            "persona_file": "notes/GATEKEEPER_PERSONA.md",
        },
    }


def _sample_runtime_config() -> dict:
    def binding(name: str) -> dict:
        return {
            "provider": "provider-a",
            "cli_or_runtime": "sample-cli",
            "model": name,
            "delegation_method": "subagent",
            "fallback_model": None,
        }

    return {
        "transport": "standalone_cli",
        "budget_mode": "cli_subscriptions_zero_api",
        "roles": {
            "chief_coordinator": binding("model-coord"),
            "mechanical_workhorse": binding("model-fast"),
            "discovery_multimodal_workhorse": binding("model-multi"),
            "stateless_red_teamer": binding("model-critic"),
        },
    }


def _build_valid_fixture(root: Path, approved: bool = True, red_team_enabled: bool = True) -> None:
    (root / "config").mkdir(parents=True, exist_ok=True)
    for schema_name in ("project.schema.json", "runtime.schema.json"):
        src = SCHEMAS_DIR / schema_name
        if src.exists():
            shutil.copyfile(src, root / "config" / schema_name)

    cfg = _sample_project_config(approved=approved, red_team_enabled=red_team_enabled)
    (root / "config/project.json").write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    (root / "config/runtime.json").write_text(json.dumps(_sample_runtime_config(), indent=2), encoding="utf-8")

    for d in cfg["hub_directories"]:
        (root / d).mkdir(parents=True, exist_ok=True)
    (root / "notes").mkdir(parents=True, exist_ok=True)
    (root / "kb").mkdir(parents=True, exist_ok=True)

    (root / "AGENTS.md").write_text("# Agents\nCompiled instructions.\n", encoding="utf-8")
    (root / "WORKFLOW_SPEC.md").write_text("# Workflow\nCyclic research steps.\n", encoding="utf-8")
    (root / "kb/_schema.md").write_text("# Schema\nNote frontmatter specification.\n", encoding="utf-8")
    (root / "kb/DECISIONS.md").write_text(
        "# Decisions\n- Hard invariant: NO_PREMATURE_DRAFTING remains active.\n", encoding="utf-8"
    )
    (root / "kb/_index.md").write_text("# Index\nCanonical hub listing.\n", encoding="utf-8")
    if red_team_enabled:
        (root / "notes/GATEKEEPER_PERSONA.md").write_text(
            "# Gatekeeper Persona\nEvidence-first skeptical reviewer.\n", encoding="utf-8"
        )


class BatchManifestConfigTests(unittest.TestCase):
    def test_defaults_when_config_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with patch.object(batches, "ROOT", root):
                settings = batches.load_project_settings()
            self.assertEqual(settings["max_unprocessed"], 40)
            self.assertEqual(settings["max_primary_hubs"], 60)
            self.assertEqual(settings["max_open_question_files"], 35)
            self.assertEqual(settings["lease_minutes"], 45)
            self.assertEqual(settings["primary_hub_dir"], "kb/mechanisms")

    def test_custom_project_config_and_dynamic_backstop(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "config").mkdir()
            cfg = _sample_project_config(hub_dirs=["kb/hypotheses_hub", "kb/actors"])
            cfg["primary_hub_dir"] = "kb/hypotheses_hub"
            cfg["backstops"]["max_primary_hubs"] = 2
            cfg["backstops"]["max_unprocessed"] = 5
            cfg["backstops"]["max_open_question_files"] = 1
            cfg["backstops"]["lease_minutes"] = 20
            (root / "config/project.json").write_text(json.dumps(cfg), encoding="utf-8")

            hub_dir = root / "kb/hypotheses_hub"
            hub_dir.mkdir(parents=True)
            for i in range(3):
                (hub_dir / f"h{i}.md").write_text(f"# Hub {i}\n", encoding="utf-8")

            local_dir = root / ".local"
            buf = io.StringIO()
            with patch.multiple(
                batches,
                ROOT=root,
                MANIFEST=root / "raw/sources.jsonl",
                LOCAL_DIR=local_dir,
                LEDGER_PATH=local_dir / "batches.json",
                BATCH_LOCK=local_dir / "batches.lock",
            ):
                settings = batches.load_project_settings()
                self.assertEqual(settings["primary_hub_dir"], "kb/hypotheses_hub")
                self.assertEqual(settings["lease_minutes"], 20)
                with redirect_stdout(buf):
                    rc = batches.cmd_status(Namespace(markdown=False))
                self.assertEqual(rc, 0)
                summary = json.loads(buf.getvalue())
                self.assertTrue(summary["backstop_triggered"])
                self.assertEqual(summary["kb_health"]["primary_hub_dir"], "kb/hypotheses_hub")
                self.assertEqual(summary["kb_health"]["active_primary_hubs"], 3)
                self.assertTrue(any("kb/hypotheses_hub=3 > 2" in r for r in summary["backstop_reasons"]))

                md_buf = io.StringIO()
                with redirect_stdout(md_buf):
                    batches.cmd_status(Namespace(markdown=True))
                md_out = md_buf.getvalue()
                self.assertIn("kb/hypotheses_hub", md_out)
                self.assertNotIn("mechanisms", md_out.lower())

    def test_primary_hub_dir_falls_back_to_first_hub_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "config").mkdir()
            (root / "config/project.json").write_text(
                json.dumps({"hub_directories": ["kb/themes", "kb/datasets"]}),
                encoding="utf-8",
            )
            with patch.object(batches, "ROOT", root):
                settings = batches.load_project_settings()
            self.assertEqual(settings["primary_hub_dir"], "kb/themes")


class VerifyCitationsConfigTests(unittest.TestCase):
    def test_synthesis_docs_and_archive_exclusion(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "config").mkdir()
            (root / "raw/md").mkdir(parents=True)
            (root / "kb/archive").mkdir(parents=True)
            (root / "notes").mkdir(parents=True)
            (root / "deliverables").mkdir(parents=True)

            (root / "config/project.json").write_text(
                json.dumps({"synthesis_docs": ["notes/OVERVIEW.md", "notes/MISSING.md"]}),
                encoding="utf-8",
            )
            (root / "kb/_schema.md").write_text("[SRC-9999, p. 1]\n", encoding="utf-8")
            (root / "kb/SKILL.md").write_text("[SRC-9999, p. 1]\n", encoding="utf-8")
            (root / "kb/archive/old.md").write_text("[SRC-9999, p. 1]\n", encoding="utf-8")
            (root / "kb/active.md").write_text("Active note\n", encoding="utf-8")
            (root / "deliverables/draft.md").write_text("Draft\n", encoding="utf-8")
            (root / "notes/OVERVIEW.md").write_text("Overview\n", encoding="utf-8")

            with patch.object(verify_citations, "ROOT", root):
                files = [p.relative_to(root).as_posix() for p in verify_citations.iter_markdown_files([])]
            self.assertEqual(
                sorted(files),
                ["deliverables/draft.md", "kb/active.md", "notes/OVERVIEW.md"],
            )

    def test_three_band_citation_formats(self):
        manifest = {"SRC-0001": {"id": "SRC-0001", "pages": 3}}
        pages = {
            "SRC-0001": {
                1: "Baseline measured output reached forty units.",
                2: "Early prototype demonstrated faster throughput.",
                3: "Scenario projects doubling within two years.",
            }
        }
        with tempfile.TemporaryDirectory() as tmp:
            note = Path(tmp) / "bands.md"
            note.write_text(
                "\n".join(
                    [
                        "Plain locator [SRC-0001, p. 1]",
                        '[OBSERVED: SRC-0001, p. 1] "Baseline measured output reached forty units."',
                        '[INFERENCE: SIGNAL] Early signal: "Early prototype demonstrated faster throughput." [SRC-0001, p. 2]',
                        '[INFERENCE: FORECAST] Scenario note: "Scenario projects doubling within two years." [SRC-0001, p. 3]',
                        "[INFERENCE: SIGNAL: SRC-0001, p. 2]",
                        "[INFERENCE: FORECAST | SRC-0001, p. 3]",
                    ]
                ),
                encoding="utf-8",
            )
            locs, quotes, errs = verify_citations.verify_file(note, manifest, pages)
        self.assertEqual(locs, 6)
        self.assertEqual(quotes, 3)
        self.assertEqual(errs, [])

    def test_inference_band_catches_invalid_locator_and_quote(self):
        manifest = {"SRC-0001": {"id": "SRC-0001", "pages": 1}}
        pages = {"SRC-0001": {1: "Actual page one statement."}}
        with tempfile.TemporaryDirectory() as tmp:
            note = Path(tmp) / "bad_band.md"
            note.write_text(
                '[INFERENCE: FORECAST] "Completely fabricated quote text" [SRC-0001, p. 1]\n'
                "[INFERENCE: SIGNAL] Out of range [SRC-0001, p. 9]\n",
                encoding="utf-8",
            )
            locs, quotes, errs = verify_citations.verify_file(note, manifest, pages)
        self.assertEqual(locs, 2)
        self.assertEqual(quotes, 1)
        self.assertEqual(len(errs), 2)


class CheckQuotasTests(unittest.TestCase):
    def test_graceful_when_all_clis_absent_and_no_secret_leak(self):
        secret = "SUPER-SECRET-TOKEN-VALUE-12345"
        env = {
            "MSGBOARD_URL": "http://example.invalid:9999",
            "MSGBOARD_TOKEN": secret,
            "MRMAK_GEMINI_CLI": "C:/secret/path/cli.js",
        }
        buf = io.StringIO()
        with (
            patch.dict(os.environ, env, clear=True),
            patch.object(check_quotas.shutil, "which", return_value=None),
            patch.object(sys, "argv", ["check_quotas.py", "--json"]),
            redirect_stdout(buf),
        ):
            rc = check_quotas.main()

        self.assertEqual(rc, 0)
        raw = buf.getvalue()
        self.assertNotIn(secret, raw)
        self.assertNotIn("example.invalid", raw)
        data = json.loads(raw)
        self.assertEqual(set(data["clis"].keys()), {"agy", "codex", "claude", "opencode"})
        self.assertTrue(all(not info["available"] for info in data["clis"].values()))
        self.assertTrue(data["integrations"]["msgboard"]["MSGBOARD_URL_set"])
        self.assertTrue(data["integrations"]["msgboard"]["MSGBOARD_TOKEN_set"])
        self.assertTrue(data["integrations"]["mrmak_cli"]["MRMAK_GEMINI_CLI_set"])
        self.assertFalse(data["integrations"]["mrmak_cli"]["MRMAK_CODEX_CLI_set"])

    def test_mocked_agy_floor_warning_and_local_tz(self):
        now_utc = datetime(2026, 12, 31, 12, 0, tzinfo=timezone.utc)
        reset_iso = (now_utc + timedelta(hours=2)).isoformat().replace("+00:00", "Z")
        agy_payload = {
            "command": {
                "data": {
                    "groups": [
                        {
                            "buckets": [
                                {
                                    "id": "primary-5h",
                                    "window": "5h",
                                    "remaining_fraction": 0.04,
                                    "reset_time": reset_iso,
                                }
                            ]
                        }
                    ]
                }
            }
        }
        mock_proc = Namespace(returncode=0, stdout=json.dumps(agy_payload), stderr="")
        with patch.object(check_quotas.subprocess, "run", return_value=mock_proc):
            q = check_quotas.query_agy_quota("agy", now_utc)
        self.assertTrue(q["ok"])
        self.assertEqual(q["buckets"]["primary-5h"]["remaining_pct"], 4.0)
        summary = check_quotas.summarize(
            {"agy": {"available": True, "version": "1.0", "quota": q}},
            floor_pct=5.0,
            caution_pct=15.0,
        )
        self.assertEqual(summary["quota_telemetry_clis"], ["agy"])
        self.assertTrue(any("at or below floor" in w for w in summary["warnings"]))

    def test_cli_json_skip_live_quota_subprocess(self):
        script = Path(__file__).resolve().parent / "check_quotas.py"
        proc = subprocess.run(
            [sys.executable, str(script), "--json", "--skip-live-quota"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertIn("checked_utc", data)
        self.assertIn("checked_local", data)
        self.assertIn("clis", data)
        self.assertIn("integrations", data)
        self.assertIn("summary", data)


    def test_quota_history_burn_rate_and_unconfirmed_reset(self):
        with tempfile.TemporaryDirectory() as tmp:
            hist_path = Path(tmp) / "quota_history.jsonl"
            reset_old = "2027-01-06T01:48:00Z"
            reset_new = "2027-01-08T02:11:00Z"

            # Record two waves inside the same weekly window (1.5pp burn)
            c1 = {"codex": {"available": True, "quota": {"ok": True, "buckets": {"primary": {"remaining_pct": 20.0, "reset_utc": reset_old, "hours_to_reset": 120.0, "daily_headroom_pp": 4.0}}}}}
            c2 = {"codex": {"available": True, "quota": {"ok": True, "buckets": {"primary": {"remaining_pct": 18.5, "reset_utc": reset_old, "hours_to_reset": 119.0, "daily_headroom_pp": 3.7}}}}}
            check_quotas.record_quota_snapshot(hist_path, "2027-01-01T00:00:00Z", c1, wave_id="wake-1")
            check_quotas.record_quota_snapshot(hist_path, "2027-01-01T01:00:00Z", c2, wave_id="wake-2")

            hist = check_quotas.load_quota_history(hist_path)
            stats_locked = check_quotas.analyze_quota_history(c2, hist)
            self.assertEqual(stats_locked["codex:primary"]["reset_state"], "LOCKED")
            self.assertEqual(stats_locked["codex:primary"]["observed_avg_burn_pp"], 1.5)
            self.assertEqual(stats_locked["codex:primary"]["estimated_waves_remaining"], 12.3)

            # Now simulate sudden 100% jump with rolling 168.0h reset
            c_reset = {"codex": {"available": True, "quota": {"ok": True, "buckets": {"primary": {"remaining_pct": 100.0, "reset_utc": reset_new, "hours_to_reset": 168.0, "daily_headroom_pp": 14.29}}}}}
            stats_reset = check_quotas.analyze_quota_history(c_reset, hist)
            self.assertEqual(stats_reset["codex:primary"]["reset_state"], "RESET_UNCONFIRMED_UNTIL_NEXT_CALL")
            summary = check_quotas.summarize(c_reset, history_stats=stats_reset)
            self.assertTrue(any("RESET_UNCONFIRMED_UNTIL_NEXT_CALL" in w for w in summary["warnings"]))


class CorpusHealthTests(unittest.TestCase):
    def test_detects_band_starvation_host_drift_bloat_staleness_and_schema_drift(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "config").mkdir()
            (root / "kb/sources").mkdir(parents=True)
            (root / "kb/mechanisms").mkdir(parents=True)
            (root / "kb/open_questions").mkdir(parents=True)
            (root / "notes").mkdir()
            (root / "raw").mkdir()

            cfg = _sample_project_config(hub_dirs=["kb/mechanisms", "kb/entities"])
            cfg["epistemic_bands"]["band2_fast_signals"] = True
            cfg["epistemic_bands"]["band3_conditioned_forecasts"] = True
            cfg["epistemic_bands"]["channel_floors"] = {
                "min_t3_fast_signal_pct": 10.0,
                "max_single_host_recent_pct": 40.0,
            }
            cfg["lifecycle"] = {
                "max_hub_kb": 1.0,
                "max_landscape_map_kb": 1.0,
                "max_control_doc_dream_lag": 3,
            }
            (root / "config/project.json").write_text(json.dumps(cfg), encoding="utf-8")

            # 25 sources: 23 T1, 1 legacy 'tier:', 1 T3 (4% < 10% floor)
            for i in range(1, 24):
                (root / f"kb/sources/SRC-{i:04d}-a.md").write_text(
                    "---\nmaturity_tier: T1_OFFICIAL_EMPIRICAL\n---\n", encoding="utf-8"
                )
            (root / "kb/sources/SRC-0024-legacy.md").write_text(
                "---\ntier: T1_OFFICIAL_EMPIRICAL\n---\n", encoding="utf-8"
            )
            (root / "kb/sources/SRC-0025-fast.md").write_text(
                "---\nmaturity_tier: T3_FAST_SIGNAL\n---\n", encoding="utf-8"
            )

            # 25 raw manifest rows: 20 from arxiv.org (80% > 40%)
            rows = []
            for i in range(1, 21):
                rows.append(json.dumps({"id": f"SRC-{i:04d}", "url": f"https://arxiv.org/pdf/2601.{i:05d}"}))
            for i in range(21, 26):
                rows.append(json.dumps({"id": f"SRC-{i:04d}", "url": f"https://example{i}.org/doc.pdf"}))
            (root / "raw/sources.jsonl").write_text("\n".join(rows) + "\n", encoding="utf-8")

            # Oversized hub (>1 KB) with 110 OBSERVED and 0 FORECAST
            obs_block = " ".join(["[OBSERVED: SRC-0001, p. 1]"] * 110) + "\n"
            (root / "kb/mechanisms/big-hub.md").write_text(obs_block, encoding="utf-8")
            (root / "notes/LANDSCAPE_MAP.md").write_text(
                "Dream-10\n" + ("x" * 1500), encoding="utf-8"
            )
            (root / "notes/CURRENT_SYNTHESIS.md").write_text("Dream 10 current state\n", encoding="utf-8")
            (root / "kb/hypotheses.md").write_text("Dream 3 old hypotheses\n", encoding="utf-8")
            (root / "kb/open_questions/_backlog.md").write_text("Dream 2 old backlog\n", encoding="utf-8")
            (root / "kb/escalations.md").write_text("Dream 10 fresh escalations\n", encoding="utf-8")

            rep = corpus_health.analyze_corpus_health(root)
            self.assertEqual(rep["status"], "ACTION_REQUIRED_REBALANCE")
            codes = {a["code"] for a in rep["alerts"]}
            self.assertEqual(
                codes,
                {
                    "SCHEMA_TIER_DRIFT",
                    "BAND2_FAST_SIGNAL_STARVATION",
                    "HOST_CONCENTRATION_DRIFT",
                    "HUB_SIZE_BLOAT",
                    "LANDSCAPE_MAP_BLOAT",
                    "BAND3_FORECAST_STARVATION",
                    "CONTROL_DOC_STALE",
                },
            )


class CheckReadinessTests(unittest.TestCase):
    def test_valid_signed_fixture_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _build_valid_fixture(root, approved=True)
            res = check_readiness.check_readiness(root, allow_unsigned=False)
            self.assertTrue(res["ok"], res["errors"])
            self.assertEqual(res["error_count"], 0)

    def test_unsigned_fails_unless_allowed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _build_valid_fixture(root, approved=False)
            res_strict = check_readiness.check_readiness(root, allow_unsigned=False)
            self.assertFalse(res_strict["ok"])
            self.assertTrue(any("owner_signoff.approved" in e for e in res_strict["errors"]))

            res_unsigned = check_readiness.check_readiness(root, allow_unsigned=True)
            self.assertTrue(res_unsigned["ok"], res_unsigned["errors"])

    def test_non_english_working_language_passes_and_missing_language_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _build_valid_fixture(root, approved=True)
            cfg = json.loads((root / "config/project.json").read_text(encoding="utf-8"))
            cfg["language"] = {
                "working_language": "Spanish",
                "source_languages": ["Spanish", "English", "French"],
                "keep_verbatim_quotes_in_source_language": True,
            }
            (root / "config/project.json").write_text(json.dumps(cfg), encoding="utf-8")
            res_es = check_readiness.check_readiness(root, allow_unsigned=False)
            self.assertTrue(res_es["ok"], res_es["errors"])

            del cfg["language"]
            (root / "config/project.json").write_text(json.dumps(cfg), encoding="utf-8")
            res_missing = check_readiness.check_readiness(root, allow_unsigned=False)
            self.assertFalse(res_missing["ok"])
            self.assertTrue(any("language" in e for e in res_missing["errors"]))

    def test_source_languages_all_relevant_and_optional_news_backquery_gate(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _build_valid_fixture(root, approved=True)
            shutil.copy2(SCHEMAS_DIR / "news_feeds.schema.json", root / "config/news_feeds.schema.json")
            cfg = json.loads((root / "config/project.json").read_text(encoding="utf-8"))
            cfg["language"]["source_languages"] = ["all_relevant"]
            # Disabled news_backquery requires zero config/news_feeds.json
            cfg["news_backquery"] = {"enabled": False}
            (root / "config/project.json").write_text(json.dumps(cfg), encoding="utf-8")
            res_off = check_readiness.check_readiness(root, allow_unsigned=False)
            self.assertTrue(res_off["ok"], res_off["errors"])

            # Enabled news_backquery fails cleanly when config/news_feeds.json is missing
            cfg["news_backquery"] = {
                "enabled": True,
                "config_file": "config/news_feeds.json",
                "lookback_preset": "fast_moving_60_120d",
                "default_lookback_days": 120,
                "enabled_adapters": ["rss", "gnews", "openalex"],
                "max_runs_per_stage": 3,
            }
            (root / "config/project.json").write_text(json.dumps(cfg), encoding="utf-8")
            res_missing = check_readiness.check_readiness(root, allow_unsigned=False)
            self.assertFalse(res_missing["ok"])
            self.assertTrue(any("config/news_feeds.json" in e for e in res_missing["errors"]))

            # Enabled news_backquery fails when 0 feeds/queries are enabled
            empty_feeds = {
                "version": 1,
                "default_lookback_days": 120,
                "enabled_adapters": ["rss"],
                "feeds": [
                    {"id": "disabled-feed", "name": "Disabled", "url": "https://example.org/rss", "lang": "en", "category": "news", "enabled": False}
                ],
            }
            (root / "config/news_feeds.json").write_text(json.dumps(empty_feeds), encoding="utf-8")
            res_empty = check_readiness.check_readiness(root, allow_unsigned=False)
            self.assertFalse(res_empty["ok"])
            self.assertTrue(any("at least 1 enabled entry" in e for e in res_empty["errors"]))

            # Enabled news_backquery passes with valid config/news_feeds.json
            empty_feeds["feeds"][0]["enabled"] = True
            (root / "config/news_feeds.json").write_text(json.dumps(empty_feeds), encoding="utf-8")
            res_on = check_readiness.check_readiness(root, allow_unsigned=False)
            self.assertTrue(res_on["ok"], res_on["errors"])

    def test_detects_placeholders_missing_decision_missing_dir_and_bad_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _build_valid_fixture(root, approved=True)
            cfg = json.loads((root / "config/project.json").read_text(encoding="utf-8"))
            cfg["drafting_gate"]["locked"] = False
            cfg["anti_drift_reject_examples"] = ["only one concrete example here"]
            cfg["discovery_tracks"] = []
            (root / "config/project.json").write_text(json.dumps(cfg), encoding="utf-8")

            rt = json.loads((root / "config/runtime.json").read_text(encoding="utf-8"))
            del rt["roles"]["stateless_red_teamer"]
            (root / "config/runtime.json").write_text(json.dumps(rt), encoding="utf-8")

            (root / "AGENTS.md").write_text("# Agents\nReplace {{PROJECT_NAME}} and <TBD>\n", encoding="utf-8")
            (root / "WORKFLOW_SPEC.md").write_text("# Workflow\nTODO: fill this in\n", encoding="utf-8")
            (root / "kb/DECISIONS.md").write_text("# Decisions\nNo invariant listed.\n", encoding="utf-8")
            shutil.rmtree(root / "kb/entities")
            (root / "notes/GATEKEEPER_PERSONA.md").unlink()

            res = check_readiness.check_readiness(root, allow_unsigned=False)
            self.assertFalse(res["ok"])
            joined = "\n".join(res["errors"])
            for needle in (
                "drafting_gate.locked",
                "anti_drift_reject_examples",
                "discovery_tracks",
                "stateless_red_teamer",
                "{{",
                "TODO:",
                "NO_PREMATURE_DRAFTING",
                "kb/entities",
                "notes/GATEKEEPER_PERSONA.md",
            ):
                self.assertIn(needle, joined)


class InitProjectTests(unittest.TestCase):
    def test_from_config_creates_hubs_bmignore_mcp_and_replaces_placeholder(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "config").mkdir()
            (root / ".agents/skills/research-loop").mkdir(parents=True)
            skill = root / ".agents/skills/research-loop/SKILL.md"
            skill.write_text("Project slug: open-episteme-template\n", encoding="utf-8")

            cfg = _sample_project_config(slug="solar-grid-study", hub_dirs=["kb/grid_nodes", "kb/policies"])
            cfg_path = root / "config/project.json"
            cfg_path.write_text(json.dumps(cfg), encoding="utf-8")

            script = Path(__file__).resolve().parent / "init_project.py"
            proc = subprocess.run(
                [
                    sys.executable,
                    str(script),
                    "--root",
                    str(root),
                    "--from-config",
                    "config/project.json",
                    "--skip-bm-register",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            out = json.loads(proc.stdout)
            self.assertTrue(out["ok"])
            self.assertEqual(out["project"], "solar-grid-study")
            self.assertTrue((root / "kb/grid_nodes").is_dir())
            self.assertTrue((root / "kb/policies").is_dir())
            self.assertTrue((root / "kb/.bmignore").exists())
            self.assertIn("archive/", (root / "kb/.bmignore").read_text(encoding="utf-8"))
            self.assertIn("solar-grid-study", (root / ".codex/config.toml").read_text(encoding="utf-8"))
            self.assertIn("solar-grid-study", (root / ".agents/mcp_config.json").read_text(encoding="utf-8"))
            plugin_mcp = json.loads(
                (root / ".agents/plugins/research-kb/mcp_config.json").read_text(encoding="utf-8")
            )
            self.assertIn(
                str(Path.home()),
                plugin_mcp["mcpServers"]["basic-memory"]["command"],
            )
            self.assertIn("solar-grid-study", skill.read_text(encoding="utf-8"))
            self.assertNotIn("open-episteme-template", skill.read_text(encoding="utf-8"))

    def test_rejects_path_traversal_hub_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.assertRaises(ValueError):
                init_project.init_workspace(
                    root=root,
                    slug="safe-slug",
                    hub_directories=["../escape"],
                    skip_bm_register=True,
                )

    def test_legacy_project_flag_still_works(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            res = init_project.init_workspace(root=root, slug="legacy-slug", skip_bm_register=True)
            self.assertTrue(res["ok"])
            self.assertEqual(res["project"], "legacy-slug")
            self.assertTrue((root / "kb/.bmignore").exists())
            self.assertTrue((root / ".agents/mcp_config.json").exists())


if __name__ == "__main__":
    unittest.main()
