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
        if self.path.startswith("/redirect"):
            self.send_response(302)
            self.send_header("Location", "http://example.invalid/file")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if self.path.startswith("/nosize"):  # no Content-Length: only the cap stops it
            self.send_response(200)
            self.end_headers()
            self.wfile.write(BODY)
            return
        data = BODY if self.path.startswith("/good") else b"tampered" + BODY[8:]
        start = 0
        rng = self.headers.get("Range")
        if rng and self.path.startswith("/good"):
            start = int(rng.split("=")[1].split("-")[0])
            if start >= len(data):  # as GitHub answers a range past the end
                self.send_response(416)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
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

    def test_complete_part_is_checked_not_fetched(self):
        """The app closed between the last byte and the rename: the .part is whole (review, 20 Dec: 416 for ever)."""
        from infra import net
        (self.dir / "f.bin.part").write_bytes(BODY)
        p = net.download("https://example.invalid/f.bin", self.dir / "f.bin", sha256=GOOD, size=len(BODY))
        self.assertEqual(p.read_bytes(), BODY)
        self.assertFalse((self.dir / "f.bin.part").exists())

    def test_part_past_the_end_starts_again(self):
        """No size known and a .part as long as the file (or longer): the 416 answer starts the download again."""
        from infra import net
        (self.dir / "g.bin.part").write_bytes(BODY + b"extra")
        p = net.download(self.base + "/good", self.dir / "g.bin", sha256=GOOD)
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


class Rules(unittest.TestCase):
    """F45 (R3): https only, redirects included; a cap on every download; hashes from where the files are published."""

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

    def test_https_only_except_this_computer(self):
        from infra import net
        for bad in ("http://example.com/model.bin", "ftp://example.com/x", "file:///etc/passwd", "HTTP://10.0.0.2/x"):
            with self.assertRaises(ValueError, msg=bad):
                net.check_url(bad)
        for ok in ("https://huggingface.co/x", "http://127.0.0.1:8/x", "http://localhost/x"):
            self.assertEqual(net.check_url(ok), ok)
        self.assertTrue(net.check_url("http://example.com/cover.jpg", allow_http=True))

    def test_a_redirect_to_http_is_refused(self):
        from infra import net
        with self.assertRaises(ValueError):
            net.download(self.base + "/redirect", self.dir / "r.bin", retries=1)
        self.assertFalse((self.dir / "r.bin").exists())

    def test_a_download_without_a_size_stops_at_the_cap(self):
        from infra import net
        with self.assertRaises(net.BadDownload):
            net.download(self.base + "/nosize", self.dir / "n.bin", max_size=1000, retries=1)
        self.assertFalse((self.dir / "n.bin").exists())
        self.assertFalse((self.dir / "n.bin.part").exists())

    def test_small_answers_are_capped(self):
        from infra import net
        with self.assertRaises(ValueError):
            net.fetch_bytes(self.base + "/good", max_size=1000)
        self.assertEqual(len(net.fetch_bytes(self.base + "/good", max_size=len(BODY))), len(BODY))

    def test_git_blob_id(self):
        import subprocess
        from infra import net
        p = self.dir / "config.json"
        p.write_bytes(b'{"a": 1}\n')
        want = subprocess.run(["git", "hash-object", str(p)], capture_output=True, text=True).stdout.strip()
        if want:
            self.assertEqual(net.git_blob_sha1(p), want)
        good = net.git_blob_sha1(p)
        net.download(self.base + "/good", self.dir / "g.bin", git_sha1=_blob(BODY))
        with self.assertRaises(net.BadDownload):
            net.download(self.base + "/good", self.dir / "h.bin", git_sha1=good)
        self.assertFalse((self.dir / "h.bin").exists())

    def test_github_asset_digest_then_sha256sums(self):
        from unittest import mock
        from infra import net
        rel = {"assets": [{"name": "a.onnx", "size": 10, "digest": "sha256:" + "a" * 64, "browser_download_url": "https://x/a.onnx"},
                          {"name": "b.zip", "size": 5, "browser_download_url": "https://x/b.zip"},
                          {"name": "c.zip", "size": 5, "browser_download_url": "https://x/c.zip"},
                          {"name": "SHA256SUMS", "size": 99, "browser_download_url": "https://x/SHA256SUMS"}]}
        sums = ("b" * 64 + "  b.zip\n").encode()
        with mock.patch.object(net, "fetch_json", return_value=rel), mock.patch.object(net, "fetch_bytes", return_value=sums):
            self.assertEqual(net.github_asset("o/r", "models", "a.onnx"), ("https://x/a.onnx", "a" * 64, 10))
            self.assertEqual(net.github_asset("o/r", "models", "b.zip")[1], "b" * 64)
            self.assertIsNone(net.github_asset("o/r", "models", "c.zip")[1])
            with self.assertRaises(net.BadDownload):
                net.github_asset("o/r", "models", "missing")

    def test_hugging_face_listing(self):
        from unittest import mock
        from infra import net
        info = {"sha": "abc123", "siblings": [
            {"rfilename": "model.bin", "size": 99, "lfs": {"sha256": "c" * 64, "size": 99}},
            {"rfilename": "config.json", "size": 12, "blobId": "d" * 40}]}
        with mock.patch.object(net, "fetch_json", return_value=info):
            commit, files = net.hf_files("Systran/x")
        self.assertEqual(commit, "abc123")
        self.assertEqual(files["model.bin"], {"sha256": "c" * 64, "git_sha1": None, "size": 99})
        self.assertEqual(files["config.json"], {"sha256": None, "git_sha1": "d" * 40, "size": 12})

    def test_speech_model_without_a_published_hash_is_not_downloaded(self):
        from unittest import mock
        import transcribe
        from infra import net
        with mock.patch.object(transcribe, "MODELS", self.dir), \
                mock.patch.object(net, "hf_files", return_value=("abc", {"model.bin": {"sha256": None, "size": 9}})):
            with self.assertRaises(RuntimeError) as e:
                transcribe.model_path("tiny", lambda *a, **k: None)
        self.assertIn("can't be checked", str(e.exception))
        self.assertFalse((self.dir / "tiny" / "model.bin").exists())


def _blob(b):
    return hashlib.sha1(f"blob {len(b)}\0".encode() + b).hexdigest()


if __name__ == "__main__":
    unittest.main()
