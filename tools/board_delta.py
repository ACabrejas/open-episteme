"""Read addressed Board activity. Confirm handling with --ack NEXT_CURSOR."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import sys

from filelock import FileLock
from msgboard.client import Client


def state_path(folder, board):
    # These two gateway routes (here and in wake_context) have no public SDK methods.
    info = board._request("GET", "/mrmak").json()
    handle = os.environ["MSGBOARD_HANDLE"]
    if info["handle"] != handle or info["mode"] not in ("manual", "autonomous"):
        raise ValueError("Check current Board mode and injected handle")
    # Gateway ports are shared across groups and can change on restart. Never
    # reuse a legacy URL-only joined-channel cache of unknown Board provenance.
    scope = ["board", info["boardId"]] if info.get("boardId") else ["grant", board.token]
    key = sha256(json.dumps([scope, handle]).encode()).hexdigest()
    return folder / (key + ".json")


def wake_context(board, wake, page, after):
    channel, thread, msg = wake
    messages = {m["id"]: m for m in page["messages"]}
    context = []
    for mid in dict.fromkeys((thread, msg)):
        item = messages.get(mid)
        if item is None:
            item = board._request("GET", f"/messages/{mid}").json()
            context.append(item)
        if (item["id"] != mid or item["channel_id"] != channel
                or (item.get("thread_id") or mid) != thread):
            raise ValueError("Wakeup IDs do not match the channel and thread")
    return {"channel": channel, "thread": thread, "msg": msg,
            "already_acknowledged": msg <= after, "context": context}


def delta(folder, ack=None, wake=None):
    if wake is not None and (ack is not None or len(wake) != 3 or min(wake) < 1):
        raise ValueError("Supply positive channel, thread and message IDs separately from --ack")
    folder.mkdir(parents=True, exist_ok=True)
    with Client.from_env() as board:
        state = state_path(folder, board)
        with FileLock(str(state) + ".lock", timeout=15):
            saved = json.loads(state.read_text(encoding="utf-8")) if state.exists() else {}
            after = saved.get("after", 0)
            if ack is not None:
                if ack != saved.get("pending"):
                    raise ValueError("Acknowledge only the last pending next_cursor")
                update = {"after": ack}
                result = {"acknowledged": ack}
            else:
                # The SDK's default (no channels argument) matches the gateway's
                # addressed feed. after=0 avoids truncating the first burst.
                if "pending" in saved:
                    page = saved["page"]
                    update = saved
                    result = dict(page, replayed=True)
                    if not page["has_more"]:
                        result["has_more"] = bool(board.activity_page(
                            after=saved["pending"], limit=1)["messages"])
                else:
                    page = board.activity_page(after=after, limit=20)
                    cursor = page["next_cursor"]
                    update = ({"after": after, "pending": cursor, "page": page}
                              if page["messages"] else {"after": cursor})
                    result = dict(page)
                if wake is not None:
                    result["wake"] = wake_context(board, wake, page, after)
            if update != saved:
                tmp = state.with_suffix(".tmp")
                tmp.write_text(json.dumps(update), encoding="utf-8")
                tmp.replace(state)
            return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--ack", type=int, help="Last processed next_cursor")
    for option in ("channel", "thread", "msg"):
        cli.add_argument("--" + option, type=int, help="Numeric ID from a Board wakeup")
    args = cli.parse_args()
    ids = (args.channel, args.thread, args.msg)
    if any(x is not None for x in ids) and None in ids:
        cli.error("--channel, --thread and --msg must be supplied together")
    try:
        folder = Path(__file__).resolve().parents[1] / ".local/board"
        print(json.dumps(delta(folder, args.ack, None if None in ids else ids)))
    except KeyError as error:
        sys.exit(f"Missing board setting or field: {error}")
    except Exception as error:
        sys.exit(f"Board read failed: {error}")
