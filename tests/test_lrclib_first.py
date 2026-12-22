"""LRCLIB before the transcription (V, 22 Dec): which entry is surely the song, what's done with it, and lyrics that
aren't what is sung giving way to the transcription. Nothing is asked of the real LRCLIB."""
import json
import unittest

import kmtest

assert kmtest.ROOT

import lyrics as L  # noqa: E402

KO = ["미안해 미안해 하지마 내가 초라해지잖아", "빨간 예쁜 입술로 어서 나를 죽이고 가", "나는 괜찮아 마지막으로 나를 바라봐줘",
      "아무렇지 않은 듯 웃어줘", "네가 보고 싶을 때 기억할 수 있게", "나의 머릿속에 네 얼굴 그릴 수 있게"]
OTHER = ["하늘에서 눈이 내려와", "그대 손을 잡고 걷던 거리", "바람이 불어오는 곳", "노란 꽃잎 떨어지고", "커피 한 잔의 여유", "자정 지난 버스 정류장"]


def lrc(lines, at=10.0):
    return "\n".join(f"[00:{at + 5 * i:05.2f}] {t}" for i, t in enumerate(lines))


def heard(lines, at=10.0):
    return [{"w": w, "s": at + 5 * i + 0.5 * k, "e": at + 5 * i + 0.5 * k + 0.4} for i, t in enumerate(lines)
            for k, w in enumerate(t.split())]


def entry(**kw):
    return {"id": 1, "title": "눈, 코, 입", "artist": "태양", "duration": 229, "synced": True, "text": lrc(KO), **kw}


class Choice(unittest.TestCase):
    def pick(self, *rows, titles=("눈,코,입",), artists=("TAEYANG",), duration=230, lang="ko"):
        return L.lrclib_best(rows, titles, artists, duration, lang)[1]

    def test_bare_title(self):
        self.assertEqual(L.bare_title("눈,코,입 (EYES, NOSE, LIPS) M/V"), "눈,코,입")
        self.assertEqual(L.bare_title("Lemon"), "Lemon")
        self.assertEqual(L.bare_title("Lemon Official Video"), "Lemon")
        self.assertEqual(L.bare_title("(M/V)"), "(M/V)", "never empty")

    def test_the_same_recording(self):
        self.assertEqual(self.pick(entry()), "synced")
        self.assertEqual(self.pick(entry(synced=False, text="\n".join(KO))), "text")
        self.assertEqual(self.pick(entry(duration=250)), "text", "a longer video: the words only")

    def test_not_this_song(self):
        self.assertEqual(self.pick(entry(title="Ringa Linga")), "")
        self.assertEqual(self.pick(entry(artist="BIGBANG")), "", "another artist, same alphabet")
        self.assertEqual(self.pick(entry(title="눈, 코, 입 (Live)")), "")
        self.assertEqual(self.pick(entry(text=lrc(["nun ko ip", "mianhae", "haji ma", "naega"]))), "", "romanised")
        self.assertEqual(self.pick(entry(duration=400)), "", "another artist name and another length")

    def test_heard_share_and_shift(self):
        lines = L.parse_lrc(lrc(KO))
        self.assertGreater(L.heard_share(lines, heard(KO)), 0.9)
        self.assertLess(L.heard_share(lines, heard(OTHER)), 0.2)
        self.assertEqual(L.clock_shift(lines, heard(KO)), 0.0)
        self.assertAlmostEqual(L.clock_shift(lines, heard(KO, 13.0)), 3.0, delta=0.3)


class InTheApp(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _, cls.api, _ = kmtest.app()

    def setUp(self):
        api = self.api
        self.queued = []
        saved = {"check": api.settings.get("check_lrclib"), "json": L.get_json}
        api.settings.update({"check_lrclib": True})
        for name, fn in (("_queue_transcription", lambda sid, m: self.queued.append("transcribe")),
                         ("_queue_timing", lambda sid: self.queued.append("timing")), ("_done", lambda sid: None),
                         ("_auto_translate", lambda sid: None)):
            setattr(api, name, fn)

        def back():
            L.get_json = saved["json"]
            api.settings.update({"check_lrclib": saved["check"]})
            for n in ("_queue_transcription", "_queue_timing", "_done", "_auto_translate"):
                api.__dict__.pop(n, None)
        self.addCleanup(back)

    def song(self, sid, duration=230, **kw):
        self.api.store.save_song(sid, title="눈,코,입", artist="TAEYANG", kind="song", lang="ko", duration=duration,
                                 status="working", audio=f"{sid}.m4a", **kw)
        self.addCleanup(self.api.store.delete_song, sid)

    def lrclib(self, lines=KO, duration=229):
        L.get_json = lambda url, timeout=20: [{"id": 7, "trackName": "눈, 코, 입", "artistName": "태양", "duration": duration,
                                               "syncedLyrics": lrc(lines)}]

    def go(self, sid):
        found, how = self.api._lrclib_first(sid)
        if how == "synced":
            self.api._use_found(sid, found)
        else:
            self.api._transcribe_with(sid, found)
        return how

    def texts(self, sid):
        return [l["text"] for l in self.api.store.lines(sid)]

    def test_synced_lyrics_are_used_without_a_transcription(self):
        self.song("lf1")
        self.lrclib()
        self.assertEqual(self.go("lf1"), "synced")
        s = self.api.store.song("lf1")
        self.assertEqual((s["status"], s["lyrics_source"]), ("ready", "LRCLIB"))
        self.assertEqual(self.texts("lf1"), KO)
        self.assertEqual(self.queued, ["timing"])
        self.api._check_found("lf1", heard(KO, 13.0), "turbo")
        self.assertAlmostEqual(self.api.store.lines("lf1")[0]["start"], 13.0, delta=0.3, msg="moved to fit the recording")
        self.assertEqual(self.texts("lf1"), KO)
        self.api._check_found("lf1", heard(OTHER), "turbo")
        self.assertTrue(self.api.store.song("lf1")["lyrics_source"].startswith("Transcription"))
        self.assertNotIn(KO[0], self.texts("lf1"))

    def test_another_length_the_words_are_timed_from_the_transcription(self):
        self.song("lf2", duration=260)
        self.lrclib()
        self.assertEqual(self.go("lf2"), "text")
        self.assertEqual(self.queued, ["transcribe"])
        self.assertTrue(self.api._given_lyrics("lf2", heard(KO, 40.0)))
        self.assertEqual(self.api.store.song("lf2")["lyrics_source"], "LRCLIB (timed from the transcription)")
        self.assertAlmostEqual(self.api.store.lines("lf2")[0]["start"], 40.0, delta=0.5)

    def test_words_that_arent_sung_are_dropped(self):
        self.song("lf3", duration=260)
        self.lrclib()
        self.go("lf3")
        self.assertFalse(self.api._given_lyrics("lf3", heard(OTHER)))
        self.assertFalse(self.api.store.song("lf3")["lyrics_given"])

    def test_nothing_there_or_no_connection_or_switched_off(self):
        self.song("lf4")
        L.get_json = lambda url, timeout=20: []
        self.assertEqual(self.go("lf4"), "")

        def down(url, timeout=20):
            raise OSError("no network")
        L.get_json = down
        self.assertEqual(self.go("lf4"), "")
        self.api.settings.update({"check_lrclib": False})
        self.lrclib()
        self.assertEqual(self.go("lf4"), "")
        self.assertEqual(self.queued, ["transcribe"] * 3)
        self.assertEqual(json.dumps(self.texts("lf4")), "[]")


if __name__ == "__main__":
    unittest.main()
