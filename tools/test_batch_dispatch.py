"""Exercise interrupted and cross-harness reservations with a private manifest."""
import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

if __package__:
    from . import batch_manifest as batches
else:
    import batch_manifest as batches


class DispatchTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        (root / "note.md").write_bytes(b"ok")
        manifest = root / "sources.jsonl"
        manifest.write_text(json.dumps(dict(id="SRC-0001", title="Example",
                                            md_path="note.md", pages=2, kind="pdf")))
        context = patch.multiple(batches, ROOT=root, MANIFEST=manifest,
                                 utc_now=lambda: datetime(2026, 12, 30, 6, 10, tzinfo=timezone.utc))
        context.start()
        self.addCleanup(context.stop)

    def sync(self, entry):
        ledger = {"sources": {"SRC-0001": entry}}
        return batches.sync_internal(ledger)

    def test_partial_reservation_and_existing_expiry(self):
        for status in (None, "leased", "claimed", "pending"):
            with self.subTest(status=status):
                record = dict(owner="coordinator", worker="example", stage="pending",
                              claimed_at="2026-12-30T06:00:00Z")
                if status:
                    record["status"] = status
                self.sync(record)
                self.assertEqual(record["status"], "in_progress")
                self.assertEqual(record["lease_expires_at"], "2026-12-30T06:45:00+00:00")
                self.assertEqual(record["md_bytes"], 2)
                self.assertEqual(record["title"], "Example")
                self.assertEqual(record["worker"], "example")
                record["lease_expires_at"] = "2026-12-30T06:25:00Z"
                before = record.copy()
                self.sync(record)
                self.assertEqual(record, before)

    def test_old_lease_expires_without_extending_it(self):
        record = dict(status="claimed", owner="chief", updated_at="2026-12-30T04:30:00Z")
        self.assertEqual(self.sync(record)["expired_unlocked"], ["SRC-0001"])
        self.assertIsNone(record["owner"])
        self.sync(record)
        self.assertEqual(record["status"], "pending")

    def test_no_completion_without_readback(self):
        record = dict(stage="analyzed")
        self.sync(record)
        self.assertEqual(record["status"], "pending")
        for status in ("extracted", "analyzed"):
            record = dict(status=status, owner="other")
            self.sync(record)
            self.assertEqual(record["status"], status)
            self.assertEqual(record["owner"], "other")

    def test_unknown_status_is_reported_instead_of_disappearing(self):
        with self.assertRaises(ValueError):
            self.sync(dict(status="unexpected"))

    def test_scrape_failed_is_preserved_separately_from_triaged_skip(self):
        for status in ("triaged_skip", "scrape_failed"):
            with self.subTest(status=status):
                record = dict(status=status, owner="triage-worker", triage_reason="Empty SPA shell")
                self.sync(record)
                self.assertEqual(record["status"], status)
                self.assertIn("scrape_failed", batches.TERMINAL_STATUSES)
