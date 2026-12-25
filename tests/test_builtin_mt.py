"""The built-in translator (builtin_mt.py, features/translation/builtin.py) with a stand-in engine: a small Python web
server that answers like llama-server (/health, /v1/chat/completions), and a small fake model file served locally.
No real model is downloaded. Checks: the model card's prompt, the checked download (size, SHA-256, resumed, refused
when tampered), one engine start for a whole song in several languages, the "translate" job on the runner, new users
getting it as their default while others keep theirs."""
import hashlib
import json
import sys
import tempfile
import textwrap
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import kmtest  # noqa: F401  (sets the data folders)

import builtin_mt as mt

FAKE_ENGINE = textwrap.dedent('''
    import json, os, sys
    from http.server import BaseHTTPRequestHandler, HTTPServer
    a = sys.argv
    port = int(a[a.index("--port") + 1])
    assert os.path.exists(a[a.index("-m") + 1])
    with open(os.environ["KM_FAKE_MT_LOG"], "a") as f:
        f.write("start\\n")
    print("main: model loaded", flush=True)
    class H(BaseHTTPRequestHandler):
        def log_message(self, *x):
            pass
        def _send(self, obj, code=200):
            b = json.dumps(obj).encode()
            self.send_response(code); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
        def do_GET(self):
            self._send({"status": "ok"})
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            p = body["messages"][0]["content"]
            head, _, text = p.partition("\\n\\n")
            assert body["top_k"] == 20 and body["temperature"] == 0.7
            self._send({"choices": [{"message": {"content": "\\"<" + head[:50] + ">" + text + "\\""}}]})
    HTTPServer(("127.0.0.1", port), H).serve_forever()
''')

MODEL = b"GGUF" + bytes(range(256)) * 300


class Files(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        data = MODEL if self.path.startswith("/good") else b"GGUF-tampered" + MODEL[13:]
        start = 0
        rng = self.headers.get("Range")
        if rng:
            start = int(rng.split("=")[1].split("-")[0])
            self.send_response(206)
        else:
            self.send_response(200)
        self.send_header("Content-Length", str(len(data) - start))
        self.end_headers()
        self.wfile.write(data[start:])


class BuiltinMT(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="km-mt-"))
        script = cls.tmp / "fake_llama_server.py"
        script.write_text(FAKE_ENGINE, encoding="utf-8")
        cls.log = cls.tmp / "starts.txt"
        import os
        os.environ["KM_FAKE_MT_LOG"] = str(cls.log)
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), Files)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.srv.server_address[1]}"
        cls.saved = (mt.SERVER_CMD, mt.MODEL_URL, mt.MODEL_SHA256, mt.MODEL_SIZE, mt.supported)
        mt.SERVER_CMD = [sys.executable, str(script)]
        mt.MODEL_URL, mt.MODEL_SHA256, mt.MODEL_SIZE = cls.base + "/good", hashlib.sha256(MODEL).hexdigest(), len(MODEL)
        mt.supported = lambda: True

    @classmethod
    def tearDownClass(cls):
        mt.SERVER_CMD, mt.MODEL_URL, mt.MODEL_SHA256, mt.MODEL_SIZE, mt.supported = cls.saved
        mt.remove()
        cls.srv.shutdown()

    def starts(self):
        return self.log.read_text().count("start") if self.log.exists() else 0

    def test_1_prompt(self):
        self.assertEqual(mt.prompt("こんにちは", "ja", "en"),
                         "Translate the following text into English. Note that you should only output the translated "
                         "result without any additional explanation:\n\nこんにちは")
        self.assertEqual(mt.prompt("你好", "zh", "fr"), "将以下文本翻译为法语，注意只需要输出翻译后的结果，不要额外解释：\n\n你好")
        self.assertTrue(mt.prompt("안녕", "ko", "zh-Hant").startswith("将以下文本翻译为繁体中文"))
        self.assertEqual(mt.clean(' "Hello" \n'), "Hello")
        self.assertEqual(mt.clean("「さよなら」"), "「さよなら」")  # only matching quotes are taken off

    def test_2_download_checked(self):
        mt.remove()
        mt.MODEL_URL = self.base + "/bad"
        with self.assertRaises(mt.MTError):
            mt.install()
        self.assertFalse(mt.model_path().exists())
        self.assertFalse(mt.model_path().with_name(mt.MODEL_FILE + ".part").exists())
        mt.MODEL_URL = self.base + "/good"
        part = mt.model_path().with_name(mt.MODEL_FILE + ".part")
        part.parent.mkdir(parents=True, exist_ok=True)
        part.write_bytes(MODEL[:5000])  # a download cut short: resumed
        seen = []
        mt.install(lambda f, text, eta=-1: seen.append(f))
        self.assertEqual(mt.model_path().read_bytes(), MODEL)
        self.assertFalse(part.exists())
        self.assertEqual(seen[-1], 1.0)
        self.assertTrue(mt.status()["installed"])

    def test_3_one_load_per_batch(self):
        mt.install()
        from plat import P
        before = self.starts()
        rt = mt.Runtime(P.procs.spawn).start()
        try:
            got = rt.translate(["君の名は", "", "夢を見た"], "ja", "en")
        finally:
            rt.stop()
        self.assertEqual(self.starts(), before + 1)
        self.assertEqual(got[1], "")
        self.assertTrue(got[0].startswith("<Translate the following text into English") and got[0].endswith("君の名は"))

    def test_4_song_job(self):
        mt.install()
        _, api, _ = kmtest.app()
        sid = "mt-song"
        api.store.save_song(sid, title="t", lang="ja", status="ready", kind="song")
        api.store.save_lines(sid, [{"text": "君の名は"}, {"text": "夢を見た"}, {"text": "君の名は"}])
        provs = [p["id"] for p in api._tr_providers()]
        self.assertIn("builtin", provs)
        q = api.events.subscribe()
        try:
            before = self.starts()
            res = api.translate_song(sid, ["en", "fr"], "builtin")
            self.assertTrue(res.get("mt_queued"))
            t0, done = time.time(), False
            while time.time() - t0 < 30 and not done:
                for m in kmtest_drain(q):
                    if m.get("type") == "song" and m.get("id") == sid and m.get("status") == "translated":
                        done = True
                    self.assertFalse(m.get("type") == "mt" and m.get("error"), m)
                time.sleep(0.1)
            self.assertTrue(done)
        finally:
            api.events.unsubscribe(q)
        self.assertEqual(self.starts(), before + 1)  # two languages, one engine start
        rows = {(r["target"], r["src"]): r["text"] for r in api.store.q("SELECT * FROM mt WHERE target LIKE 'builtin:%'")}
        self.assertIn("English", rows[("builtin:en", "君の名は")])
        self.assertIn("French", rows[("builtin:fr", "夢を見た")])
        s = api.store.song(sid)
        self.assertEqual(json.loads(s["tr_shown"]), ["builtin:en", "builtin:fr"])
        labels = [a["label"] for a in api._tr_available(s, api.store.lines(sid))]
        self.assertIn("Built-in → English", labels)

    def test_5_new_users_only(self):
        _, api, _ = kmtest.app()
        saved, saved_ff = dict(api.settings.data), set(api.settings.from_file)
        try:
            api.settings.data.pop("tr_default", None)
            api.settings.from_file.discard("tr_default")
            api.settings.data["setup_done"] = False
            n = api.store.one("SELECT COUNT(*) n FROM songs")["n"]
            api._mt_new_user()
            self.assertEqual(api.settings.get("tr_default"), "deepl" if n else "builtin")
            api.settings.data["tr_default"] = "ms"
            api.settings.from_file.add("tr_default")
            api._mt_new_user()
            self.assertEqual(api.settings.get("tr_default"), "ms")  # a choice made stays
        finally:
            api.settings.data.clear()
            api.settings.data.update(saved)
            api.settings.from_file = saved_ff

    def test_5b_a_new_install_is_not_taken_for_a_choice(self):
        """(V, 22 Dec) the tour showed DeepL picked: the defaults filled in at the start counted as a choice."""
        import tempfile
        from pathlib import Path
        from store import Settings
        st = Settings(Path(tempfile.mkdtemp()) / "settings.json")
        self.assertEqual(st.get("tr_default"), "deepl")  # (the default)
        self.assertNotIn("tr_default", st.from_file)


