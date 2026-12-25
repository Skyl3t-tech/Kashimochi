"""Songs whose sound file is gone (F07): listed and asked, never reset by themselves at start."""
import unittest

import kmtest


class MissingSound(unittest.TestCase):
    def setUp(self):
        _, self.api, _ = kmtest.app()
        for sid in ("miss1", "miss2"):
            self.api.store.save_song(sid, title=f"Gone {sid}", kind="song", status="ready", audio=f"{sid}.m4a",
                                     url=f"https://www.youtube.com/watch?v={sid}")

    def test_start_does_not_reset(self):
        self.api._repair_missing()
        self.assertEqual(self.api.store.song("miss1")["status"], "ready")
        self.assertEqual(self.api.store.song("miss1")["audio"], "miss1.m4a")

    def test_listed_and_kept(self):
        code, out, _ = kmtest.window_call("missing_songs")
        ids = {s["id"] for s in out["result"]}
        self.assertTrue({"miss1", "miss2"} <= ids, out)
        code, out, _ = kmtest.window_call("missing_fix", {"ids": ["miss1"], "action": "keep"})
        self.assertEqual(out["result"]["done"], 1)
        ids = {s["id"] for s in kmtest.window_call("missing_songs")[1]["result"]}
        self.assertNotIn("miss1", ids)
        self.assertEqual(self.api.store.song("miss1")["status"], "ready")

    def test_remove_only_listed_songs(self):
        self.api.store.save_song("present1", title="Here", kind="song", status="ready", audio="present1.m4a")
        import paths
        paths.AUDIO.mkdir(parents=True, exist_ok=True)
        (paths.AUDIO / "present1.m4a").write_bytes(b"x")
        code, out, _ = kmtest.window_call("missing_fix", {"ids": ["miss2", "present1"], "action": "remove"})
        self.assertEqual(out["result"]["done"], 1)
        self.assertIsNone(self.api.store.song("miss2"))
        self.assertIsNotNone(self.api.store.song("present1"))


if __name__ == "__main__":
    unittest.main()
