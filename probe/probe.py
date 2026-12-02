#!/usr/bin/env python3
"""Does a page load IN FULL from this network? One file, no dependencies.

Why: a monitor that reads the status line says «200 OK» for a site whose
connection is cut after the first kilobytes (the «16 KB curtain» some
countries' providers put on a CDN). A browser needs the whole page — the
HTML, the styles, the fonts — so this probe downloads the whole page the way
a browser does: everything from the site's own address over ONE connection,
counting the bytes that really arrived. Then it downloads the largest file
once more over a fresh connection, to see exactly where a cut happens, and
checks a control site that is not behind the same CDN, to tell «this network
is fine, the site is cut» from «this device has no internet».

    python3 probe.py https://example.com [https://another.example ...]
    python3 probe.py --json https://example.com        # one JSON line per site

Run it on a device inside the network you care about (a home computer, a
router, a single-board computer) — a data centre may not be throttled.
Python 3.8+, nothing to install. It sends nothing anywhere: it only
downloads the pages you name and prints what it saw.
"""

import argparse
import gzip
import http.client
import json
import re
import socket
import ssl
import sys
import time
import zlib
from urllib.parse import urljoin, urlsplit

READ_TIMEOUT = 15          # seconds without a single byte = the connection stalled
SITE_BUDGET = 90           # seconds for one site, whatever happens
MAX_ASSETS = 40
MAX_FILE = 5 * 1024 * 1024
CHUNK = 4096
# Sites that are large, not behind a foreign CDN and expected to open anywhere
# in Russia and Central Asia: if none of them loads, the device is offline.
CONTROLS = ("https://yandex.ru/", "https://mail.ru/", "https://vk.com/")
CONTROL_ENOUGH = 32 * 1024
# A page too light to show a cut can carry a file for the probe at this path:
# random bytes, linked from nowhere (the owner puts it there on purpose).
CONTROL_FILE = "/probe-64k.bin"
# A cut is «the curtain» when it falls in this window of bytes received.
CURTAIN = (8 * 1024, 24 * 1024)
USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126 Safari/537.36"
# An attribute value of a bounded length (a page is someone's text: no
# open-ended repeats), then the extension is checked in code.
_REF = re.compile(r"""(?:src|href)\s{0,3}=\s{0,3}["']([^"'<>\s]{1,600})["']""", re.I)
_FILE = (".css", ".js", ".mjs", ".woff", ".woff2", ".ttf", ".png", ".jpg", ".jpeg", ".webp", ".avif", ".svg",
         ".gif", ".ico")


class Fetch:
    """One request's outcome."""

    def __init__(self, url):
        self.url = url
        self.status = None
        self.expected = None       # Content-Length, when the server said it
        self.got = 0               # body bytes that arrived
        self.seconds = 0.0
        self.error = None          # None — complete
        self.body = b""

    @property
    def complete(self):
        return self.error is None

    def as_dict(self):
        return {"url": self.url, "status": self.status, "expected": self.expected, "got": self.got,
                "seconds": round(self.seconds, 2), "error": self.error}


def connect(parts, timeout=None):
    timeout = READ_TIMEOUT if timeout is None else timeout
    if parts.scheme == "https":
        return http.client.HTTPSConnection(parts.hostname, parts.port or 443, timeout=timeout,
                                           context=ssl.create_default_context())
    return http.client.HTTPConnection(parts.hostname, parts.port or 80, timeout=timeout)


