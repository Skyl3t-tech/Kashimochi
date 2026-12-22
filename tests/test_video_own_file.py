"""A song's new music video never deletes your own video file (review, 22 Dec): a song added from a video left where
it is names it by its full path, outside the library's videos folder."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import kmtest

kmtest.ROOT  # (importing it puts app/ on the path)


class OldVideo(unittest.TestCase):
    def test_own_file_kept_library_copy_deleted(self):
        import video as vid
        from features.video import api as V
        d = Path(tempfile.mkdtemp())
        lib, mine = d / "videos", d / "My Videos" / "clip.mp4"
        lib.mkdir()
        mine.parent.mkdir()
        mine.write_bytes(b"mine")
        (lib / "s1.mp4").write_bytes(b"copy")
        gone = []
        with mock.patch.object(vid, "VIDEOS", lib), mock.patch.object(V.fs, "delete_soon", side_effect=gone.extend):
            self.assertFalse(V.drop_old_video(str(mine)))
            self.assertFalse(V.drop_old_video("../My Videos/clip.mp4"))
            self.assertTrue(V.drop_old_video("s1.mp4"))
            self.assertFalse(V.drop_old_video(None))
        self.assertEqual(gone, [lib / "s1.mp4"])
        self.assertTrue(mine.exists())


class Sweep(unittest.TestCase):
    def test_key_change_leftovers_swept_downloads_kept(self):
        """*.part.m4a from a key change cut off goes at start; a download's .part stays (it resumes)."""
        from infra import fs
        d = Path(tempfile.mkdtemp())
        for n in ("s1+2.part.m4a", "s1.ios-720.part.mp4", "model.onnx.part", "s1.m4a"):
            (d / n).write_bytes(b"x")
        self.assertEqual(fs.sweep([d]), 2)
        self.assertEqual(sorted(p.name for p in d.iterdir()), ["model.onnx.part", "s1.m4a"])


if __name__ == "__main__":
    unittest.main()
