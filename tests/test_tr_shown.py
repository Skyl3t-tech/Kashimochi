"""A new translation into a language replaces the one shown into that language (V, 19 Dec)."""
import unittest

import kmtest

_ = kmtest  # the app's path and a test data folder

from features.translation.api import TranslationApi  # noqa: E402


class Shown(TranslationApi):
    def __init__(self, before):
        self.before = before

    def _shown(self, s):
        return list(self.before)


class ShownAfterTest(unittest.TestCase):
    def test_same_language_replaced(self):
        self.assertEqual(Shown(["llm:en"])._shown_after({}, ["builtin:en"]), ["builtin:en"])

    def test_other_language_kept(self):
        self.assertEqual(Shown(["llm:fr"])._shown_after({}, ["builtin:en"]), ["builtin:en", "llm:fr"])

    def test_subtitles_kept(self):
        self.assertEqual(Shown(["subs"])._shown_after({}, ["builtin:en"]), ["builtin:en", "subs"])

    def test_two_at_most(self):
        self.assertEqual(Shown(["llm:fr", "subs"])._shown_after({}, ["builtin:en", "builtin:ja"]), ["builtin:en", "builtin:ja"])


if __name__ == "__main__":
    unittest.main()
