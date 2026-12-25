"""The test runner itself and the app's name module (R0)."""
import unittest

import kmtest  # sets the data folder and the import path


class TestBasics(unittest.TestCase):
    def test_appname_is_the_one_place(self):
        import appname
        import version
        self.assertEqual(version.GITHUB_REPO, appname.REPO)
        for k in ("NAME", "SLUG", "APP_ID", "DATA_ID", "REPO", "OLD_NAMES", "ANKI_ID_FIELD"):
            self.assertTrue(getattr(appname, k), k)

    def test_data_folder_is_temporary(self):
        import paths
        self.assertIn("km-tests-", str(paths.DATA))
        self.assertTrue((kmtest.ROOT / "app" / "appname.py").exists())


if __name__ == "__main__":
    unittest.main()
