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


if __name__ == "__main__":
    unittest.main()
