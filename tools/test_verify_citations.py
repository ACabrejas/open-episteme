"""Offline tests for single and grouped W6 references."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from verify_citations import verify_file


class CitationTests(unittest.TestCase):
    def check_note(self, text):
        manifest = {
            "SRC-0001": {"id": "SRC-0001", "pages": 5, "empty_pages": [2]},
            "SRC-0002": {"id": "SRC-0002", "pages": 1},
        }
        pages = {
            "SRC-0001": {1: "First page", 2: "", 3: "Start of span",
                         4: "Fourth page", 5: "Verified final observation"},
            "SRC-0002": {1: "Second independent observation"},
        }
        with TemporaryDirectory() as folder:
            path = Path(folder) / "sample.md"
            path.write_text(text, encoding="utf-8")
            return verify_file(path, manifest, pages)

    def test_existing_locators_and_as_of_dates(self):
        self.assertEqual(self.check_note(
            "[SRC-0001, p. 1] [OBSERVED: SRC-0001, p. 3–4 | 2026-01]"),
            (2, 0, []))

    def test_non_contiguous_pages_do_not_include_empty_gaps(self):
        self.assertEqual(self.check_note(
            '“Verified final observation” [SRC-0001, p. 1, p. 3-4, 5]'),
            (3, 1, []))

    def test_observation_group_with_multiple_sources(self):
        self.assertEqual(self.check_note(
            '"Second independent observation" '
            '[OBSERVED: SRC-0001, p. 1, 3; SRC-0002, p. 1 | 2026-05]'),
            (3, 1, []))

    def test_bad_secondary_references_and_misplaced_quote(self):
        n, quotes, errors = self.check_note(
            '“Verified final observation” [SRC-0001, pp. 1, 2, 6; SRC-0009, p. 1]')
        self.assertEqual((n, quotes), (4, 1))
        for problem in ("empty text layer", "out of range", "Unknown source", "quote not found"):
            self.assertTrue(any(problem in error for error in errors), errors)

    def test_invalid_span_cannot_hide_valid_sibling(self):
        n, _, errors = self.check_note("[SRC-0001, p. 1, typo; bad reference]")
        self.assertEqual(n, 1)
        self.assertEqual(len(errors), 2)

    def test_short_literals_do_not_quote_the_prose_between_them(self):
        self.assertEqual(self.check_note(
            'A `"--"` separator and an empty string `""`. '
            '"Verified final observation" [SRC-0001, p. 3, 5]'), (2, 1, []))
        _, n, errors = self.check_note(
            '"OK" then "An unsupported quotation" [SRC-0001, p. 1]')
        self.assertEqual((n, len(errors)), (1, 1))

    def test_skip_fenced_examples_and_placeholder(self):
        self.assertEqual(self.check_note(
            "```\n[SRC-0001, p. 1, 6]\n```\nTemplate [SRC-0001, p. N]"),
            (0, 0, []))
