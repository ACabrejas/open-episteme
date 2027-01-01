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


if __name__ == "__main__":
    unittest.main()
