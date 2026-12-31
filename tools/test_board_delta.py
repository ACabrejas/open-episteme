"""Offline SDK contract and cursor checks. Run python -m unittest discover -s tools."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import httpx
try:
    from msgboard.client import Client
    from board_delta import delta
    HAS_MSGBOARD = True
except ImportError:
    Client = None
    delta = None
    HAS_MSGBOARD = False


@unittest.skipUnless(HAS_MSGBOARD, "optional msgboard dependency not installed")
class BoardDeltaTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        env = patch.dict(os.environ, {"MSGBOARD_URL": "http://localhost:9001",
                                      "MSGBOARD_HANDLE": "lead", "MSGBOARD_TOKEN": "fake-secret"},
                         clear=True)
        env.start()
        self.addCleanup(env.stop)
        self.info = {"boardId": "A", "handle": "lead", "mode": "autonomous"}
        self.pages = []
        self.reads = []
        original = Client.from_env
        factory = patch.object(Client, "from_env", side_effect=lambda:
                               original(transport=httpx.MockTransport(self.respond)))
        factory.start()
        self.addCleanup(factory.stop)

    def respond(self, request):
        self.assertEqual(request.method, "GET")
        self.assertEqual(request.headers["Authorization"], "Bearer " + os.environ["MSGBOARD_TOKEN"])
        path = request.url.path
        if path == "/v1/mrmak":
            body = self.info
        elif path == "/v1/activity":
            params = request.url.params
            self.assertNotIn("channels", params)
            self.reads.append((int(params["after"]), int(params["limit"])))
            body = self.pages.pop(0)
        elif path.startswith("/v1/messages/"):
            body = self.item(int(path.rsplit("/", 1)[1]))
        else:
            self.fail(path)
        return httpx.Response(200, json=body)

    @staticmethod
    def item(mid):
        return {"id": mid, "channel_id": 2, "thread_id": 3 if mid != 3 else None}

    def page(self, cursor, *ids):
        self.pages.append({"messages": [self.item(mid) for mid in ids],
                           "next_cursor": cursor, "has_more": False})

    def test_interrupted_turn_then_newer_wakeup(self):
        self.page(7, 5)
        first = delta(self.folder)
        self.page(10, 9)
        replay = delta(self.folder, wake=(2, 3, 9))
        self.assertTrue(replay["replayed"] and replay["has_more"])
        self.assertEqual(replay["messages"], first["messages"])
        self.assertEqual(replay["wake"]["context"], [self.item(3), self.item(9)])
        self.assertFalse(replay["wake"]["already_acknowledged"])
        with self.assertRaises(ValueError):
            delta(self.folder, ack=9)
        delta(self.folder, ack=7)
        self.page(10, 9)
        self.assertEqual(delta(self.folder, wake=(2, 3, 9))["wake"]["context"], [self.item(3)])
        delta(self.folder, ack=10)
        self.page(11)
        self.assertTrue(delta(self.folder, wake=(2, 3, 3))["wake"]["already_acknowledged"])
        self.page(12)
        delta(self.folder)
        self.assertEqual(self.reads, [(0, 20), (7, 1), (7, 20), (10, 20), (11, 20)])

    def test_scope_and_restart(self):
        self.page(7, 5)
        delta(self.folder)
        self.info["boardId"] = "B"
        self.page(12)
        delta(self.folder)
        self.info["boardId"] = "A"
        os.environ.update(MSGBOARD_TOKEN="renewed", MSGBOARD_URL="http://localhost:9002")
        delta(self.folder, ack=7)
        self.info["handle"] = "other"
        with self.assertRaises(ValueError):
            delta(self.folder)
        os.environ["MSGBOARD_HANDLE"] = "other"
        self.page(20)
        delta(self.folder)
        self.assertEqual(self.reads, [(0, 20)] * 3)

    def test_invalid_wake_preserves_cursor(self):
        self.page(7, 5)
        with self.assertRaises(ValueError):
            delta(self.folder, wake=(4, 3, 5))
        self.page(7, 5)
        delta(self.folder)
        self.assertEqual(self.reads, [(0, 20)] * 2)

    def test_legacy_gateway_isolates_grants(self):
        del self.info["boardId"]
        self.page(7, 5)
        delta(self.folder)
        os.environ["MSGBOARD_TOKEN"] = "another-grant"
        self.page(10)
        delta(self.folder)
        self.assertEqual(self.reads, [(0, 20)] * 2)
        for file in self.folder.glob("*.json"):
            self.assertNotIn("fake-secret", file.read_text())
