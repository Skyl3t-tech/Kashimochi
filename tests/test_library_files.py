"""Deleting a song frees its files in the library's own folders, also when they're outside DATA (Android keeps the
sounds in the app's media folder; review, 20 Dec), and never a file of yours somewhere else (F08)."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import kmtest

kmtest.ROOT  # (importing it puts app/ on the path)
from features.library import api as L


class LibraryFiles(unittest.TestCase):
    def test_media_folder_outside_data(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            data, media, yours = d / "data", d / "media", d / "Music"
            for x in (data, media / "audio", media / "karaoke", yours):
                x.mkdir(parents=True)
            with mock.patch.object(L, "DATA", data), mock.patch.object(L, "AUDIO", media / "audio"), \
                    mock.patch.object(L, "KARAOKE_DIR", media / "karaoke"):
                self.assertTrue(L.library_file(media / "audio" / "s.m4a"))
                self.assertTrue(L.library_file(media / "karaoke" / "s.m4a"))
                self.assertTrue(L.library_file(data / "covers" / "s.jpg"))
                self.assertFalse(L.library_file(yours / "song.mp3"))
                self.assertFalse(L.library_file(media / "audio" / ".." / ".." / "Music" / "song.mp3"))
                self.assertFalse(L.library_file(media / "other.m4a"))


if __name__ == "__main__":
    unittest.main()