def fetch(conn, url, keep=False, deadline=None):
    """GET over the given connection, reading to the end or to the stall."""
    parts = urlsplit(url)
    out = Fetch(url)
    started = time.monotonic()
    try:
        conn.request("GET", (parts.path or "/") + ("?" + parts.query if parts.query else ""), headers={
            "Host": parts.netloc, "User-Agent": USER_AGENT, "Accept": "*/*",
            "Accept-Encoding": "gzip", "Connection": "keep-alive"})
        resp = conn.getresponse()
        out.status = resp.status
        length = resp.getheader("Content-Length")
        out.expected = int(length) if length and length.isdigit() else None
        chunks = []
        while True:
            if deadline is not None and time.monotonic() > deadline:
                out.error = "budget"
                break
            chunk = resp.read1(CHUNK)      # what has arrived, not «wait for a full chunk»: a stall must not hide bytes
            if not chunk:
                break
            out.got += len(chunk)
            if keep:
                chunks.append(chunk)
            if out.got > MAX_FILE:
                out.error = "too large"
                break
        if out.error is None and out.expected is not None and out.got < out.expected:
            out.error = "incomplete"
        if keep and chunks:
            raw = b"".join(chunks)
            encoding = (resp.getheader("Content-Encoding") or "").lower()
            try:
                out.body = gzip.decompress(raw) if encoding == "gzip" else raw
            except (OSError, EOFError, zlib.error):
                out.body = raw
    except socket.timeout:
        out.error = "stalled"
    except http.client.IncompleteRead as e:
        out.got += len(e.partial)
        out.error = "incomplete"
    except (ConnectionError, ssl.SSLError, http.client.HTTPException, OSError) as e:
        out.error = "reset" if isinstance(e, ConnectionError) else type(e).__name__
    out.seconds = time.monotonic() - started
    return out


def assets_of(html, base):
    """The page's own files (same host), in document order, without repeats."""
    host = urlsplit(base).netloc.lower()
    seen, out = set(), []
    for ref in _REF.findall(html.decode("utf-8", "replace")):
        url = urljoin(base, ref.split("#", 1)[0])
        if not urlsplit(url).path.lower().endswith(_FILE):
            continue
        if urlsplit(url).netloc.lower() == host and urlsplit(url).scheme in ("http", "https") and url not in seen:
            seen.add(url)
            out.append(url)
    return out[:MAX_ASSETS]


def load_page(url):
    """The page as a browser loads it: the HTML and its own files over one
    connection. Returns (fetches, bytes over that connection, where it broke)."""
    parts = urlsplit(url)
    deadline = time.monotonic() + SITE_BUDGET
    fetches, total = [], 0
    conn = connect(parts)
    try:
        first = fetch(conn, url, keep=True, deadline=deadline)
        fetches.append(first)
        total += first.got
        if first.status in (301, 302, 303, 307, 308):
            return fetches, total, None
        if not first.complete:
            return fetches, total, first
        for asset in assets_of(first.body, url):
            got = fetch(conn, asset, deadline=deadline)
            fetches.append(got)
            total += got.got
            if not got.complete:
                return fetches, total, got
    finally:
        conn.close()
    return fetches, total, None


def control_ok(controls=CONTROLS):
    """Did any control site deliver CONTROL_ENOUGH bytes? (ok, what was seen)"""
    seen = []
    for url in controls:
        parts = urlsplit(url)
        conn = connect(parts)
        try:
            got = fetch(conn, url, deadline=time.monotonic() + 30)
        finally:
            conn.close()
        seen.append(got.as_dict())
        if got.got >= CONTROL_ENOUGH:
            return True, seen
    return False, seen


