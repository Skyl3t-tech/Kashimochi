"""The song's names written into the library's own sound file (V, 19 Dec: Show the file said nothing about the song)."""
import json
import shutil
import subprocess
import unittest

import kmtest


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "needs ffmpeg")
class FileTags(unittest.TestCase):
    def test_names_written_into_the_library_copy_only(self):
        _, api, _ = kmtest.app()
        from features.library import filetags
        from paths import AUDIO
        from plat import P
        AUDIO.mkdir(parents=True, exist_ok=True)
        f = AUDIO / "tagsong.m4a"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=1", "-c:a", "aac", str(f)],
                       check=True)
        self.addCleanup(lambda: f.unlink(missing_ok=True))
        s = {"id": "tagsong", "audio": f.name, "title": "Lemon", "title_native": "レモン", "artist": "Kenshi Yonezu",
             "artist_native": "米津玄師", "album": "Lemon"}
        import os
        os.utime(f, (1_000_000_000, 1_000_000_000))
        self.assertTrue(filetags.write(P, s))
        self.assertEqual(int(f.stat().st_mtime), 1_000_000_000)  # its time kept (karaoke versions compare with it)
        tags = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format_tags", "-of", "json", str(f)],
                                         capture_output=True, text=True, check=True).stdout)["format"]["tags"]
        self.assertEqual((tags.get("title"), tags.get("artist"), tags.get("album")), ("レモン", "米津玄師", "Lemon"))
        self.assertEqual(list(AUDIO.glob("*partial*")), [])
        self.assertFalse(filetags.write(P, {**s, "audio": "../elsewhere.m4a"}))  # never outside the library


if __name__ == "__main__":
    unittest.main()
