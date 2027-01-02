from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest

import corpus_health as health


class ChannelAuditTests(unittest.TestCase):
    def test_infers_channels_from_hosts_and_manifest_kind(self):
        cases = {
            "x_twitter": [
                {"url": "https://mobile.twitter.com/user/status/123"},
                {"kind": "x", "url": "https://unknown.example/a"},
            ],
            "substack_blog": [
                {"url": "https://writer.substack.com/p/essay"},
                {"url": "https://interconnects.ai/p/notes"},
                {"url": "https://example.com/blog/entry"},
            ],
            "academic_preprint": [
                {"url": "https://dx.example/redirect", "resolved_url": "https://arxiv.org/abs/2026.1"},
                {"url": "https://www.biorxiv.org/content/preprint"},
            ],
            "official_gov_eu": [
                {"url": "https://digital-strategy.ec.europa.eu/library/report"},
                {"url": "https://assets.publishing.service.gov.uk/media/brief"},
            ],
            "code_model_repo": [
                {"url": "https://huggingface.co/org/model"},
                {"url": "https://github.com/org/project"},
            ],
            "news_trade_other": [
                {"url": "https://technews.example/a"},
                {"url": "https://arxiv.org.example/a"},
                {"url": "https://[malformed"},
                {"kind": "pdf"},
            ],
        }
        for channel, rows in cases.items():
            for row in rows:
                with self.subTest(row=row):
                    self.assertEqual(health.infer_channel(row), channel)

    def test_counts_publication_month_and_channel_without_ingestion_date_fallback(self):
        rows = [
            {"url": "https://x.com/author/status/1", "pub_date": "2026-10-12"},
            {"url": "https://x.com/author/status/2", "pub_date": "2026-10"},
            {"url": "https://github.com/org/repo", "pub_date": "2026-11-18T16:30:45Z"},
            {"url": "https://writer.substack.com/p/name", "pub_date": "Mon, 14 Dec 2026 12:00:00 GMT"},
            {"url": None, "pub_date": "2026-02-31", "created_at": "2026-10-10"},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "raw").mkdir()
            (root / "raw/sources.jsonl").write_text(
                "\n".join([*(json.dumps(row) for row in rows), "malformed", "123", ""]), encoding="utf-8-sig"
            )
            stdout = StringIO()
            with redirect_stdout(stdout):
                self.assertEqual(health.main(["--root", tmp, "--channel-audit", "--json"]), 0)
            report = json.loads(stdout.getvalue())
            stdout = StringIO()
            with redirect_stdout(stdout):
                self.assertEqual(health.main(["--root", tmp, "--channel-audit"]), 0)
        self.assertEqual(report["raw_manifest_records"], 5)
        self.assertEqual(report["by_publication_month"], {
            "2026-10": 2, "2026-11": 1, "2026-12": 1, "unknown": 1,
        })
        self.assertEqual(report["by_channel"]["x_twitter"], 2)
        self.assertEqual(report["by_month_and_channel"]["2026-11"]["code_model_repo"], 1)
        self.assertEqual(report["by_channel"]["official_gov_eu"], 0)
        self.assertIn("| 2026-10 | 2 | 2 |", stdout.getvalue())
        self.assertIn("Corpus Portfolio Health & Drift Audit", stdout.getvalue())

    def test_missing_manifest_returns_empty_channel_counts(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = health.analyze_corpus_health(Path(tmp), channel_audit=True)
        self.assertEqual(report["raw_manifest_records"], 0)
        self.assertEqual(report["by_publication_month"], {})
        self.assertEqual(sum(report["by_channel"].values()), 0)
        self.assertIn("0.0%", health.render_channel_audit(report))


class IntegrityAndConservationTests(unittest.TestCase):
    def test_detects_orphans_skipped_hub_refs_and_stale_matrices(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".local").mkdir()
            (root / "kb/mechanisms").mkdir(parents=True)
            (root / "kb/archive/mechanisms").mkdir(parents=True)
            (root / "notes").mkdir()

            ledger = {
                "sources": {
                    "SRC-0001": {"status": "analyzed"},
                    "SRC-0002": {"status": "analyzed"},
                    "SRC-0003": {"status": "analyzed"},
                    "SRC-0004": {"status": "triaged_skip"},
                    "SRC-0005": {"status": "scrape_failed"},
                }
            }
            (root / ".local/batches.json").write_text(json.dumps(ledger), encoding="utf-8")
            (root / "kb/mechanisms/hub-a.md").write_text(
                "Valid [SRC-0001, p. 1] and stale [SRC-0004, p. 1] and failed [SRC-0005, p. 1]\n",
                encoding="utf-8",
            )
            # SRC-0003 preserved in archived legacy hub (should NOT count as orphan)
            (root / "kb/archive/mechanisms/legacy.md").write_text("Legacy [SRC-0003, p. 1]\n", encoding="utf-8")
            (root / "notes/CURRENT_SYNTHESIS.md").write_text("Dream-61 synthesis\n", encoding="utf-8")
            (root / "notes/THEMATIC_SYNTHESIS_MAP.md").write_text("dream_id: Dream-58\n", encoding="utf-8")

            report = health.analyze_corpus_health(root)
            codes = {a["code"] for a in report["alerts"]}
            self.assertIn("ORPHAN_ANALYZED_PRIMARY", codes)
            self.assertIn("HUB_CITES_SKIPPED", codes)
            self.assertIn("STALE_SYNTHESIS_MATRIX", codes)
            self.assertEqual(report["orphan_analyzed_primaries"]["sample"], ["SRC-0002"])
            self.assertEqual(report["hubs_citing_skipped"][0]["skipped_srcs"], ["SRC-0004", "SRC-0005"])

    def test_hub_conservation_cli_pass_fail_and_allow_drop_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".local").mkdir()
            (root / ".local/batches.json").write_text(
                json.dumps({"sources": {"SRC-0001": {"status": "analyzed"}, "SRC-0002": {"status": "analyzed"}, "SRC-0009": {"status": "triaged_skip"}}}),
                encoding="utf-8",
            )
            before = root / "before.md"
            part1 = root / "part1.md"
            part2 = root / "part2.md"
            before.write_text("A [SRC-0001, p. 1] B [SRC-0002, p. 2] C [SRC-0009, p. 1]\n", encoding="utf-8")
            part1.write_text("A [SRC-0001, p. 1]\n", encoding="utf-8")
            part2.write_text("B [SRC-0002, p. 2]\n", encoding="utf-8")

            # Dropping SRC-0009 without --allow-drop-skipped fails
            stdout = StringIO()
            with redirect_stdout(stdout):
                rc_fail = health.main(["--root", tmp, "--check-conservation", "--before-file", "before.md", "--after", "part1.md", "--after", "part2.md", "--json"])
            self.assertEqual(rc_fail, 1)
            self.assertEqual(json.loads(stdout.getvalue())["dropped_srcs"], ["SRC-0009"])

            # With --allow-drop-skipped it passes with 100% valid SRC conservation
            stdout = StringIO()
            with redirect_stdout(stdout):
                rc_pass = health.main(["--root", tmp, "--check-conservation", "--before-file", "before.md", "--after", "part1.md", "--after", "part2.md", "--allow-drop-skipped", "--json"])
            self.assertEqual(rc_pass, 0)
            res = json.loads(stdout.getvalue())
            self.assertTrue(res["ok"])
            self.assertEqual(res["allowed_dropped_srcs"], ["SRC-0009"])

            # Dropping a valid analyzed SRC always fails
            part2.write_text("No citations here\n", encoding="utf-8")
            stdout = StringIO()
            with redirect_stdout(stdout):
                rc_drop_valid = health.main(["--root", tmp, "--check-conservation", "--before-file", "before.md", "--after", "part1.md", "--after", "part2.md", "--allow-drop-skipped", "--json"])
            self.assertEqual(rc_drop_valid, 1)
            self.assertEqual(json.loads(stdout.getvalue())["dropped_srcs"], ["SRC-0002"])


if __name__ == "__main__":
    unittest.main()
