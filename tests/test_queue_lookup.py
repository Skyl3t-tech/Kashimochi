"""The queue panel's own YouTube search (V, 23 Dec: only a guest's phone could look a song up), and the party's
addresses, asked every few seconds, never waiting for the system."""
import json
import threading
import time
import unittest

import kmtest

from features.phone import net  # noqa: E402  (after kmtest put app/ on the path)
import media  # noqa: E402


class QueueLookup(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _, cls.api, _ = kmtest.app()

    def test_search_then_in_the_queue(self):
        api, run, submit = self.api, media.run, self.api.jobs.submit
        media.run = lambda argv, timeout=0: (0, json.dumps({"entries": [
            {"id": "abcdefghijk", "title": "Lemon", "channel": "Kenshi", "duration": 256},
            {"id": "live0000000", "title": "Live", "live_status": "is_live"}]}), "")
        api.jobs.submit = lambda *a, **k: 1
        saved = api.settings.get("kara_queue"), api.settings.get("kara_queue_by")
        try:
            rows = api.queue_search("lemon")
            self.assertEqual([r["title"] for r in rows], ["Lemon"])
            sid = api.queue_add_link(rows[0]["url"])["id"]
            self.assertIn(sid, api.settings.get("kara_queue"))
            self.assertNotIn(sid, api.settings.get("kara_queue_by"), "nobody's name on it: it's the computer's own")
            self.assertEqual(api.store.song(sid)["auto_kara"], 1)
            with self.assertRaises(Exception):
                api.queue_add_link("https://example.com/x")
            api.store.delete_song(sid)
        finally:
            media.run, api.jobs.submit = run, submit
            api.settings.update({"kara_queue": saved[0], "kara_queue_by": saved[1]})


class Addresses(unittest.TestCase):
    def test_an_old_answer_is_given_at_once_and_asked_again(self):
        asked, go = [], threading.Event()

        def slow():
            asked.append(1)
            go.wait(5)
            return [{"addr": "192.168.1.9"}]
        saved = dict(net._cache), net._windows, net._mac, net._linux
        net._windows = net._mac = net._linux = slow
        net._cache.update(t=0, v=[{"addr": "192.168.1.5"}])
        try:
            t = time.time()
            for _ in range(3):
                self.assertEqual(net.interfaces(refresh=True)[0]["addr"], "192.168.1.5")
            self.assertLess(time.time() - t, 0.5)
            go.set()
            for _ in range(50):
                if net._cache["v"][0]["addr"] == "192.168.1.9":
                    break
                time.sleep(0.05)
            self.assertEqual(net.interfaces(refresh=True)[0]["addr"], "192.168.1.9")
            self.assertEqual(len(asked), 1, "one question at a time")
        finally:
            go.set()
            net._cache.update(saved[0])
            net._windows, net._mac, net._linux = saved[1:]


if __name__ == "__main__":
    unittest.main()
