"""Use only synthetic HTML. No network or archive writes."""
import unittest
from argparse import Namespace
from unittest.mock import patch

import ingest_source


class GateTests(unittest.TestCase):
    def test_gate_never_reaches_registration(self):
        source = "https://example.invalid/ruling"
        args = Namespace(source=source, url=None, title="Decision", author=None, pub_date=None)
        with (patch.object(ingest_source, "lookup", return_value=None),
              patch.object(ingest_source, "fetch") as fetch,
              patch.object(ingest_source, "register") as register):
            for body in ("This website requires JS enabled and cookies",
                         "This website requires  JavaScript\nenabled and cookies."):
                with self.subTest(body=body):
                    fetch.return_value = (f"<html><body><p>{body}</p></body></html>".encode(), source)
                    with self.assertRaisesRegex(ValueError, "Browser access gate"):
                        ingest_source.ingest(args)
            register.assert_not_called()

    def test_article_quoting_the_notice_is_preserved(self):
        data = (b"<html><body><article><p>This website requires JS enabled and cookies.</p>"
                b"<p>The court explained the notice and published its findings.</p>"
                b"</article></body></html>")
        kind, pages, *_ = ingest_source.convert(data, "https://example.invalid/report")
        self.assertEqual(kind, "html")
        self.assertIn("published its findings", pages[0])

    def test_interstitial_at_resolved_pdf_path_is_not_registered(self):
        body = (b"<html><head><title>Making sure you're not a bot!</title></head>"
                b"<body><p>Placeholder content in place of a document.</p></body></html>")
        source = "https://example.invalid/open"
        resolved = source + "/paper.PDF?download=1"
        args = Namespace(source=source, url=None, title="Paper", author=None, pub_date=None)
        with (patch.object(ingest_source, "lookup", return_value=None),
              patch.object(ingest_source, "fetch", return_value=(body, resolved)),
              patch.object(ingest_source, "register") as register):
            with self.assertRaisesRegex(ValueError, "Browser access gate"):
                ingest_source.ingest(args)
            register.assert_not_called()
        self.assertEqual(ingest_source.convert(body, source)[0], "html")
        article = body.replace(b"Making sure you're not a bot!", b"Published summary")
        self.assertEqual(ingest_source.convert(article, resolved)[0], "html")

    def test_trial_offer_requires_both_markers_and_restriction_title(self):
        body = ("<html><head><title>Restriction</title></head><body>"
                "<p>Testez Doctrine gratuitement pendant 7 jours</p>"
                "<p>Inscription en moins d’une minute. Pas de carte de crédit requise.</p>"
                "</body></html>")
        url = "https://example.invalid/ruling"
        with self.assertRaisesRegex(ValueError, "Subscription gate"):
            ingest_source.convert(body.encode(), url)
        for article in (body.replace("Restriction", "Opinion"),
                        body.replace("Testez Doctrine", "Article"),
                        body.replace("Inscription", "Article")):
            with self.subTest(article=article):
                self.assertEqual(ingest_source.convert(article.encode(), url)[0], "html")


if __name__ == "__main__":
    unittest.main()
