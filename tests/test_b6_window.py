"""Window and playing, B6: missed events caught up after a reconnect (F30); the app's language follows the computer's
until one is picked (F32)."""
import unittest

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
