"""Korean words as they're written in the line (cards, stand-out words), like Japanese; and a phone's Kiwi answers read
the same as the computer's (lang/ko_java.py)."""
import importlib.util
import unittest
from pathlib import Path

import kmtest

assert kmtest.ROOT

from lang import ko_java  # noqa: E402

HAVE = importlib.util.find_spec("kiwipiepy") is not None


class PhoneAnswers(unittest.TestCase):
    def test_tags(self):
        self.assertEqual([ko_java.tag_name(n) for n in (1, 4, 9, 18, 42, 52, -124, -123)],
                         ["NNG", "VV", "VX", "XR", "JKO", "ETM", "VV-I", "VA-I"])

    def test_places_count_characters(self):
        text = "해 😀 너를"
        got = ko_java.parse("해\t1\t0\t1\n😀\t38\t2\t2\n너\t8\t5\t1\n를\t42\t6\t1\n", text)
        self.assertEqual([text[t.start:t.start + t.len] for t in got], ["해", "😀", "너", "를"])


@unittest.skipUnless(HAVE, "kiwipiepy isn't installed here")
class Forms(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from lang.ko import Korean
        cls.K = Korean(Path("."))

    def form(self, line, lemma):
        return self.K.word_forms(line)[lemma][0::2][:2]

    def test_as_written_with_its_helper_verbs(self):
        for line, lemma, form, how in (
                ("왜 너를 지우지 못해", "지우다", "지우지 못해", "negative"),
                ("떠나지 않은 사람", "떠나다", "떠나지 않은", "negative"),
                ("네가 보고 싶을 때", "보다", "보고 싶을", "describing form"),
                ("혼자 울고 있어", "울다", "울고 있어", "ongoing"),
                ("이제 가야 해", "가다", "가야 해", "must"),
                ("넌 떠나버렸는데", "떠나다", "떠나버렸는데", "past"),
                ("내가 부족했었나 봐", "부족하다", "부족했었나 봐", "past"),
                ("빨간 예쁜 입술로", "예쁘다", "예쁜", "describing form"),
                ("떨림을 느껴", "떨리다", "떨림", "noun form"),
                ("나를 도와주세요", "돕다", "도와주세요", ""),
                ("나를 죽이고 가", "죽이다", "죽이고", "")):
            self.assertEqual(self.form(line, lemma), (form, how), line)
        self.assertEqual({"너", "지우다"} & set(self.K.word_forms("왜 너를 지우지 못해")), {"너", "지우다"})
        self.assertNotIn("하다", self.K.word_forms("왜 너를 지우지 못해"), "못해 is a helper verb there")


if __name__ == "__main__":
    unittest.main()
