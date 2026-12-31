"""Archive one PDF, HTML, or <5 MB tabular/JSON chart-data document. Prints JSON on stdout."""
import argparse
import csv
from datetime import date
import io
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit, unquote

from archive import fetch, lookup, register, url_key

MAX_TABULAR_BYTES = 5 * 1024 * 1024
MD_PREVIEW_BYTES = 120 * 1024


def _convert_tabular(data, kind):
    if len(data) > MAX_TABULAR_BYTES:
        raise ValueError("Tabular/JSON dataset exceeds 5 MB W4 cap; do not archive bulky datasets")
    text = data.decode("utf-8-sig")
    if kind == "json":
        parsed = json.loads(text)
        summary = (f"JSON dataset ({len(data)} bytes, top-level type: {type(parsed).__name__}"
                   + (f", entries: {len(parsed)}" if isinstance(parsed, (list, dict)) else "")
                   + ")")
        pretty = json.dumps(parsed, ensure_ascii=False, indent=2)
        body = pretty if len(pretty.encode("utf-8")) <= MD_PREVIEW_BYTES else (
            pretty[:MD_PREVIEW_BYTES] + "\n... [truncated in md preview; full data in raw/json/]"
        )
        return kind, [f"{summary}\n\n```json\n{body}\n```"], None, None, None
    delim = "\t" if kind == "tsv" else ","
    rows = list(csv.reader(io.StringIO(text), delimiter=delim))
    cols = rows[0] if rows else []
    summary = f"{kind.upper()} chart dataset ({len(data)} bytes, {max(len(rows) - 1, 0)} data rows, columns: {', '.join(cols[:25])})"
    if len(data) <= MD_PREVIEW_BYTES:
        body = text.strip()
    else:
        lines = text.splitlines()
        head = "\n".join(lines[:101])
        tail = "\n".join(lines[-20:])
        body = f"{head}\n... [{len(lines) - 121} middle lines omitted; full file in raw/{kind}/] ...\n{tail}"
    return kind, [f"{summary}\n\n```{kind}\n{body}\n```"], None, None, None


def convert(data, url, name=""):
    if b"%PDF-" in data[:1024]:
        import pymupdf
        import pymupdf4llm
        # The text layer avoids layout model downloads, GPU use and implicit OCR.
        pymupdf4llm.use_layout(False)
        with pymupdf.open(stream=data, filetype="pdf") as doc:
            if doc.needs_pass:
                raise ValueError("Encrypted PDF requires an unlocked local copy")
            # Skip table detection on dense vector art, retaining all page text.
            chunks = pymupdf4llm.to_markdown(doc, page_chunks=True, show_progress=False,
                                            graphics_limit=1500)
            if len(chunks) != len(doc):
                raise ValueError("PDF conversion did not preserve page boundaries")
            pages = [chunk["text"].strip() or doc[i].get_text().strip()
                     for i, chunk in enumerate(chunks)]
            meta = doc.metadata
        if not any(pages):
            raise ValueError("No readable PDF text layer. Supply a searchable PDF.")
        return "pdf", pages, meta["title"], meta["author"], None
    if re.search(br"<(?:!doctype\s+html|html|head|body|article|main|p)(?:\s|>)",
                 data[:65536], re.I):
        import trafilatura
        article = trafilatura.extract(data, url=url, output_format="markdown",
                                      include_comments=False, include_links=True,
                                      include_tables=True, with_metadata=False)
        if not article or not article.strip():
            raise ValueError("No article text extracted from HTML")
        # A successful HTTP response can contain only a browser interstitial.
        # Reject the complete placeholder, not a document quoting that text.
        if re.fullmatch(r"this website requires (?:js|javascript) enabled and cookies[.!]?",
                        " ".join(article.split()), re.IGNORECASE):
            raise ValueError("Browser access gate instead of document text. Stop and follow W3.")
        meta = trafilatura.extract_metadata(trafilatura.load_html(data), default_url=url)
        page_title = " ".join((getattr(meta, "title", None) or "").split())
        if (page_title == "Making sure you're not a bot!"
                and urlsplit(url or "").path.lower().endswith(".pdf")):
            raise ValueError("Browser access gate instead of PDF. Stop and follow W3.")
        if (getattr(meta, "title", "") == "Restriction"
                and re.search(r"Testez Doctrine gratuitement pendant 7 jours", article)
                and re.search(r"Inscription en moins d['’]une minute", article)):
            raise ValueError("Subscription gate instead of document text. Stop and follow W3.")
        return ("html", [article.strip()], getattr(meta, "title", None),
                getattr(meta, "author", None) or getattr(meta, "sitename", None),
                getattr(meta, "date", None))
    ext = Path(name or urlsplit(url or "").path).suffix.lower().lstrip(".")
    if ext in ("csv", "tsv", "json"):
        return _convert_tabular(data, ext)
    stripped = data.lstrip()[:1]
    if stripped in (b"{", b"["):
        try:
            return _convert_tabular(data, "json")
        except Exception:
            pass
    raise ValueError("Unsupported content. Expected PDF, HTML, or <5 MB CSV/TSV/JSON.")


def ingest(args):
    remote = re.match(r"^https?://", args.source, re.I)
    url = url_key(args.url or args.source) if remote or args.url else None
    if url and (record := lookup(url)):
        return record, False
    if remote:
        data, resolved = fetch(args.source)
        name = unquote(Path(urlsplit(resolved).path).name) or resolved
    else:
        path = Path(args.source).resolve(strict=True)
        data, resolved, name = path.read_bytes(), None, path.name
        url = url or path.as_uri()
    if record := lookup(resolved or url, data):
        return record, False
    kind, pages, title, author, published = convert(
        data, resolved or (url if args.url else None), name=name
    )
    title = args.title or title or name
    author = args.author or author or None
    published = args.pub_date or published
    header = f"# {title}\n\nSource: {url}\n\nAuthor/org: {author or 'Unknown'}\n\nPublished: {published or 'Unknown'}"
    parts = [f"<!-- PAGE {n} -->\n[Page {n}]\n\n{text}" for n, text in enumerate(pages, 1)]
    return register(kind, data, "\n\n".join([header] + parts), url=url, title=title,
                    author=author, pub_date=published, resolved_url=resolved,
                    pages=len(pages), empty_pages=[n for n, v in enumerate(pages, 1) if not v])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source", help="Public URL or local PDF/HTML/CSV/TSV/JSON path")
    cli.add_argument("--url", help="Canonical source URL for a downloaded copy")
    cli.add_argument("--title")
    cli.add_argument("--author", "--org", dest="author")
    cli.add_argument("--pub-date", type=lambda s: date.fromisoformat(s).isoformat())
    try:
        row, created = ingest(cli.parse_args())
        print(json.dumps(dict(row, created=created)))
    except Exception as error:
        sys.exit(f"Ingestion failed: {error}")
