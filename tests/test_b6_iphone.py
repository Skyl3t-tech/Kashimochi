"""iPhones (F26): a video an iPhone can't play as it is (not H.264, or over 1080p) is made again at most 1080p in the
background, with progress events, and the request doesn't wait; one it can play is copied inside the request."""
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import kmtest

FFMPEG = shutil.which("ffmpeg")


def _has_x264():
    if not FFMPEG:
        return False
    r = subprocess.run([FFMPEG, "-hide_banner", "-encoders"], capture_output=True, text=True)
    return "libx264" in r.stdout


X264 = _has_x264()


def make(path, args):
    subprocess.run([FFMPEG, "-v", "error", "-y", *args, str(path)], check=True, capture_output=True)
    return Path(path)


class Plans(unittest.TestCase):
    def setUp(self):
        _, self.api, _ = kmtest.app()

    def test_no_video_is_an_error_not_a_wait(self):
        self.api.store.save_song("iosnovid", title="T", artist="A", kind="song", status="ready", audio="iosnovid.m4a")
        r = self.api.iphone_prepare("iosnovid~full.mp4")
        self.assertFalse(r["ready"])
        self.assertIn("error", r)
        self.assertFalse(r.get("making"))
        self.assertFalse(self.api.iphone_prepare("../x~full.mp4")["ready"])

    def test_progress_lines(self):
        from features.karaoke.ios import _progress
        got = list(_progress(["frame=1", "out_time_ms=5000000", "out_time_ms=bad", "out_time_ms=20000000"], 10))
        self.assertEqual(got, [0.5, 1.0])

    def test_a_phone_may_ask(self):
        code, out, _ = kmtest.phone_call("iphone_prepare", {"name": "nosuch~full.mp4"})
        self.assertEqual(code, 200, out)
        self.assertFalse(out["result"]["ready"])


@unittest.skipUnless(X264, "needs ffmpeg with libx264")
class Making(unittest.TestCase):
    def setUp(self):
        import paths
        import video as vid
        _, self.api, _ = kmtest.app()
        vid.VIDEOS.mkdir(parents=True, exist_ok=True)
        paths.AUDIO.mkdir(parents=True, exist_ok=True)
        self.vid, self.paths = vid, paths
        self.d = Path(tempfile.mkdtemp(prefix="km-ios-"))

    def song(self, sid, vargs):
        make(self.paths.AUDIO / f"{sid}.m4a", ["-f", "lavfi", "-i", "sine=frequency=440:duration=2", "-c:a", "aac"])
        make(self.vid.VIDEOS / f"{sid}.mp4", vargs)
        self.api.store.save_song(sid, title="T", artist="A", kind="song", status="ready", audio=f"{sid}.m4a", video=f"{sid}.mp4")
        self.addCleanup(self.api.store.delete_song, sid)

    def test_the_voice_mixed_in_at_a_level(self):
        """The Mac's window plays the music and the voice as one sound, at the guide vocal's level (25 Dec)."""
        import re
        import subprocess
        k = self.paths.KARAOKE_DIR
        k.mkdir(parents=True, exist_ok=True)
        make(k / "macmix.m4a", ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo:d=2", "-c:a", "aac"])
        make(k / "macmix.voice.m4a", ["-f", "lavfi", "-i", "sine=frequency=440:duration=2", "-ac", "2", "-c:a", "aac"])

        def loud(level):
            f = self.api._mix_file(f"macmix~{level}.m4a")
            self.assertEqual(f.name, f"macmix.mix{level}.m4a")
            r = subprocess.run([self.paths.tool("ffmpeg"), "-i", str(f), "-af", "volumedetect", "-f", "null", "-"], capture_output=True, text=True)
            return float(re.search(r"mean_volume: (-?[\d.]+) dB", r.stderr).group(1))
        self.assertAlmostEqual(loud(100) - loud(50), 6.0, delta=0.6)
        for bad in ("macmix~0.m4a", "macmix~55.m4a", "macmix~200.m4a", "nosuch~50.m4a"):
            self.assertIsNone(self.api._mix_file(bad))

    def test_tall_video_made_again_in_the_background(self):
        self.song("iostall", ["-f", "lavfi", "-i", "color=c=red:s=160x1300:d=2", "-c:v", "mpeg4"])
        q = self.api.events.subscribe()
        self.addCleanup(self.api.events.unsubscribe, q)
        self.assertIsNone(self.api._ios_video("iostall~full.mp4"))  # the request doesn't wait
        r = self.api.iphone_prepare("iostall~full.mp4")
        self.assertTrue(r.get("making") or r.get("ready"), r)
        ready = None
        while ready is None:
            item = q.get(timeout=120)
            m = json.loads(item)
            if m.get("type") == "iphone.ready" and m.get("name") == "iostall~full.mp4":
                ready = m
        self.assertTrue(ready["ok"], ready)
        self.assertEqual(self.api.iphone_prepare("iostall~full.mp4"), {"ready": True})
        out = self.api._ios_video("iostall~full.mp4")
        v = self.vid.probe(out)["video"][0]
        self.assertEqual(v["codec"], "h264")
        self.assertLessEqual(v["height"], 1080)
        self.assertGreater(v["height"], 0)

    def test_playable_video_copied_at_once(self):
        self.song("iosok", ["-f", "lavfi", "-i", "color=c=blue:s=320x240:d=2", "-c:v", "libx264", "-pix_fmt", "yuv420p"])
        out = self.api._ios_video("iosok~full.mp4", other=False)
        self.assertTrue(out and out.exists(), out)
        self.assertEqual(self.vid.probe(out)["video"][0]["height"], 240)
        self.assertEqual(self.api.iphone_prepare("iosok~full.mp4"), {"ready": True})


if __name__ == "__main__":
    unittest.main()
