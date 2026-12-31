"""Single append-only archive for documents and public social posts."""
from hashlib import sha256
import json
import os
from pathlib import Path
from urllib.parse import urldefrag, urlsplit

from filelock import FileLock
import httpx

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "raw/sources.jsonl"
MAX_BYTES = 256 * 1024 * 1024


def url_key(value):
    parts = urlsplit(urldefrag(value.strip())[0])
    if parts.scheme not in ("https", "http") or not parts.hostname or parts.username is not None:
        raise ValueError("Expected a public HTTP(S) URL without credentials")
    return parts._replace(netloc=parts.netloc.lower(), path=parts.path or "/").geturl()


def fetch(url, timeout=60):
    with httpx.stream("GET", url_key(url), follow_redirects=True, timeout=timeout,
                      headers={"User-Agent": "ResearchKB/1.0 (public document ingestion)"}) as res:
        res.raise_for_status()
        buf = bytearray()
        for block in res.iter_bytes():
            if len(buf) + len(block) > MAX_BYTES:
                raise ValueError("Download exceeds 256 MiB. Use a local file.")
            buf.extend(block)
        return bytes(buf), url_key(str(res.url))


def lock():
    directory = ROOT / ".local"
    directory.mkdir(exist_ok=True)
    return FileLock(directory / "archive.lock", timeout=120)


def records():
    if MANIFEST.exists():
        with MANIFEST.open(encoding="utf-8") as f:
            for n, line in enumerate(f, 1):
                if not line.endswith("\n"):
                    raise ValueError(f"Incomplete manifest entry on line {n}, refusing to append")
                yield json.loads(line)


def match(rows, urls, digest):
    keys = set(filter(None, urls))
    for row in rows:
        if (digest and row["sha256"] == digest) or keys.intersection(
                (row["url"], row.get("resolved_url"))):
            return row


def lookup(url=None, data=None):
    digest = sha256(data).hexdigest() if data is not None else None
    with lock():
        return match(records(), [url], digest)


def register(kind, data, markdown, *, url, title, author, pub_date, **additional):
    """Deduplicate again under the writer lock. Never overwrite archived files."""
    digest = sha256(data).hexdigest()
    with lock():
        rows = list(records())
        old = match(rows, [url, additional.get("resolved_url")], digest)
        if old:
            return old, False
        seq = 1 + max((int(row["id"].removeprefix("SRC-")) for row in rows), default=0)
        sid = f"SRC-{seq:04d}"
        raw = f"raw/{kind}/{sid}.{'json' if kind == 'x' else kind}"
        md = f"raw/{'x' if kind == 'x' else 'md'}/{sid}.md"
        body = (markdown.rstrip() + "\n").encode()
        row = dict(id=sid, kind=kind, url=url, title=title, author=author,
                   pub_date=pub_date, sha256=digest, raw_path=raw, md_path=md,
                   md_sha256=sha256(body).hexdigest(), **additional)
        line = (json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n").encode()
        paths = [(ROOT / raw, data), (ROOT / md, body)]
        for path, content in paths:
            path.parent.mkdir(parents=True, exist_ok=True)
            # Resume interrupted import only when its existing bytes match exactly.
            if path.exists() and path.read_bytes() != content:
                raise FileExistsError(f"Unregistered content at {path}, refusing to overwrite")
        for path, content in paths:
            if not path.exists():
                with path.open("xb") as f:
                    f.write(content)
                    f.flush()
                    os.fsync(f.fileno())
        with MANIFEST.open("ab") as f:
            f.write(line)
            f.flush()
            os.fsync(f.fileno())
        return row, True
