"""Japanese pitch accent and kanji details (report C item 2, app/lang/kanjium.py) with small made-up excerpts of
Kanjium's three files served by a local stand-in server (nothing is downloaded from the internet): the pitch shapes,
the files checked (a changed one refused), the SQLite file built under a temporary name and listed in the folder's
manifest and NOTICES.md with its CC BY-SA licence, and the word sheet's answer (/api/word) for a Japanese word."""
import hashlib
import json
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import kmtest

from lang import kanjium

ACCENTS = "\ufeff橋\tきょう\t1\n橋\tはし\t2\n箸\tはし\t1\n端\tはし\t0\nかさかさ\t\t(副)1,(形動)0\n日本\tにほん\t2\n気\tき\t0\n"
KANJIDICT = ("日\t日\t\t\t\tPictograph\tニチ\tひ\tニチ(呉)、ジツ(漢)\tひ、か\tあき\t4\tKyōiku-Jōyō (1st grade)\tN5 (beginner)\t10\t4\tday;sun;Japan\tday\t\t\t\t\t\t\n"
             "本\t木\t\t\t\tIndicative\tホン\tもと\tホン(呉)\tもと\t\t5\tKyōiku-Jōyō (1st grade)\tN5 (beginner)\t10\t7\tbook;present;main\tbook\t\t\t\t\t\t\n"
             "橋\t木\t\t喬\t⿰\tPhono-semantic\tキョウ\tはし\tキョウ(漢)\tはし\t\t16\tKyōiku-Jōyō (3rd grade)\tN3\t5\t1219\tbridge\tbridge\t\t\t\t\t\t\n")
ELEMENTS = "\ufeff本\t5\t1\t⿻\t一木\t\t木,一\t体\tbook\n橋\t16\t1\t⿰\t木喬\t\t木,喬\t\tbridge\n"
FILES = {"accents.txt": ACCENTS.encode(), "kanjidict.txt": KANJIDICT.encode(), "elements.txt": ELEMENTS.encode()}


class Files(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        name = self.path.rsplit("/", 1)[-1]
        data = FILES.get(name, b"")
        if self.path.startswith("/bad/"):
            data = data.replace("橋".encode(), "端".encode())
        self.send_response(200 if data else 404)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


class KanjiumTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), Files)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.srv.server_address[1]}"
        cls.real = dict(kanjium.SOURCES), kanjium.TOTAL

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        kanjium.SOURCES.clear()
        kanjium.SOURCES.update(cls.real[0])
        kanjium.TOTAL = cls.real[1]

    def serve(self, prefix):
        kanjium.SOURCES.clear()
        for name, data in FILES.items():
            kanjium.SOURCES[name] = (f"{self.base}/{prefix}/{name}", hashlib.sha256(data).hexdigest(), len(data))
        kanjium.TOTAL = sum(len(d) for d in FILES.values())

    def test_1_shapes(self):
        self.assertEqual(kanjium.morae("きょうしゃ"), ["きょ", "う", "しゃ"])
        flat = kanjium.shape("さくら", 0)
        self.assertEqual([m["high"] for m in flat["morae"]], [False, True, True])
        self.assertTrue(flat["particle_high"])
        self.assertEqual(flat["kind"], "heiban")
        head = kanjium.shape("はし", 1)
        self.assertEqual(([m["high"] for m in head["morae"]], head["kind"]), ([True, False], "atamadaka"))
        tail = kanjium.shape("はし", 2)
        self.assertEqual(([m["high"] for m in tail["morae"]], tail["kind"], tail["particle_high"]), ([False, True], "odaka", False))
        mid = kanjium.shape("たまご", 2)
        self.assertEqual(([m["high"] for m in mid["morae"]], mid["kind"]), ([False, True, False], "nakadaka"))
        self.assertEqual(kanjium._accents("(副)1,(形動)0"), [(1, "副"), (0, "形動")])

    def test_2_changed_file_refused(self):
        from paths import EXTRA_DICTS
        self.serve("bad")
        api = kmtest.app()[1]
        with self.assertRaises(Exception):
            kanjium.install(EXTRA_DICTS, Path(api.store.path).parent / "tmp-kanjium")
        self.assertFalse((EXTRA_DICTS / kanjium.DB_NAME).exists())
        self.assertEqual(list(EXTRA_DICTS.glob("*partial*")), [])

    def test_3_download_build_and_word_sheet(self):
        from paths import EXTRA_DICTS
        self.serve("good")
        st, out, _ = kmtest.window_call("boot")
        self.assertFalse(out["result"]["kanjium"]["ready"])
        st, out, _ = kmtest.window_call("word", {"lang": "ja", "lemma": "橋", "reading": "はし"})
        self.assertFalse(out["result"]["kanjium"])
        st, out, _ = kmtest.window_call("kanji_download")
        self.assertTrue(out.get("ok"), out)
        for _ in range(100):
            if (EXTRA_DICTS / kanjium.DB_NAME).exists() and not getattr(kmtest.app()[1], "_dict_busy", False):
                break
            time.sleep(0.05)
        db = EXTRA_DICTS / kanjium.DB_NAME
        self.assertTrue(db.exists())
        m = json.loads((EXTRA_DICTS / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(m["files"][kanjium.DB_NAME]["licence"], "CC BY-SA 4.0")
        notices = (EXTRA_DICTS / "NOTICES.md").read_text(encoding="utf-8")
        self.assertIn("Uros O.", notices)
        self.assertIn("EDRDG", notices)
        st, out, _ = kmtest.window_call("word", {"lang": "ja", "lemma": "橋", "reading": "はし"})
        r = out["result"]
        self.assertTrue(r["kanjium"])
        self.assertEqual([a["drop"] for p in r["pitch"] for a in p["accents"]], [2])  # はし, not きょう
        self.assertEqual(r["kanji"][0]["c"], "橋")
        self.assertEqual(r["kanji"][0]["parts"], ["木", "喬"])
        self.assertEqual(r["kanji"][0]["on"], ["キョウ"])  # the (漢) mark left out
        K = kanjium.get()
        self.assertEqual(K.pitch("カサカサ")[0]["accents"][0]["pos"], "副")  # a kana word written in katakana
        self.assertEqual([k["c"] for k in K.kanji("日本の橋")], ["日", "本", "橋"])
        # a phone sees it too; remove takes it out of the manifest
        st, out, _ = kmtest.window_call("kanji_remove")
        self.assertFalse(db.exists())
        m = json.loads((EXTRA_DICTS / "manifest.json").read_text(encoding="utf-8"))
        self.assertNotIn(kanjium.DB_NAME, m["files"])


if __name__ == "__main__":
    unittest.main()
