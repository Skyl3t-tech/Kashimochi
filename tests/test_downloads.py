"""Checked downloads (F45) and updates checked by SHA-256 (F34), against a small local web server."""
import hashlib
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import kmtest

BODY = bytes(range(256)) * 4000  # ~1 MB
GOOD = hashlib.sha256(BODY).hexdigest()


class Files(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        data = BODY if self.path.startswith("/good") else b"tampered" + BODY[8:]
        start = 0
        rng = self.headers.get("Range")
        if rng and self.path.startswith("/good"):
            start = int(rng.split("=")[1].split("-")[0])
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{len(data) - 1}/{len(data)}")
        else:
            self.send_response(200)
        self.send_header("Content-Length", str(len(data) - start))
        self.end_headers()
        self.wfile.write(data[start:])


class Downloads(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), Files)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.srv.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())

    def test_good_file(self):
        from infra import net
        got = []
        p = net.download(self.base + "/good", self.dir / "a.bin", sha256=GOOD, size=len(BODY), progress=lambda g, t: got.append(g))
        self.assertEqual(p.read_bytes(), BODY)
        self.assertFalse((self.dir / "a.bin.part").exists())

    def test_wrong_hash_is_not_kept(self):
        from infra import net
        with self.assertRaises(net.BadDownload):
            net.download(self.base + "/bad", self.dir / "b.bin", sha256=GOOD)
        self.assertFalse((self.dir / "b.bin").exists())
        self.assertFalse((self.dir / "b.bin.part").exists())

    def test_wrong_size(self):
        from infra import net
        with self.assertRaises(net.BadDownload):
            net.download(self.base + "/good", self.dir / "c.bin", size=10)
        self.assertFalse((self.dir / "c.bin").exists())

    def test_resume(self):
        from infra import net
        (self.dir / "d.bin.part").write_bytes(BODY[:300000])
        p = net.download(self.base + "/good", self.dir / "d.bin", sha256=GOOD)
        self.assertEqual(p.read_bytes(), BODY)

    def test_only_http(self):
        from infra import net
        with self.assertRaises(ValueError):
            net.download((self.dir / "x").as_uri(), self.dir / "e.bin")

    def test_update_with_a_wrong_hash_is_refused(self):
        from infra.errors import UserError
        _, api, _ = kmtest.app()
        with self.assertRaises(UserError):
            api._fetch_update(self.base + "/bad", self.dir / "Setup.exe", GOOD, len(BODY))
        self.assertFalse((self.dir / "Setup.exe").exists())
        with self.assertRaises(UserError):  # no published hash: not installed from the app
            api._fetch_update(self.base + "/good", self.dir / "Setup.exe", None)

    def test_update_changed_after_the_check_is_not_run(self):
        from infra.errors import UserError
        _, api, _ = kmtest.app()
        p = api._fetch_update(self.base + "/good", self.dir / "Setup.exe", GOOD)
        p.write_bytes(b"swapped by something else")
        with self.assertRaises(UserError) as e:
            api.install_update()
        self.assertIn("changed", str(e.exception))
        self.assertFalse(p.exists())

    def test_release_digest_is_read(self):
        _, api, _ = kmtest.app()
        self.assertEqual(api._update_sha({}, {"name": "x", "digest": "sha256:" + GOOD}), GOOD)
        self.assertIsNone(api._update_sha({"assets": []}, {"name": "x"}))


if __name__ == "__main__":
    unittest.main()
