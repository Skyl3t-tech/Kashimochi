"""Window and playing, B6 (F32 so far): the app's language follows the computer's until one is picked."""
import unittest

import kmtest

ROOT = kmtest.ROOT  # (kmtest sets the data folder)


class AppLanguage(unittest.TestCase):
    """F32: ui_lang "" (a new library) follows the computer; the language the window follows is the base language."""
    def test_default_follows_the_computer(self):
        from store import Settings
        self.assertEqual(Settings.DEFAULTS["ui_lang"], "")

    def test_base_language(self):
        import bases
        self.assertEqual(bases.base_of({"ui_lang": "", "ui_lang_auto": "fr"}), "fr")
        self.assertEqual(bases.base_of({"ui_lang": "ja", "ui_lang_auto": "fr"}), "ja")
        self.assertEqual(bases.base_of({"ui_lang": "", "ui_lang_auto": ""}), "en")
        self.assertEqual(bases.base_of({"base_lang": "ko", "ui_lang": ""}), "ko")


if __name__ == "__main__":
    unittest.main()
