"""Dictionaries (F36, rewrite): each added dictionary listed in its folder's manifest.json with its source, licence,
size and SHA-256, a NOTICES.md beside them, and a check that finds a changed or missing one; 1.10's are taken in."""
import io
import json
import sqlite3
import tempfile
import unittest
import zipfile
from pathlib import Path

import kmtest


def a_dict(path, source="Test dictionary 1", licence="CC BY-SA 4.0"):
    db = sqlite3.connect(path)
    db.executescript("CREATE TABLE entries(id INTEGER PRIMARY KEY, head TEXT); CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT);")
    db.executemany("INSERT INTO entries(head) VALUES(?)", [("a",), ("b",), ("c",)])
    db.executemany("INSERT INTO meta VALUES(?,?)", [("source", source), ("license", licence)])
    db.commit()
    db.close()
    return Path(path)


class Manifest(unittest.TestCase):
    def setUp(self):
        from features.dictionaries import manifest
        self.m = manifest
        self.d = Path(tempfile.mkdtemp(prefix="km-dicts-"))

    def test_record_check_and_notices(self):
        a_dict(self.d / "ko-extra.db")
        e = self.m.record(self.d, "ko-extra.db", lang="ko", url="https://example.org/ko.zip", title="Wiktionary (ko)", **self.m.WIKTIONARY)
        self.assertEqual((e["entries"], len(e["sha256"])), (3, 64))
        saved = json.loads((self.d / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(saved["files"]["ko-extra.db"]["licence"], "CC BY-SA 4.0 and GFDL")
        notes = (self.d / "NOTICES.md").read_text(encoding="utf-8")
        self.assertIn("Wiktionary (ko)", notes)
        self.assertIn("CC BY-SA 4.0 and GFDL", notes)
        self.assertIn("Wiktionary contributors", notes)
        self.assertEqual([x["state"] for x in self.m.check(self.d)], ["ok"])

        with open(self.d / "ko-extra.db", "r+b") as f:  # the same size, other bytes: only the SHA-256 sees it
            f.seek(200)
            f.write(b"\x00\x01\x02\x03")
        self.assertEqual(self.m.check(self.d, full=False)[0]["state"], "ok")
        self.assertEqual(self.m.check(self.d)[0]["state"], "changed")
        (self.d / "ko-extra.db").unlink()
        self.assertEqual(self.m.check(self.d)[0]["state"], "missing")
        self.assertTrue((self.d / "manifest.json").exists(), "a check never removes anything")
        self.m.forget(self.d, "ko-extra.db")
        self.assertEqual(self.m.check(self.d), [])
        self.assertIn("No dictionaries here yet", (self.d / "NOTICES.md").read_text(encoding="utf-8"))

    def test_dictionaries_from_before_are_taken_in(self):
        a_dict(self.d / "ja-extra.db", source="JMdict extra 2024", licence="CC BY-SA 4.0 (EDRDG)")
        a_dict(self.d / "ja.db")  # a built-in one (Android keeps them in the same folder): credited by the app itself
        first = self.m.check(self.d)
        self.assertEqual([(x["file"], x["state"]) for x in first], [("ja-extra.db", "unlisted")])
        files = self.m.read(self.d)["files"]
        self.assertEqual(list(files), ["ja-extra.db"])
        self.assertEqual(files["ja-extra.db"]["licence"], "CC BY-SA 4.0 (EDRDG)")
        self.assertEqual([x["state"] for x in self.m.check(self.d)], ["ok"])
        self.assertIn("JMdict extra 2024", (self.d / "NOTICES.md").read_text(encoding="utf-8"))

    def test_a_broken_manifest_is_read_as_empty(self):
        (self.d / "manifest.json").write_text("{not json", encoding="utf-8")
        self.assertEqual(self.m.read(self.d)["files"], {})


class Routes(unittest.TestCase):
    def yomitan_zip(self):
        b = io.BytesIO()
        with zipfile.ZipFile(b, "w") as z:
            z.writestr("index.json", json.dumps({"title": "My words", "revision": "3", "attribution": "Me, CC BY 4.0"}))
            z.writestr("term_bank_1.json", json.dumps([["말", "", "", "", 1, ["word"]], ["노래", "", "", "", 1, ["song"]]]))
        return b.getvalue()

    def test_import_listed_then_removed(self):
        import paths
        from kmtest import window_call
        _, api, _ = kmtest.app()
        from infra.routes import set_caller, clear_caller
        set_caller("window", "")
        try:
            data = self.yomitan_zip()
            tok = api.uploads.receive(io.BytesIO(data), len(data), "my-words.zip", ("window", ""))
            self.assertEqual(api.dict_import(tok, "en")["entries"], 2)
        finally:
            clear_caller()
        e = json.loads((paths.EXTRA_DICTS / "manifest.json").read_text(encoding="utf-8"))["files"]["en-extra.db"]
        self.assertEqual((e["source"], e["licence"], e["entries"]), ("Your file: my-words.zip", "Me, CC BY 4.0", 2))
        code, out, _ = window_call("dict_check", {"full": True})
        self.assertTrue(out["ok"], out)
        self.assertIn(("en-extra.db", "ok"), [(x["file"], x["state"]) for x in out["result"]["files"]])
        self.assertTrue(out["result"]["notices"].endswith("NOTICES.md"))
        api.dict_remove("en")
        e = json.loads((paths.EXTRA_DICTS / "manifest.json").read_text(encoding="utf-8"))["files"]
        self.assertNotIn("en-extra.db", e)


if __name__ == "__main__":
    unittest.main()
