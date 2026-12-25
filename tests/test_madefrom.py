"""A karaoke version knows which sound it was made from: names written into the tags don't make it look old."""
import shutil
import subprocess
import time
import unittest

import kmtest

_ = kmtest  # (sets the data folders)


@unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
class MadeFrom(unittest.TestCase):
    def test_tags_dont_count_a_new_sound_does(self):
        from features.karaoke import madefrom
        from paths import AUDIO, KARAOKE_DIR
        AUDIO.mkdir(parents=True, exist_ok=True)
        KARAOKE_DIR.mkdir(parents=True, exist_ok=True)
        src, music = AUDIO / "mfsong.m4a", KARAOKE_DIR / "mfsong.m4a"
        make = lambda f, hz, *more: subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"sine=frequency={hz}:duration=1",  # noqa: E731
                                                     "-c:a", "aac", *more, str(f)], check=True)
        make(src, 440)
        make(music, 220)
        self.addCleanup(lambda: [f.unlink(missing_ok=True) for f in (src, music, KARAOKE_DIR / "mfsong.from.json")])
        madefrom.remember("mfsong", src)
        self.assertTrue(madefrom.made_from("mfsong", src, music))
        time.sleep(0.05)
        tagged = src.with_name("t.m4a")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-c", "copy", "-metadata", "title=Lemon", str(tagged)], check=True)
        tagged.replace(src)  # new tags, a new time: the same sound
        self.assertTrue(madefrom.made_from("mfsong", src, music))
        make(src, 880)  # another sound (downloaded again)
        self.assertFalse(madefrom.made_from("mfsong", src, music))


if __name__ == "__main__":
    unittest.main()
