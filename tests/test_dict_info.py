"""boot's dictionary list is kept between starts and counted again only when a dictionary file changes (review, 20 Dec:
counting the big dictionaries took most of boot's 0.9 s)."""
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import kmtest
from features.settings import api as SA

kmtest.ROOT  # (importing it puts app/ on the path)


def make_dict(p, n):
    db = sqlite3.connect(p)
    db.execute("CREATE TABLE meta (key TEXT, value TEXT)")
    db.execute("CREATE TABLE entries (id INTEGER)")
    db.executemany("INSERT INTO entries VALUES (?)", [(i,) for i in range(n)])
    db.commit()
    db.close()


class DictInfo(unittest.TestCase):
    def test_kept_until_the_file_changes(self):
        d = Path(tempfile.mkdtemp())
        make_dict(d / "en.db", 3)
        import lang
        with mock.patch.object(SA, "DICTS", d), mock.patch.object(SA, "DICT_INFO", d / "info.json"), \
                mock.patch.dict(lang._cache, clear=True):
            self.assertEqual(SA.dict_infos()["en"]["entries"], 3)
            self.assertIn("en", json.loads((d / "info.json").read_text()))
            with mock.patch("lang.base.Language.dict_info", side_effect=AssertionError("must not count")):
                self.assertEqual(SA.dict_infos()["en"]["entries"], 3)
            loc = lang.get("en", d)._local.__dict__
            for v in list(loc.values()):  # (Windows can't delete a file still open)
                getattr(v, "close", lambda: None)()
            loc.clear()
            (d / "en.db").unlink()
            make_dict(d / "en.db", 5)
            got = SA.dict_infos()["en"]["entries"]
            self.assertEqual(got, 5)
            self.assertEqual(SA.dict_infos()["ko"], {"installed": False})


if __name__ == "__main__":
    unittest.main()
