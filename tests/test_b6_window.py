"""Window and playing, B6: missed events caught up after a reconnect (F30); the app's language follows the computer's
until one is picked (F32)."""
import unittest
from pathlib import Path

import kmtest

ROOT = kmtest.ROOT  # (kmtest sets the data folder)


class AppLanguage(unittest.TestCase):
    """F32: ui_lang "" (a new library) follows the computer; the language the window follows is the base language."""
    def test_default_follows_the_computer(self):
        from store import Settings
        self.assertEqual(Settings.DEFAULTS["ui_lang"], "")

    def test_base_language(self):
        import bases
        self.assertEqual(bases.base_of({"ui_lang": "", "ui_lang_auto": "fr"}), "fr")
        self.assertEqual(bases.base_of({"ui_lang": "ja", "ui_lang_auto": "fr"}), "ja")
        self.assertEqual(bases.base_of({"ui_lang": "", "ui_lang_auto": ""}), "en")
        self.assertEqual(bases.base_of({"base_lang": "ko", "ui_lang": ""}), "ko")


class CatchUp(unittest.TestCase):
    """F30: each event has a number; a window that reconnects is sent what it missed, or "missed" when that's gone."""
    def test_since(self):
        import json
        from infra.events import KEEP, Events
        ev = Events()
        ev.emit("songs")
        ev.emit("song", id="a")
        q = ev.listen(since=1)
        n, msg = q.get_nowait()
        self.assertEqual((n, json.loads(msg)), (2, {"type": "song", "id": "a"}))
        self.assertTrue(q.empty())
        self.assertTrue(ev.listen(since=2).empty())  # nothing missed
        self.assertEqual(ev.listen(since=99).get_nowait(), (2, None))  # the app started again: draw it all again
        for _ in range(KEEP + 5):
            ev.emit("x")
        self.assertIsNone(ev.listen(since=2).get_nowait()[1])  # more than was kept

    def test_slow_window_let_go(self):
        from infra import events
        ev = events.Events()
        q = ev.listen()
        plain = ev.subscribe()
        for _ in range(events.QUEUE_MAX + 1):
            ev.emit("x")
        self.assertTrue(q.overflowed)
        self.assertNotIn(q, ev.subs)
        self.assertEqual(plain.qsize(), events.QUEUE_MAX + 1)  # (1.10's plain queue: every message)

    def test_over_http(self):
        import http.client
        import json
        _, api, tok = kmtest.app()
        port = kmtest._APP["port"]
        api.events.emit("songs")
        last = api.events.n
        api.events.emit("song", id="catch-up")
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        c.request("GET", f"/events?t={tok}&since={last}", headers={"Host": f"127.0.0.1:{port}", "X-Token": tok})
        r = c.getresponse()
        self.assertEqual(r.status, 200)
        got = []
        while len(got) < 2:
            line = r.fp.readline().decode().strip()
            if line.startswith(("id:", "data:")):
                got.append(line)
        c.close()
        self.assertEqual(got[0], f"id: {last + 1}")
        self.assertEqual(json.loads(got[1][5:]), {"type": "song", "id": "catch-up"})


if __name__ == "__main__":
    unittest.main()


class ErrorCodes(unittest.TestCase):
    """F31: every error has a stable code the window explains, with a button to what fixes it."""
    def test_plain_code(self):
        import errno
        import subprocess
        import urllib.error
        from infra.plain import plain, plain_code
        cases = [(MemoryError(), "MEMORY"), (OSError(errno.ENOSPC, "No space left on device"), "DISK-FULL"),
                 (PermissionError("denied"), "FILE-IN-USE"), (urllib.error.URLError("x"), "NETWORK"),
                 (TimeoutError("timed out"), "NETWORK"), (FileNotFoundError("gone"), "FILE-MISSING"),
                 (subprocess.CalledProcessError(1, "ffmpeg"), "HELPER-STOPPED"), (KeyError("x"), "UNEXPECTED")]
        for e, code in cases:
            self.assertEqual(plain_code(e), code, e)
            self.assertTrue(plain(e))
        self.assertIn("Settings › Storage", plain(OSError(errno.ENOSPC, "full")))

    def test_user_error_keeps_its_code(self):
        from infra.errors import UserError
        self.assertEqual(UserError("x", "DISK-FULL").code, "DISK-FULL")
        self.assertIsNone(UserError("x").code)

    def test_a_route_answers_the_code(self):
        import tempfile
        from kmtest import window_call
        gone = str(Path(tempfile.mkdtemp()) / "not-here")
        code, out, _ = window_call("add_folder", {"path": gone})
        self.assertEqual((out["ok"], out.get("code")), (False, "FILE-MISSING"), out)
        code, out, _ = window_call("add_files", {"paths": [gone + ".mp3"]})
        self.assertEqual(out["result"][0]["code"], "FILE-MISSING", out)
        code, out, _ = window_call("watch_add", {"path": gone})  # a UserError with no code: none sent
        self.assertFalse(out["ok"])
        self.assertNotIn("code", out)

    def test_every_code_is_documented_and_explained(self):
        import re
        doc = (ROOT / "docs/errors.md").read_text(encoding="utf-8")
        js = "".join((ROOT / f).read_text(encoding="utf-8") for f in ("app/web/parts/error-help.js", "app/web/app-basics/app-basics.js"))
        raised = set()
        for p in (ROOT / "app").rglob("*.py"):
            t = p.read_text(encoding="utf-8", errors="ignore")
            raised |= set(re.findall(r'file_error\("([A-Z-]+)"', t)) | set(re.findall(r'return "([A-Z]+(?:-[A-Z]+)*)"', t)
                                                                               if p.name == "errors.py" else [])
        self.assertGreaterEqual(len(raised), 8)
        for c in raised:
            self.assertIn(f"| {c} |", doc, c)
            self.assertIn(f"'{c}':", js, c)


class LookEditor(unittest.TestCase):
    """F27: the lyrics dragged anywhere in Settings' preview are kept (sub_pos "custom", sub_xy in % of the picture);
    looks saved by name, apart for Study and Karaoke."""
    def test_dragged_place_and_named_looks_kept(self):
        from kmtest import window_call
        look = {"sub_pos": "custom", "sub_xy": [31.5, 40], "kara_style": "dot"}
        names = {"study": [], "karaoke": [{"name": "Mine", "v": look}]}
        code, out, _ = window_call("settings_update", {"values": {"look_karaoke": look, "look_profiles": names}})
        self.assertTrue(out["ok"], out)
        st = out["result"]
        self.assertEqual(st["look_karaoke"]["sub_xy"], [31.5, 40])
        self.assertEqual(st["look_profiles"]["karaoke"][0]["name"], "Mine")
        window_call("settings_update", {"values": {"look_karaoke": None, "look_profiles": None}})

    def test_the_preview_can_be_dragged(self):
        js = (ROOT / "app/web/pages/video-look.js").read_text(encoding="utf-8")
        body = js[js.index("function lookSettings"):]
        self.assertIn("box.onpointerdown", body)
        self.assertIn("sub_pos: 'custom'", body)
        self.assertIn("redrawCtl()", body)  # the panel shows "Moved" after a drag