def kmtest_drain(q):
    out = []
    while True:
        try:
            m = q.get_nowait()
        except Exception:
            return out
        out.append(json.loads(m) if isinstance(m, str) else m)


    unittest.main()


class EngineSource(unittest.TestCase):
    """V, 19 Dec: "doesn't download": the newest llama.cpp release had no checked file for this computer yet."""
    def test_newest_release_with_a_checked_file(self):
        from unittest import mock
        key = next(iter(mt.ASSETS))
        name = {("win32", "x64"): "llama-b7000-bin-win-cpu-x64.zip", ("win32", "arm64"): "llama-b7000-bin-win-cpu-arm64.zip",
                ("darwin", "arm64"): "llama-b7000-bin-macos-arm64.zip", ("darwin", "x64"): "llama-b7000-bin-macos-x64.zip"}[key]
        rels = [{"tag_name": "b7001", "assets": [{"name": name.replace("7000", "7001"), "browser_download_url": "u1"}]},  # no digest yet
                {"tag_name": "b7000", "assets": [{"name": name, "browser_download_url": "u0", "digest": "sha256:" + "a" * 64, "size": 5}]}]
        with mock.patch.object(mt, "ASSETS", {key: mt.ASSETS[key]}), mock.patch.object(mt.sys, "platform", key[0]), \
                mock.patch.object(mt, "machine", lambda: key[1]), mock.patch.object(mt.net, "fetch_json", lambda *a, **k: rels):
            self.assertEqual(mt.engine_source(), ("u0", "a" * 64, 5))
            rels[1]["assets"][0].pop("digest")
            with self.assertRaises(mt.MTError):
                mt.engine_source()


class Partial(unittest.TestCase):
    """(V, 22 Dec) a download cut off by closing the app: Settings says how far it got and carries on."""
    def test_partial_counts_the_part_file(self):
        import tempfile
        from pathlib import Path
        from unittest import mock
        import builtin_mt as M
        d = Path(tempfile.mkdtemp())
        with mock.patch.object(M, "model_path", lambda: d / "m.gguf"):
            self.assertEqual(M.partial(), 0)
            (d / "m.gguf.part").write_bytes(b"x" * 10)
            self.assertEqual(M.partial(), 10)
            (d / "m.gguf").write_bytes(b"done")
            self.assertEqual(M.partial(), 0)
