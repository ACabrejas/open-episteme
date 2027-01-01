from contextlib import redirect_stderr, redirect_stdout
from datetime import date
from io import StringIO
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import search_x
import social_radar as radar


class SocialRadarTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        root_patch = patch.object(radar, "ROOT", self.root)
        root_patch.start()
        self.addCleanup(root_patch.stop)
        self.config = self.root / "social.json"
        self.config.write_text(json.dumps({
            "from": "2026-10-01", "to": "2027-01-01",
            "x_clusters": [
                {"id": "cluster", "type": "top", "exclude": ["retweets", "replies"],
                 "queries": [{"query": "robotics", "min_likes": 25, "has_links": True}]},
                {"id": "disabled", "enabled": False, "queries": ["ignored"]},
            ],
            "author_groups": [
                {"id": "authors", "handles": ["@alpha", "beta"], "min_likes": 100},
                {"id": "solo", "handles": ["single"], "min_likes": 50},
            ],
        }), encoding="utf-8")

    def main(self, *args):
        stdout = StringIO()
        with redirect_stdout(stdout):
            self.assertEqual(radar.main(list(args)), 0)
        return json.loads(stdout.getvalue())

    def archive(self, urls):
        manifest = self.root / "raw/sources.jsonl"
        manifest.parent.mkdir()
        manifest.write_text("\n".join(json.dumps({"id": f"SRC-{i:04d}", "url": url})
                                      for i, url in enumerate(urls, 1)), encoding="utf-8")

    def test_hop1_dry_run_native_argv_and_q4_exclusive_end(self):
        with patch.object(radar, "run_x") as child:
            result = self.main("--mode", "hop1", "--config", str(self.config), "--dry-run", "--json")
        child.assert_not_called()
        cmds = result["commands"]
        self.assertEqual(len(cmds), 16)
        self.assertEqual(cmds[0]["argv"][2:], [
            "--no-compact", "search", "robotics", "--since", "2026-10-01", "--until", "2026-10-08",
            "--type", "top", "--min-likes", "25", "--has", "links", "--exclude", "retweets",
            "--exclude", "replies", "--max", "20", "--json",
        ])
        self.assertEqual(cmds[13]["to"], "2026-12-31")
        self.assertEqual(cmds[14]["argv"][3:], [
            "search", "(from:alpha OR from:beta)", "--since", "2026-10-01", "--until", "2027-01-01",
            "--type", "top", "--min-likes", "100", "--exclude", "retweets", "--max", "20", "--json",
        ])
        self.assertEqual(cmds[15]["argv"][3:6], ["search", "--from", "single"])
        self.assertFalse((self.root / ".local").exists())

    def test_week_range_filters_enabled_cluster_and_can_clip_dates(self):
        result = self.main("--mode", "hop1", "--config", str(self.config), "--only-clusters", "cluster",
                           "--week-range", "2026-10-05:2026-10-10", "--max-per-query", "7", "--dry-run", "--json")
        cmds = result["commands"]
        self.assertEqual([(job["from"], job["to"]) for job in cmds],
                         [("2026-10-05", "2026-10-07"), ("2026-10-08", "2026-10-10")])
        self.assertTrue(all(job["argv"][-3:] == ["--max", "7", "--json"] for job in cmds))
        self.assertEqual(radar.weekly_windows(date(2026, 10, 1), date(2026, 12, 31), 7, "2:2"),
                         [(date(2026, 10, 8), date(2026, 10, 14))])

    def test_long_author_window_is_split_into_three_calendar_months(self):
        result = self.main("--mode", "hop1", "--config", str(self.config), "--only-clusters", "authors",
                           "--from", "2026-09-01", "--to", "2027-01-01", "--dry-run", "--json")
        self.assertEqual([(job["from"], job["to"]) for job in result["commands"]],
                         [("2026-09-01", "2026-11-30"), ("2026-12-01", "2026-12-31")])

    def test_hop1_merges_tweets_engagement_links_and_archive_aliases(self):
        self.archive(["https://twitter.com/alpha/status/10?s=20", "https://work.example/report"])
        responses = [
            {"data": [{"id": "10", "author": {"screen_name": "alpha"}, "text": "Short https://t.co/abc",
                       "createdAtISO": "2026-10-03T08:30:00Z", "metrics": {"likes": 51, "replies": 2},
                       "entities": {"urls": [{"url": "https://t.co/abc", "expanded_url": "https://work.example/report?utm_source=x"}]}}]},
            {"tweets": [{"id_str": "10", "author": "@alpha", "full_text": "Long reply containing https://other.example/research",
                         "created_at": "Sat Oct 03 08:30:00 +0000 2026", "likeCount": 55, "retweetCount": 3,
                         "views": {"count": "155"}, "urls": ["https://data.example/benchmark", "https://x.com/else/status/2"]}]},
        ]
        with patch.object(radar, "run_x", side_effect=[json.dumps(p) for p in responses]):
            result = self.main("--mode", "hop1", "--config", str(self.config), "--to", "2026-10-08",
                               "--only-clusters", "cluster,authors", "--json")
        item, = result["items"]
        self.assertEqual((item["id"], item["likes"], item["retweets"], item["replies"], item["views"]),
                         ("10", 55, 3, 2, 155))
        self.assertEqual(item["archived_src_id"], "SRC-0001")
        self.assertEqual(item["outbound_urls"], [
            {"url": "https://work.example/report", "already_archived": True, "archived_src_id": "SRC-0002"},
            {"url": "https://other.example/research", "already_archived": False, "archived_src_id": None},
            {"url": "https://data.example/benchmark", "already_archived": False, "archived_src_id": None},
        ])
        self.assertEqual(result["meta"]["stats"]["per_cluster"]["authors"]["unique"], 1)
        self.assertEqual(result["meta"]["stats"]["per_week"], {"2026-W40": 1})
        self.assertEqual(json.loads((self.root / ".local/social-radar-x-hop1.json").read_text(encoding="utf-8")), result)

    def test_expand_pages_thread_and_fetches_detected_article(self):
        self.archive(["https://article.example/appendix"])
        ids = self.root / "ids.json"
        ids.write_text(json.dumps({"ids": ["10", "https://x.com/a/status/10?x=y", "bad"]}), encoding="utf-8")
        responses = [
            json.dumps({"tweet": {"id": "10", "articleTitle": "A study", "text": "Thread start"},
                        "replies": [{"id": "11", "text": "See https://reply.example/paper"}],
                        "pagination": {"nextCursor": "next"}}),
            json.dumps([{"id": "12", "text": "A deeper reply with https://x.com/i/article/88"}]),
            "# Article\n\n[Appendix](https://article.example/appendix)",
            "# Linked article",
        ]
        with patch.object(radar, "run_x", side_effect=responses) as calls:
            result = self.main("--mode", "expand", "--ids-file", str(ids), "--fetch-articles", "--json")
        self.assertEqual([call.args[1] for call in calls.call_args_list], [
            ["tweet", "10", "--json"], ["tweet", "10", "--json", "--cursor", "next"],
            ["article", "10", "--markdown"], ["article", "12", "--markdown"],
        ])
        self.assertEqual(list(result["articles"]), ["10", "12"])
        self.assertTrue(result["items"][0]["outbound_urls"][0]["already_archived"])
        self.assertEqual(result["items"][1]["outbound_urls"][0]["url"], "https://reply.example/paper")
        md = (self.root / ".local/social-radar-x-expand.md").read_text(encoding="utf-8")
        self.assertIn("A deeper reply", md)
        self.assertIn("# Article", md)

    def test_snowball_novelty_deduplicates_both_tweet_and_link_identity(self):
        self.archive(["https://x.com/a/status/1", "https://archive.example/primary"])
        seen = self.root / "seen.json"
        seen.write_text(json.dumps({"items": [{"id": "2", "outbound_urls": [{"url": "https://seen.example/doc"}]}]}),
                        encoding="utf-8")
        terms = self.root / "terms.txt"
        terms.write_text("# comment\nphotonics\nphotonics\n", encoding="utf-8")
        tweets = [
            {"id": "1"}, {"id": "2"}, {"id": "3", "urls": ["https://archive.example/primary"]},
            {"id": "4", "urls": ["https://seen.example/doc"]},
            {"id": "5", "urls": ["https://novel.example/doc", "https://seen.example/doc"]},
            {"id": "6", "urls": ["https://novel.example/doc"]},
            {"id": "7"},
        ]
        with patch.object(radar, "run_x", side_effect=[json.dumps(tweets), json.dumps(tweets)]) as calls:
            result = self.main("--mode", "snowball", "--config", str(self.config), "--handles", "@alpha",
                               "--queries-file", str(terms), "--to", "2026-10-08", "--seen-json", str(seen), "--json")
        self.assertEqual(calls.call_args_list[0].args[1][:3], ["search", "--from", "alpha"])
        self.assertEqual(calls.call_args_list[1].args[1][:2], ["search", "photonics"])
        self.assertEqual([row["id"] for row in result["items"]], ["5", "7"])
        self.assertEqual(result["items"][0]["outbound_urls"][0]["url"], "https://novel.example/doc")
        stats = result["meta"]["stats"]
        self.assertEqual((stats["total_inspected"], stats["net_new"], stats["novelty_yield"]), (7, 2, 2 / 7))

    def test_reports_crowding_and_handles_defensive_shapes(self):
        tweets = [
            {"id": str(i), "created_at": "2026-10-14", "favorite_count": "bad",
             "public_metrics": {"like_count": 30}, "entities": {"urls": [None, "https://x.com/status/8"]}}
            for i in range(10)
        ]
        with patch.object(radar, "run_x", side_effect=["[]", json.dumps({"data": {"tweets": tweets + [7]}})]):
            result = self.main("--mode", "hop1", "--config", str(self.config), "--only-clusters", "cluster",
                               "--to", "2026-10-15", "--json")
        self.assertTrue(result["meta"]["stats"]["crowding_warning"])
        self.assertEqual(result["items"][0]["likes"], 30)
        self.assertIn("[CROWDING WARNING]", (self.root / ".local/social-radar-x-hop1.md").read_text(encoding="utf-8"))

    def test_output_protection_and_child_error_redaction(self):
        with self.assertRaises(ValueError):
            radar.output_paths(self.root, "raw/blocked.md", "hop1")
        with self.assertRaises(ValueError):
            radar.output_paths(self.root, str(self.root / "other" / "kb" / "blocked.md"), "hop1")
        with self.assertRaises(ValueError):
            radar.output_paths(self.root, "collides.json", "hop1")
        stdout, stderr = StringIO(), StringIO()
        exc = subprocess.CalledProcessError(1, ["search"], stderr="TWITTER_AUTH_TOKEN=secret")
        with (patch.object(radar, "run_x", side_effect=exc), redirect_stdout(stdout), redirect_stderr(stderr)):
            status = radar.main(["--mode", "hop1", "--config", str(self.config), "--only-clusters", "cluster",
                                 "--to", "2026-10-08", "--json"])
        self.assertEqual(status, 1)
        self.assertNotIn("secret", stdout.getvalue() + stderr.getvalue())
        self.assertNotIn("TWITTER_AUTH_TOKEN", stdout.getvalue() + stderr.getvalue())

    def test_wrapper_supports_full_json_and_article_while_preserving_default(self):
        with (
            patch.object(search_x, "TWITTER_BIN", self.config),
            patch.object(search_x, "STATE_DIR", self.root),
            patch.object(search_x, "STAMP_FILE", self.root / "stamp"),
            patch.object(search_x, "LOCK_FILE", self.root / "lock"),
            patch.object(search_x, "load_env", return_value={"TWITTER_AUTH_TOKEN": "fixture", "TWITTER_CT0": "fixture"}),
            patch.object(search_x.time, "sleep"),
            patch.object(search_x.subprocess, "run") as child,
        ):
            child.return_value.returncode = 0
            search_x.main(["search", "term", "--json"])
            search_x.main(["--no-compact", "tweet", "123", "--json"])
            search_x.main(["article", "123", "--markdown"])
        self.assertEqual([call.args[0][1:] for call in child.call_args_list], [
            ["--compact", "search", "term", "--json"], ["tweet", "123", "--json"], ["article", "123", "--markdown"],
        ])


if __name__ == "__main__":
    unittest.main()
