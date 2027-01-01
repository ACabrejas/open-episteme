"""Offline mocked unit tests for tools/news_backquery.py."""
from __future__ import annotations

from datetime import date
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import MagicMock, patch

import httpx

import news_backquery as nbq


RSS_SAMPLE = b"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>Example Frontier Blog</title>
    <item>
      <title>Lean 4 Formal Proof Milestone</title>
      <link>https://www.example.org/posts/lean-proof/?utm_source=rss&amp;fbclid=abc#top</link>
      <pubDate>Fri, 20 Nov 2026 12:00:00 GMT</pubDate>
      <description>&lt;p&gt;Major formalization milestone in &lt;b&gt;Lean 4&lt;/b&gt;.&lt;/p&gt;</description>
    </item>
    <item>
      <title>Old 2025 Post Outside Window</title>
      <link>https://example.org/posts/old-2025</link>
      <pubDate>Mon, 10 Feb 2025 10:00:00 GMT</pubDate>
      <description>Too old.</description>
    </item>
  </channel>
</rss>
"""

ATOM_SAMPLE = b"""<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>Example Atom Feed</title>
  <entry>
    <title>European Robotics Deployment Update</title>
    <link rel="alternate" href="https://robotics.eu/news/deployment-2026/"/>
    <published>2026-12-15T09:30:00Z</published>
    <summary>Factory uptime telemetry across three plants.</summary>
  </entry>
</feed>
"""

GNEWS_SAMPLE = b"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>Google News Search</title>
    <item>
      <title>Lean 4 Formal Proof Milestone - Example News</title>
      <link>https://news.google.com/rss/articles/CBMiFAKE_CONSENT_REDIRECT</link>
      <pubDate>Sat, 21 Nov 2026 08:00:00 GMT</pubDate>
      <source url="https://www.examplenews.com">Example News</source>
    </item>
    <item>
      <title>EU AI Gigafactories Call Opens - Euractiv</title>
      <link>https://news.google.com/rss/articles/CBMiSECOND_REDIRECT</link>
      <pubDate>Tue, 08 Dec 2026 14:00:00 GMT</pubDate>
      <source url="https://www.euractiv.com">Euractiv</source>
    </item>
  </channel>
</rss>
"""

HN_SAMPLE = {
    "hits": [
        {
            "objectID": "42001",
            "title": "Langlands GL(n) Formalization Drop in Lean 4",
            "url": "https://constantterm.example/langlands-lean",
            "created_at": "2026-12-29T18:00:00Z",
            "points": 412,
            "num_comments": 148,
        },
        {
            "objectID": "42002",
            "title": "Ask HN: Production VLA Uptime Benchmarks",
            "url": None,
            "created_at": "2026-11-10T10:00:00Z",
            "points": 95,
            "num_comments": 60,
        },
    ]
}

OPENALEX_SAMPLE = {
    "results": [
        {
            "display_name": "Autonomous Formal Proof Search at Scale",
            "publication_date": "2026-11-25",
            "doi": "https://doi.org/10.1234/formal.2026.1",
            "open_access": {"is_oa": True, "oa_url": "https://arxiv.org/abs/2611.99999"},
            "primary_location": {
                "landing_page_url": "https://journal.example/paper",
                "source": {"display_name": "Journal of Formalized Math"},
            },
            "cited_by_count": 18,
            "language": "en",
            "abstract_inverted_index": {"Formal": [0], "proof": [1], "scaling": [2], "results.": [3]},
        }
    ]
}

DISCOVER_HTML = b"""<!doctype html>
<html>
<head>
  <link rel="alternate" type="application/rss+xml" title="Blog RSS" href="/blog/rss.xml">
</head>
<body>Hello</body>
</html>
"""


