"""The stand-alone probe (probe/probe.py): a page that arrives whole, a
connection cut after the first kilobytes, a site that is closed, a light
page, and a device without internet — against local servers, no network."""

import importlib.util
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location("probe", Path(__file__).resolve().parent.parent / "probe" / "probe.py")
probe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)

BIG = b"x" * 40_000
PAGE = b'<html><link rel="stylesheet" href="/big.css"><script src="/app.js"></script><img src="https://other.test/x.png"></html>'


def _server(curtain: int | None = None, light: bool = False, control_file: bool = False):
    """A site on a local port. curtain: after that many body bytes over one
    connection nothing more is sent — the connection just hangs."""
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        sent = 0                                    # per connection: one handler instance serves it

        def log_message(self, *args):
            pass

        def do_GET(self):
            body = PAGE if self.path == "/" else (b"y" * 300 if light else BIG)
            if light and self.path == "/":
                body = b'<html><script src="/app.js"></script></html>'
            if self.path == probe.CONTROL_FILE:
                body = b"r" * 65_536 if control_file else b"not found"
            self.send_response(404 if self.path == probe.CONTROL_FILE and not control_file else 200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            for i in range(0, len(body), 2000):
                if curtain is not None and self.sent >= curtain:
                    time.sleep(3)                   # the curtain: bytes stop, the socket stays open
                    return
                piece = body[i:i + 2000]
                self.wfile.write(piece)
                self.wfile.flush()
                self.sent += len(piece)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_address[1]}/"


@pytest.fixture
def fast(monkeypatch):
    monkeypatch.setattr(probe, "READ_TIMEOUT", 0.5)
    monkeypatch.setattr(probe, "CONTROL_ENOUGH", 30_000)


def test_assets_are_the_pages_own_files_in_order():
    assert probe.assets_of(PAGE, "http://site.test/") == ["http://site.test/big.css", "http://site.test/app.js"]


def test_a_page_that_arrives_whole(fast):
    server, url = _server()
    try:
        r = probe.probe(url, controls=())
    finally:
        server.shutdown()
    assert r["verdict"] == "ok" and r["files"] == 3 and r["bytes"] == len(PAGE) + 2 * len(BIG)
    assert r["largest"]["got"] == len(BIG) and r["cut_at"] is None
    assert probe.words(r).startswith("✅ ") and "целиком" in probe.words(r)


def test_a_connection_cut_after_16_kb_is_named(fast):
    site, url = _server(curtain=16_000)
    control, control_url = _server()
    try:
        r = probe.probe(url, controls=(control_url + "big.css",))
    finally:
        site.shutdown()
        control.shutdown()
    assert r["verdict"] == "cut" and r["curtain"] is True
    assert 14_000 <= r["cut_at"] <= 18_000 and r["broke_on"]["error"] == "stalled"
    text = probe.words(r)
    assert text.startswith("🔴 ") and "НЕ скачалась" in text and "16 КБ" in text and "контрольные сайты грузятся" in text


def test_the_same_cut_without_internet_is_the_devices_problem(fast):
    site, url = _server(curtain=16_000)
    dead = socket.socket()
    dead.bind(("127.0.0.1", 0))                    # a port nobody listens on
    control_url = f"http://127.0.0.1:{dead.getsockname()[1]}/"
    dead.close()
    try:
        r = probe.probe(url, controls=(control_url,))
    finally:
        site.shutdown()
    assert r["verdict"] == "offline" and probe.words(r).startswith("⚠️ ")


def test_a_site_nothing_answers_for_is_closed(fast):
    control, control_url = _server()
    dead = socket.socket()
    dead.bind(("127.0.0.1", 0))
    url = f"http://127.0.0.1:{dead.getsockname()[1]}/"
    dead.close()
    try:
        r = probe.probe(url, controls=(control_url + "big.css",))
    finally:
        control.shutdown()
    assert r["verdict"] == "closed" and r["cut_at"] == 0 and "не открывается совсем" in probe.words(r)


def test_a_light_page_cannot_show_a_cut(fast):
    server, url = _server(light=True)
    try:
        r = probe.probe(url, controls=())
    finally:
        server.shutdown()
    assert r["verdict"] == "small" and "слишком лёгкая" in probe.words(r)


def test_the_command_line_exits_1_on_a_cut(fast, capsys):
    site, url = _server(curtain=16_000)
    control, control_url = _server()
    try:
        code = probe.main(["--json", "--control", control_url + "big.css", url])
    finally:
        site.shutdown()
        control.shutdown()
    assert code == 1 and '"verdict": "cut"' in capsys.readouterr().out



def test_a_light_page_with_a_control_file_is_checked_on_that_file(fast):
    whole, url = _server(light=True, control_file=True)
    try:
        r = probe.probe(url, controls=())
    finally:
        whole.shutdown()
    assert r["verdict"] == "ok" and r["bytes"] > 65_536 and r["largest"]["url"].endswith(probe.CONTROL_FILE)

    cut, url = _server(light=True, control_file=True, curtain=16_000)
    control, control_url = _server()
    try:
        r = probe.probe(url, controls=(control_url + "big.css",))
    finally:
        cut.shutdown()
        control.shutdown()
    assert r["verdict"] == "cut" and r["curtain"] is True and 14_000 <= r["cut_at"] <= 18_000