def probe(url, controls=CONTROLS):
    """The verdict for one site:
       ok       — the whole page arrived;
       cut      — the connection broke or stalled part-way (bytes say where);
       closed   — nothing arrived at all (no connection, no TLS, no answer);
       small    — it arrived, but the page is too light to show a cut and
                  the site has no control file (CONTROL_FILE);
       offline  — the control sites do not load either: this device's network."""
    started = time.monotonic()
    fetches, total, broke = load_page(url)
    result = {"url": url, "verdict": "ok", "bytes": total, "files": len(fetches),
              "seconds": 0.0, "cut_at": None, "curtain": False, "largest": None,
              "broke_on": broke.as_dict() if broke else None}
    largest = max((f for f in fetches if f.complete and f.status == 200), key=lambda f: f.got, default=None)
    if broke is None and largest is not None and largest.got > CURTAIN[1]:
        # One more look over a fresh connection: a clean measure of a cut.
        parts = urlsplit(largest.url)
        conn = connect(parts)
        try:
            again = fetch(conn, largest.url, deadline=time.monotonic() + 30)
        finally:
            conn.close()
        result["largest"] = again.as_dict()
        if not again.complete:
            broke, total = again, again.got
            result["broke_on"] = again.as_dict()
    if broke is None and total <= CURTAIN[1]:
        # A light page: the site's own control file, if it has one.
        parts = urlsplit(url)
        conn = connect(parts)
        try:
            extra = fetch(conn, urljoin(url, CONTROL_FILE), deadline=time.monotonic() + 30)
        finally:
            conn.close()
        if extra.status == 200 and (extra.expected or extra.got) > CURTAIN[1]:
            result["largest"] = extra.as_dict()
            result["files"] += 1
            if extra.complete:
                total += extra.got
                result["bytes"] = total
            else:
                broke, total = extra, extra.got
                result["broke_on"] = extra.as_dict()
    if broke is not None:
        result["cut_at"] = total
        result["verdict"] = "closed" if total == 0 and broke.status is None else "cut"
        result["curtain"] = result["verdict"] == "cut" and CURTAIN[0] <= total <= CURTAIN[1]
    elif total <= CURTAIN[1]:
        result["verdict"] = "small"
    if result["verdict"] in ("cut", "closed"):
        ok, seen = control_ok(controls)
        result["control"] = seen
        if not ok:
            result["verdict"] = "offline"
    result["seconds"] = round(time.monotonic() - started, 1)
    return result


def kb(n):
    return "%.1f КБ" % (n / 1024.0)


def words(r):
    """The verdict in plain Russian, for the person who ran the probe."""
    url = r["url"]
    if r["verdict"] == "ok":
        return "✅ %s — страница скачалась целиком: %s, файлов: %d, за %s с." % (url, kb(r["bytes"]), r["files"], r["seconds"])
    if r["verdict"] == "small":
        return ("⚠️ %s — скачалась (%s), но страница слишком лёгкая, чтобы заметить обрыв: "
                "проверить не на чем. Положи на сайт файл %s (64 КБ случайных байт)." % (url, kb(r["bytes"]), CONTROL_FILE))
    if r["verdict"] == "offline":
        return "⚠️ %s — не скачалась, но и контрольные сайты не грузятся: похоже, нет интернета на этом устройстве." % url
    if r["verdict"] == "closed":
        return "🔴 %s — не открывается совсем: соединение не установилось, а контрольные сайты грузятся." % url
    why = {"stalled": "соединение зависло", "reset": "соединение сброшено", "incomplete": "ответ оборвался",
           "budget": "не уложилось в %d с" % SITE_BUDGET}.get((r["broke_on"] or {}).get("error"), "обрыв")
    tail = " Похоже на ограничение «первые 16 КБ»." if r["curtain"] else ""
    return "🔴 %s — страница НЕ скачалась: %s после %s; контрольные сайты грузятся.%s" % (url, why, kb(r["cut_at"]), tail)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Скачивается ли страница целиком из этой сети.")
    parser.add_argument("urls", nargs="+", help="адреса страниц, например https://example.com")
    parser.add_argument("--json", action="store_true", help="по одной строке JSON на сайт вместо слов")
    parser.add_argument("--control", action="append", help="свой контрольный сайт (можно несколько)")
    args = parser.parse_args(argv)
    controls = tuple(args.control) if args.control else CONTROLS
    bad = 0
    for url in args.urls:
        if "://" not in url:
            url = "https://" + url
        result = probe(url, controls)
        bad += result["verdict"] in ("cut", "closed")
        print(json.dumps(result, ensure_ascii=False) if args.json else words(result), flush=True)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
