"""A player gets a big file in parts, so it doesn't keep one of the window's six connections (V, 24 Dec: the app stuck on a
song page). Anything else that asks for the rest of a file still gets all of it."""
import http.client
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

from kmtest import ROOT

import httpd

WEB = ROOT / "app" / "web"
CHROME = "Mozilla/5.0 Chrome/130.0 Safari/537.36"


def ask(tmp, headers):
    big = tmp / "song.mp4"
    big.write_bytes(bytes(httpd.PLAYER_PART * 2 + 100))

    class H(httpd.Handler):
        def do_GET(self):
            self._file(big)

        def log_message(self, *a):
            pass
    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        c = http.client.HTTPConnection("127.0.0.1", srv.server_port, timeout=10)
        c.request("GET", "/x", headers=headers)
        r = c.getresponse()
        return r.status, r.getheader("Content-Range"), len(r.read())
    finally:
        srv.shutdown()
        srv.server_close()


class PlayerParts(unittest.TestCase):
    def test_player_gets_parts(self):
        with tempfile.TemporaryDirectory(prefix="km-tests-") as d:
            size, part = httpd.PLAYER_PART * 2 + 100, httpd.PLAYER_PART
            player = {"User-Agent": CHROME, "Sec-Fetch-Dest": "video"}
            self.assertEqual(ask(Path(d), {**player, "Range": "bytes=0-"}), (206, f"bytes 0-{part - 1}/{size}", part))
            self.assertEqual(ask(Path(d), {**player, "Range": f"bytes={part * 2}-"}), (206, f"bytes {part * 2}-{size - 1}/{size}", 100))

    def test_library_is_shipped(self):  # its licence travels with it (THIRD_PARTY_NOTICES.md)
        self.assertIn("MIT", (WEB / "tobi-ui" / "LICENSE").read_text(encoding="utf-8"))

    def test_others_get_the_rest(self):
        with tempfile.TemporaryDirectory(prefix="km-tests-") as d:
            size = httpd.PLAYER_PART * 2 + 100
            self.assertEqual(ask(Path(d), {"Range": "bytes=10-"}), (206, f"bytes 10-{size - 1}/{size}", size - 10))
            self.assertEqual(ask(Path(d), {"User-Agent": CHROME, "Sec-Fetch-Dest": "empty"})[2], size)