class NewsBackqueryUnitTests(unittest.TestCase):
    def test_canonicalize_url_strips_tracking_www_fragment_and_slash(self):
        self.assertEqual(
            nbq.canonicalize_url("HTTPS://www.Example.org/posts/a/?utm_source=x&fbclid=1&id=9#sec"),
            "https://example.org/posts/a?id=9",
        )
        self.assertIsNone(nbq.canonicalize_url("javascript:alert(1)"))

    def test_parse_rss_and_atom_and_reject_html(self):
        kind_r, items_r = nbq.parse_feed_xml(RSS_SAMPLE)
        self.assertEqual(kind_r, "rss")
        self.assertEqual(len(items_r), 2)
        self.assertIn("Lean 4", items_r[0]["snippet"])
        self.assertNotIn("<b>", items_r[0]["snippet"])

        kind_a, items_a = nbq.parse_feed_xml(ATOM_SAMPLE)
        self.assertEqual(kind_a, "atom")
        self.assertEqual(len(items_a), 1)
        self.assertEqual(items_a[0]["link"], "https://robotics.eu/news/deployment-2026/")

        with self.assertRaises(ValueError):
            nbq.parse_feed_xml(b"<!doctype html><html><body>Consent wall</body></html>")
        with self.assertRaises(ValueError):
            nbq.parse_feed_xml(b"<rss><unclosed></rss>")

    def test_x_compact_and_verbose_payload_parsing(self):
        from_d, to_d = date(2026, 9, 1), date(2027, 1, 1)
        compact = [
            {
                "id": "2135783414573801548",
                "author": "@GoogleAI",
                "text": "Gemini 4 formal math verification milestone",
                "likes": 1287,
                "rts": 150,
                "time": "Dec 23 17:03",
            },
            {
                "id": "2140000000000000001",
                "author": "@LeanFRO",
                "text": "Jan 1 release note",
                "likes": 300,
                "rts": 50,
                "time": "Jan 01 09:00",
            },
        ]
        parsed = nbq.parse_x_json_payload(compact, {"id": "xq1", "category": "math"}, from_d, to_d)
        self.assertEqual(len(parsed), 2)
        self.assertEqual(parsed[0]["date"], date(2026, 12, 23))
        self.assertEqual(parsed[0]["url"], "https://x.com/GoogleAI/status/2135783414573801548")
        self.assertEqual(parsed[0]["url_mode"], "direct")
        self.assertEqual(parsed[1]["date"], date(2027, 1, 1))

        verbose = {
            "tweets": [
                {
                    "id": "999",
                    "author": {"screenName": "MathLab"},
                    "full_text": "Detailed Lean audit thread",
                    "createdAt": "2026-12-30T11:00:00Z",
                    "favoriteCount": 80,
                    "retweetCount": 12,
                }
            ]
        }
        parsed_v = nbq.parse_x_json_payload(verbose, {"id": "xq2"}, from_d, to_d)
        self.assertEqual(len(parsed_v), 1)
        self.assertEqual(parsed_v[0]["date"], date(2026, 12, 30))
        self.assertEqual(parsed_v[0]["url"], "https://x.com/MathLab/status/999")

    def test_end_to_end_adapters_dedup_direct_over_radar_and_archived(self):
        def handler(request: httpx.Request) -> httpx.Response:
            u = str(request.url)
            if u == "https://example.org/feed.xml":
                return httpx.Response(200, content=RSS_SAMPLE)
            if u == "https://robotics.eu/atom.xml":
                return httpx.Response(200, content=ATOM_SAMPLE)
            if u == "https://broken.example/feed.xml":
                return httpx.Response(500, text="Server Error")
            if u.startswith("https://news.google.com/rss/search"):
                return httpx.Response(200, content=GNEWS_SAMPLE)
            if u.startswith("https://hn.algolia.com/api/v1/search"):
                return httpx.Response(200, json=HN_SAMPLE)
            if u.startswith("https://api.openalex.org/works"):
                return httpx.Response(200, json=OPENALEX_SAMPLE)
            return httpx.Response(404)

        cfg = {
            "version": 1,
            "default_lookback_days": 122,
            "enabled_adapters": ["rss", "gnews", "hn", "openalex"],
            "feeds": [
                {"id": "ex-rss", "name": "Example Blog", "url": "https://example.org/feed.xml", "lang": "en", "category": "math", "enabled": True},
                {"id": "robo-atom", "name": "Robotics EU", "url": "https://robotics.eu/atom.xml", "lang": "en", "category": "robotics", "enabled": True},
                {"id": "broken-rss", "name": "Broken Feed", "url": "https://broken.example/feed.xml", "lang": "en", "category": "math", "enabled": True},
            ],
            "queries": [
                {"id": "q-main", "query": "Lean 4 proof", "adapters": ["gnews", "hn", "openalex"], "lang": "en", "category": "math", "min_points": 40, "enabled": True},
            ],
        }

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "raw").mkdir()
            # Pre-archive the Atom URL to verify already_archived tagging
            (root / "raw/sources.jsonl").write_text(
                json.dumps({"id": "SRC-0042", "url": "https://robotics.eu/news/deployment-2026/"}) + "\n",
                encoding="utf-8",
            )
            client = httpx.Client(transport=httpx.MockTransport(handler))
            try:
                emitted, meta = nbq.run_backquery(
                    root,
                    cfg,
                    from_d=date(2026, 9, 1),
                    to_d=date(2027, 1, 1),
                    adapters=["rss", "gnews", "hn", "openalex"],
                    client=client,
                )
            finally:
                client.close()

            # One broken RSS feed logged as warning, did not abort run
            self.assertEqual(len(meta["errors"]), 1)
            self.assertIn("broken-rss", meta["errors"][0])

            # Out-of-window 2025 RSS post dropped
            self.assertEqual(meta["stats"]["dropped_out_of_window"], 1)

            # Fuzzy collapse: RSS "Lean 4 Formal Proof Milestone" + gnews duplicate collapsed to 1 DIRECT item
            lean_matches = [it for it in emitted if "Lean 4 Formal Proof Milestone" in it["title"]]
            self.assertEqual(len(lean_matches), 1)
            self.assertEqual(lean_matches[0]["url_mode"], "direct")
            self.assertEqual(lean_matches[0]["url"], "https://example.org/posts/lean-proof")
            self.assertTrue(any(f.startswith("rss:") for f in lean_matches[0]["found_by"]))
            self.assertTrue(any(f.startswith("gnews:") for f in lean_matches[0]["found_by"]))

            # Remaining gnews item must be radar_only with url=None and zero google redirect exposure
            gnews_only = [it for it in emitted if it["url_mode"] == "radar_only"]
            self.assertEqual(len(gnews_only), 1)
            self.assertIsNone(gnews_only[0]["url"])
            self.assertEqual(gnews_only[0]["publisher_name"], "Euractiv")
            self.assertEqual(gnews_only[0]["publisher_domain"], "euractiv.com")
            self.assertIn("site:euractiv.com", gnews_only[0]["search_hint"])

            # Pre-archived item flagged cleanly
            robo = [it for it in emitted if "European Robotics" in it["title"]][0]
            self.assertTrue(robo["already_archived"])
            self.assertEqual(robo["archived_src_id"], "SRC-0042")

            # OpenAlex abstract reconstructed & oa_url chosen
            oa = [it for it in emitted if it["adapter"] == "openalex"][0]
            self.assertEqual(oa["url"], "https://arxiv.org/abs/2611.99999")
            self.assertIn("Formal proof scaling results.", oa["snippet"])

            # Markdown digest renders without any news.google.com redirect link
            md = nbq.render_markdown_digest(emitted, meta)
            self.assertNotIn("CBMi", md)
            self.assertIn("radar_only", md)
            self.assertIn("[ARCHIVED: SRC-0042]", md)

    def test_rss_keywords_filter_for_broad_outlets(self):
        client = httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(200, content=RSS_SAMPLE)))
        try:
            items, errs = nbq.fetch_rss_feed(
                client,
                {"id": "broad", "name": "Broad", "url": "https://example.org/feed.xml", "keywords": ["lean"]},
            )
            self.assertEqual(errs, [])
            self.assertEqual(len(items), 1)
            self.assertIn("Lean 4", items[0]["title"])
            # Word-boundary guard: "ea" must NOT match "Lean"
            items_nomatch, _ = nbq.fetch_rss_feed(
                client,
                {"id": "broad2", "name": "Broad2", "url": "https://example.org/feed.xml", "keywords": ["ea"]},
            )
            self.assertEqual(len(items_nomatch), 0)
        finally:
            client.close()

    def test_per_source_diversity_cap_and_hide_archived(self):
        raw_items = []
        for i in range(15):
            raw_items.append({
                "date": date(2026, 12, 1 + (i % 20)),
                "title": f"Firehose Daily Item Number {i} Unique Words {i * 7}",
                "url": f"https://firehose.example/post-{i}",
                "url_mode": "direct",
                "publisher_name": "Firehose Daily",
                "publisher_domain": "firehose.example",
                "adapter": "rss",
                "source_key": "rss:firehose",
                "found_by": ["rss:firehose"],
                "category": "news",
                "score_hint": {},
            })
        raw_items.append({
            "date": date(2026, 11, 20),
            "title": "Rare Monthly Substack Deep Analysis",
            "url": "https://rare.substack.com/p/deep",
            "url_mode": "direct",
            "publisher_name": "Rare Substack",
            "publisher_domain": "rare.substack.com",
            "adapter": "rss",
            "source_key": "rss:rare",
            "found_by": ["rss:rare"],
            "category": "essays",
            "score_hint": {},
        })
        archived = {"https://firehose.example/post-0": "SRC-0001"}
        emitted, stats = nbq.filter_dedup_rank(
            raw_items,
            date(2026, 9, 1),
            date(2027, 1, 1),
            archived,
            max_per_source=3,
            max_items=10,
            hide_archived=True,
        )
        self.assertEqual(stats["already_archived_total"], 1)
        self.assertEqual(len([x for x in emitted if x["source_key"] == "rss:firehose"]), 3)
        self.assertEqual(len([x for x in emitted if x["source_key"] == "rss:rare"]), 1)
        self.assertFalse(any(x["already_archived"] for x in emitted))

    def test_validate_feeds_and_discover_feed(self):
        def handler(request: httpx.Request) -> httpx.Response:
            u = str(request.url)
            if u == "https://site.example":
                return httpx.Response(200, content=DISCOVER_HTML, headers={"content-type": "text/html"})
            if u == "https://site.example/blog/rss.xml":
                return httpx.Response(200, content=RSS_SAMPLE)
            if u == "https://stale.example/rss":
                old_rss = b'<rss version="2.0"><channel><item><title>Old</title><link>https://stale.example/1</link><pubDate>Mon, 01 Jan 2024 00:00:00 GMT</pubDate></item></channel></rss>'
                return httpx.Response(200, content=old_rss)
            if u == "https://consent.example/rss":
                return httpx.Response(302, headers={"location": "https://consent.google.com/m"})
            if u.startswith("https://consent.google.com"):
                return httpx.Response(200, content=b"<html>Consent</html>")
            return httpx.Response(404)

        client = httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=True)
        try:
            ok = nbq.validate_single_feed(client, {"id": "f1", "url": "https://site.example/blog/rss.xml"}, today_d=date(2027, 1, 1))
            self.assertEqual(ok["status"], "ok")
            self.assertEqual(ok["item_count"], 2)

            stale = nbq.validate_single_feed(client, {"id": "f2", "url": "https://stale.example/rss"}, today_d=date(2027, 1, 1))
            self.assertEqual(stale["status"], "stale")

            consent = nbq.validate_single_feed(client, {"id": "f3", "url": "https://consent.example/rss"}, today_d=date(2027, 1, 1))
            self.assertEqual(consent["status"], "error")
            self.assertIn("consent", consent["error"].lower())

            discovered = nbq.discover_feeds_for_url(client, "https://site.example")
            self.assertEqual(len(discovered), 1)
            self.assertEqual(discovered[0]["url"], "https://site.example/blog/rss.xml")
        finally:
            client.close()

    def test_since_last_run_only_ids_and_state_persistence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "config").mkdir()
            (root / ".local").mkdir()
            cfg = {
                "version": 1,
                "default_lookback_days": 90,
                "enabled_adapters": ["rss"],
                "feeds": [
                    {"id": "feed-a", "name": "Feed A", "url": "https://a.example/rss", "lang": "en", "category": "a", "enabled": True},
                    {"id": "feed-b", "name": "Feed B", "url": "https://b.example/rss", "lang": "en", "category": "b", "enabled": True},
                ],
            }
            (root / "config/news_feeds.json").write_text(json.dumps(cfg), encoding="utf-8")
            (root / ".local/backquery_state.json").write_text(
                json.dumps({"last_run_at": "2026-12-20T00:00:00Z", "last_to_date": "2026-12-20", "runs": []}),
                encoding="utf-8",
            )

            called_urls: list[str] = []

            def fake_rss(client, feed):
                called_urls.append(feed["id"])
                return ([{
                    "date": date(2026, 12, 22),
                    "title": f"Item from {feed['id']}",
                    "url": f"https://{feed['id']}.example/post",
                    "url_mode": "direct",
                    "publisher_name": feed["name"],
                    "publisher_domain": f"{feed['id']}.example",
                    "search_hint": None,
                    "snippet": "Test",
                    "adapter": "rss",
                    "source_key": f"rss:{feed['id']}",
                    "found_by": [f"rss:{feed['id']}"],
                    "category": feed["category"],
                    "lang": "en",
                    "tier_hint": "T3_FAST_SIGNAL",
                    "score_hint": {},
                }], [])

            with patch.object(nbq, "fetch_rss_feed", side_effect=fake_rss):
                rc = nbq.main([
                    "--root", str(root),
                    "--since-last-run",
                    "--to", "2027-01-01",
                    "--only-ids", "feed-b",
                    "--trigger", "pre_drafting_refresh",
                    "--out", ".local/backquery-test.md",
                ])
            self.assertEqual(rc, 0)
            self.assertEqual(called_urls, ["feed-b"])
            out_json = json.loads((root / ".local/backquery-test.json").read_text(encoding="utf-8"))
            # 2-day overlap from 2026-12-20 -> 2026-12-18
            self.assertEqual(out_json["meta"]["from"], "2026-12-18")
            self.assertEqual(out_json["meta"]["to"], "2027-01-01")
            self.assertEqual(len(out_json["items"]), 1)
            state = json.loads((root / ".local/backquery_state.json").read_text(encoding="utf-8"))
            self.assertEqual(state["last_to_date"], "2027-01-01")
            self.assertEqual(len(state["runs"]), 1)

    def test_x_adapter_skips_cleanly_without_credentials(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "tools").mkdir()
            (root / "tools/search_x.py").write_text("# stub\n", encoding="utf-8")
            with patch.dict("os.environ", {}, clear=True):
                items, errs = nbq.fetch_x_query_sequential(
                    root, {"id": "x1", "query": "Lean 4"}, date(2026, 9, 1), date(2027, 1, 1)
                )
            self.assertEqual(items, [])
            self.assertEqual(len(errs), 1)
            self.assertIn("skipped", errs[0].lower())

    def test_x_adapter_invokes_search_x_sequentially(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "tools").mkdir()
            (root / "tools/search_x.py").write_text("# stub\n", encoding="utf-8")
            (root / ".env").write_text("TWITTER_AUTH_TOKEN=tok\nTWITTER_CT0=ct0\n", encoding="utf-8")
            fake_proc = MagicMock(
                returncode=0,
                stdout=json.dumps([{"id": "123", "author": "@LeanFRO", "text": "Lean update", "likes": 50, "rts": 10, "time": "Nov 21 10:00"}]),
                stderr="",
            )
            with patch.object(subprocess, "run", return_value=fake_proc) as run_mock:
                items, errs = nbq.fetch_x_query_sequential(
                    root, {"id": "x1", "query": "Lean FRO", "category": "math"}, date(2026, 9, 1), date(2027, 1, 1)
                )
            self.assertEqual(errs, [])
            self.assertEqual(len(items), 1)
            self.assertEqual(items[0]["date"], date(2026, 11, 21))
            cmd = run_mock.call_args[0][0]
            self.assertIn("since:2026-09-01 until:2027-01-02", cmd[3])


    def test_sliced_adapters_deduplicate_before_caps_and_cover_window(self):
        start, stop = date(2026, 12, 1), date(2026, 12, 16)

        titles = {"gnews": "Optical electronics capacity", "hn": "Programming language theory",
                  "x": "Warehouse robotics trials", "openalex": "Tax policy and employment"}
        def response(adapter, left):
            row = {
                "date": left, "title": f"{titles[adapter]} ({left})",
                "url": f"https://{adapter}.example/{left}", "url_mode": "direct",
                "source_key": f"{adapter}:q", "adapter": adapter, "found_by": [f"{adapter}:q"],
            }
            return [row, dict(row)], []

        cfg = {"queries": [{"id": "q", "query": "q", "adapters": ["gnews", "hn", "openalex"]}],
               "x_queries": [{"id": "q", "query": "q"}]}
        with tempfile.TemporaryDirectory() as tmp, httpx.Client() as client:
            with (
                patch.object(nbq, "fetch_gnews_query", side_effect=lambda c, q, a, b, loc: response("gnews", a)) as gn,
                patch.object(nbq, "fetch_hn_query", side_effect=lambda c, q, a, b: response("hn", a)) as hn,
                patch.object(nbq, "fetch_x_query_sequential", side_effect=lambda c, q, a, b: response("x", a)) as x,
                patch.object(nbq, "fetch_openalex_query", side_effect=lambda c, q, a, b: response("openalex", a)) as oa,
            ):
                items, meta = nbq.run_backquery(
                    Path(tmp), cfg, from_d=start, to_d=stop, adapters=["gnews", "hn", "x", "openalex"],
                    slice_days=7, max_per_source=2, client=client,
                )
        expected = [(start, date(2026, 12, 7)), (date(2026, 12, 8), date(2026, 12, 14)),
                    (date(2026, 12, 15), stop)]
        for adapter in (gn, hn, x):
            self.assertEqual(sorted(call.args[2:4] for call in adapter.call_args_list), expected)
        self.assertEqual([call.args[2:4] for call in oa.call_args_list], [(start, stop)])
        self.assertEqual(meta["stats"]["raw_total"], 20)
        self.assertEqual(meta["stats"]["deduped_total"], 10)
        self.assertEqual(meta["stats"]["emitted_total"], 7)
        self.assertEqual(len(meta["stats"]["date_buckets"]), 3)
        self.assertEqual(len({x["url"] for x in items}), 7)

    def test_x_slice_override_and_native_flags(self):
        cfg = {"x_queries": [{"id": "q", "query": "topic", "slice_days": 2, "type": "top",
                              "min_likes": 0, "min_retweets": 4, "has_links": True,
                              "exclude": ["retweets", "replies"], "from_users": ["@first", "second"],
                              "max_results": 30}]}
        expected = [
            "search", "topic (from:first OR from:second)", "--since", "2026-10-01", "--until", "2026-10-03",
            "--type", "top", "--min-likes", "0", "--min-retweets", "4", "--has", "links",
            "--exclude", "retweets", "--exclude", "replies", "--max", "30", "--json",
        ]
        with tempfile.TemporaryDirectory() as tmp, httpx.Client() as client:
            root = Path(tmp)
            (root / "tools").mkdir()
            (root / "tools/search_x.py").touch()
            with patch.object(nbq, "_has_x_credentials", return_value=True), patch.object(subprocess, "run") as call:
                call.return_value = MagicMock(returncode=0, stdout="[]")
                nbq.run_backquery(root, cfg, from_d=date(2026, 10, 1), to_d=date(2026, 10, 3),
                                  adapters=["x"], client=client)
            self.assertEqual(call.call_count, 2)
            self.assertEqual(call.call_args_list[0].args[0][2:], expected)
            self.assertEqual(call.call_args_list[1].args[0][4:8], ["--since", "2026-10-03", "--until", "2026-10-04"])

    def test_isolate_cadence_reserves_slow_feed_even_with_many_daily_categories(self):
        rows = [
            {"date": date(2026, 12, 5), "title": f"Daily {i}", "url": f"https://daily.test/{i}",
             "url_mode": "direct", "adapter": "rss", "category": str(i),
             "source_key": f"rss:daily-{i}", "cadence": "daily"}
            for i in range(10)
        ]
        rows.extend([
            {"date": date(2026, 12, 2), "title": "Weekly", "url": "https://weekly.test/w",
             "url_mode": "direct", "adapter": "rss", "category": "0", "source_key": "rss:w", "cadence": "weekly"},
            {"date": date(2026, 12, 1), "title": "Irregular", "url": "https://sporadic.test/i",
             "url_mode": "direct", "adapter": "rss", "category": "0", "source_key": "rss:i"},
        ])
        for limit, expected in [(1, {"Weekly"}), (3, {"Weekly", "Irregular"})]:
            hits, _ = nbq.filter_dedup_rank([dict(row) for row in rows], date(2026, 12, 1), date(2026, 12, 5), {},
                                            max_items=limit, isolate_cadence=True)
            self.assertTrue(expected <= {item["title"] for item in hits})

    def test_crowding_uses_emitted_dates_and_strict_thresholds(self):
        start, end = date(2026, 11, 20), date(2026, 12, 9)
        early, late = {"date": start}, {"date": date(2026, 12, 6)}
        stats = nbq.temporal_stats([early] * 4 + [late] * 6 + [{"date": None}], start, end)
        self.assertEqual(stats["date_buckets"], {"2026-11": 4, "2026-12": 6})
        self.assertEqual(stats["tail_20pct_share"], 0.6)
        self.assertTrue(stats["crowding_warning"])
        self.assertFalse(nbq.temporal_stats([early] * 5 + [late] * 5, start, end)["crowding_warning"])
        self.assertFalse(nbq.temporal_stats([late] * 9, start, end)["crowding_warning"])
        self.assertFalse(nbq.temporal_stats([late] * 10, date(2026, 12, 1), end)["crowding_warning"])
        meta = {"from": str(start), "to": str(end), "generated_at": "", "trigger": "manual",
                "adapters": [], "config": None, "max_per_source": 5, "max_items": 10,
                "stats": {"raw_total": 10, "deduped_total": 10, "already_archived_total": 0,
                          "emitted_total": 10, **stats}}
        md = nbq.render_markdown_digest([], meta)
        self.assertIn("[CROWDING WARNING]", md)
        self.assertIn("--slice-days 14", md)

    def test_cli_rejects_nonpositive_slice_days(self):
        from contextlib import redirect_stderr
        from io import StringIO
        for invalid in ("0", "-2", "1.5"):
            with self.subTest(invalid=invalid), redirect_stderr(StringIO()), self.assertRaises(SystemExit) as exc:
                nbq.main(["--slice-days", invalid])
            self.assertEqual(exc.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
