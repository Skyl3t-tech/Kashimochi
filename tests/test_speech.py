"""Hear a word or line (report C item 1): the platform's Speech hook and the desktop voices (plat/desktop_speech.py)
with stand-in programs (nothing is said aloud): the voice picked for a language, the text never on a command line,
one thing said at a time, a missing voice telling where to add one, and the window's /api/speak route."""
import base64
import subprocess
import unittest
from types import SimpleNamespace

import kmtest

from plat import NotAvailable
from plat.base import Platform, Speech
from plat.desktop_speech import DesktopSpeech

SAY_LIST = """Alex                en_US    # Most people recognize me by my voice.
Kyoko               ja_JP    # こんにちは、私の名前はKyokoです。
Yuna                ko_KR    # 안녕하세요. 제 이름은 유나입니다.
"""
WIN_LIST = "onecore\tMicrosoft Haruka\tja-JP\nsapi\tMicrosoft Zira Desktop\ten-US\n"


class FakeProc:
    def __init__(self, argv, **kw):
        self.argv, self.kw, self.killed, self.written = argv, kw, False, b""
        self.stdin = self if kw.get("stdin") == subprocess.PIPE else None

    def write(self, b):
        self.written += b

    def close(self):
        pass

    def poll(self):
        return None if not self.killed else -9

    def kill(self):
        self.killed = True


def fake(system, listing, which=lambda name: None):
    procs = []

    def popen(argv, **kw):
        p = FakeProc(argv, **kw)
        procs.append(p)
        return p

    def run(argv, **kw):
        return SimpleNamespace(returncode=0, stdout=listing.encode("utf-8"), stderr=b"")
    return DesktopSpeech(system=system, popen=popen, run=run, which=which), procs


class SpeechTest(unittest.TestCase):
    def test_platform_has_a_speech_hook_by_default(self):
        # Android (and any platform that doesn't fill it in) gets the base Speech: no voices, a plain NotAvailable
        p = Platform("x", None, None, None, None, None, None, None)
        self.assertIsInstance(p.speech, Speech)
        self.assertEqual(p.speech.voices(), [])
        with self.assertRaises(NotAvailable):
            p.speech.speak("こんにちは", "ja")

    def test_mac_say_picks_the_language_voice_and_reads_stdin(self):
        sp, procs = fake("darwin", SAY_LIST)
        self.assertEqual(sp.voice_for("ja")["name"], "Kyoko")
        sp.speak("-v Alex 君の名は", "ja", rate=1.0)
        p = procs[-1]
        self.assertEqual(p.argv[:3], ["say", "-v", "Kyoko"])
        self.assertNotIn("君の名は", " ".join(p.argv))  # the text goes in on stdin, never as an argument
        self.assertEqual(p.written.decode("utf-8"), "-v Alex 君の名は")

    def test_one_thing_at_a_time(self):
        sp, procs = fake("darwin", SAY_LIST)
        sp.speak("하나", "ko")
        sp.speak("둘", "ko")
        self.assertTrue(procs[0].killed)
        self.assertFalse(procs[1].killed)
        sp.stop()
        self.assertTrue(procs[1].killed)

    def test_no_voice_says_where_to_add_one(self):
        sp, _ = fake("darwin", SAY_LIST)
        with self.assertRaises(NotAvailable) as c:
            sp.speak("你好", "zh")
        self.assertIn("Chinese", str(c.exception))
        self.assertIn("Spoken Content", str(c.exception))
        sp, _ = fake("win32", WIN_LIST)
        with self.assertRaises(NotAvailable) as c:
            sp.speak("안녕", "ko")
        self.assertIn("Time & language", str(c.exception))

    def test_windows_text_only_in_the_environment(self):
        sp, procs = fake("win32", WIN_LIST)
        self.assertEqual([v["lang"] for v in sp.voices()], ["ja-JP", "en-US"])
        text = "'; Remove-Item C:\\ -Recurse; '" + "あ" * 600
        sp.speak(text, "ja", rate=3)
        p = procs[-1]
        self.assertEqual(p.argv[0], "powershell")
        self.assertIn("-EncodedCommand", p.argv)
        self.assertNotIn("Remove-Item C:", base64.b64decode(p.argv[-1]).decode("utf-16-le"))
        env = p.kw["env"]
        said = base64.b64decode(env["KM_SAY_TEXT"]).decode("utf-8")
        self.assertTrue(said.startswith("'; Remove-Item"))
        self.assertEqual(len(said), 500)  # capped
        self.assertEqual(env["KM_SAY_LANG"], "ja")
        self.assertEqual(env["KM_SAY_RATE"], "1.50")  # kept within 0.5–1.5

    def test_odd_language_codes_refused(self):
        sp, procs = fake("win32", WIN_LIST)
        with self.assertRaises(NotAvailable):
            sp.speak("x", "ja*'; calc")
        self.assertEqual(procs, [])
        sp.speak("   ", "ja")  # nothing to say: nothing started
        self.assertEqual(procs, [])

    def test_window_route(self):
        import plat
        sp, procs = fake("darwin", SAY_LIST)
        old = plat.P.speech
        plat.P.speech = sp
        try:
            st, out, _ = kmtest.window_call("speak", {"text": "ありがとう", "lang": "ja"})
            self.assertEqual((st, out.get("ok")), (200, True))
            self.assertEqual(procs[-1].written.decode("utf-8"), "ありがとう")
            st, out, _ = kmtest.window_call("speak", {"text": "谢谢", "lang": "zh"})
            self.assertFalse(out.get("ok"))
            self.assertIn("no Chinese voice", out.get("error", ""))
            st, out, _ = kmtest.window_call("speech_voices")
            self.assertEqual([v["name"] for v in out["result"]], ["Alex", "Kyoko", "Yuna"])
            # a phone can't make the computer talk
            st, out, _ = kmtest.phone_call("speak", {"text": "x", "lang": "ja"})
            self.assertNotEqual(out.get("ok"), True)
        finally:
            plat.P.speech = old


if __name__ == "__main__":
    unittest.main()
