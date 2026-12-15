"""Loops of the speech model dropped from missed singing; LRCLIB prefers the song's own script."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import lyrics as L  # noqa: E402


class Loops(unittest.TestCase):
    def test_looped(self):
        self.assertTrue(L.looped("ララララララララララララ"))
        self.assertFalse(L.looped("君を知りたい 知られたい"))
        self.assertFalse(L.looped("なんかなんか"))
        self.assertFalse(L.looped("oh oh"))

    def test_too_fast(self):
        self.assertTrue(L.too_fast({"text": "ラ" * 28, "start": 127.95, "end": 127.98}))
        self.assertFalse(L.too_fast({"text": "君を知りたい", "start": 63.08, "end": 64.28}))


class NativeScript(unittest.TestCase):
    def test_share(self):
        self.assertGreater(L.native_share("君を知りたい 知られたい", "ja"), 0.9)
        self.assertLess(L.native_share("kimi wo shiritai shiraretai", "ja"), 0.1)
        self.assertEqual(L.native_share("anything", "en"), 1.0)

    def test_romaji_copy_ranked_last(self):
        romaji = {"id": 1, "syncedLyrics": "[00:01.00] kimi wo shiritai", "duration": 245}
        native = {"id": 2, "plainLyrics": "君を知りたい", "duration": 245}
        old = L.get_json
        L.get_json = lambda url, timeout=20: [romaji, native]
        try:
            self.assertEqual([r["id"] for r in L.lrclib_search("Make Me Wonder", "x", 245, "ja")], [2, 1])
            self.assertEqual([r["id"] for r in L.lrclib_search("Make Me Wonder", "x", 245)], [1, 2])
        finally:
            L.get_json = old


if __name__ == "__main__":
    unittest.main()
