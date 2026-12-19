"""Songs from your own files (F01–F05): names from file names, lyrics beside the file, a file added with its tags and
.lrc, a video with a same-name .srt, a song left where it is (played, found again after a move, marked missing, never
deleted), a folder (size first, Stop and remove), a watched folder, dropped files and "Open with" (handoff)."""
import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

import kmtest

FFMPEG = shutil.which("ffmpeg")


def make_audio(path, title="", artist="", album="", secs=3):
    """A short tone, each with its own pitch (the song's id comes from the content)."""
    import random
    meta = sum([["-metadata", f"{k}={v}"] for k, v in (("title", title), ("artist", artist), ("album", album)) if v], [])
    subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", f"sine=frequency={random.randint(200, 2000)}:duration={secs}", *meta,
                    "-c:a", "libmp3lame" if str(path).endswith(".mp3") else "aac", str(path)], check=True, capture_output=True)
    return Path(path)


def make_video(path, secs=4):
    subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c=blue:s=160x120:d={secs}", "-f", "lavfi",
                    "-i", f"sine=frequency=330:duration={secs}", "-shortest", "-c:v", "mpeg4", "-c:a", "aac", str(path)],
                   check=True, capture_output=True)
    return Path(path)


def wait(fn, secs=30):
    end = time.time() + secs
    while time.time() < end:
        v = fn()
        if v:
            return v
        time.sleep(0.1)
    return fn()


class Names(unittest.TestCase):
    """F05: song names cleaned from file names."""
    def test_noise_and_video_id(self):
        from features.files.read import names_from_file
        self.assertEqual(names_from_file("/x/IU - Love wins all (Official MV) [4K] [dQw4w9WgXcQ].mp4"), ("IU", "Love wins all"))
        self.assertEqual(names_from_file("/x/03. Song_Name [Lyrics].mp3"), ("", "Song Name"))
        self.assertEqual(names_from_file("/x/YOASOBI - アイドル (Live).m4a"), ("YOASOBI", "アイドル"))

    def test_artist_from_the_folders(self):
        from features.files.read import names_from_file
        # "Title - Artist" with the artist's folder further up: Artist\\Album\\file
        self.assertEqual(names_from_file("/m/IU/Palette/Love wins all - IU.mp3"), ("IU", "Love wins all"))
        # the folder right above alone doesn't decide (more often the album or the song)
        self.assertEqual(names_from_file("/m/IU/Love wins all - IU.mp3"), ("Love wins all", "IU"))


class Beside(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp(prefix="km-own-"))

    def test_lrc_before_txt_and_old_encodings(self):
        from features.files.read import lyrics_beside
        (self.d / "a.mp3").write_bytes(b"x")
        (self.d / "a.txt").write_bytes("사랑해".encode("cp949"))
        self.assertEqual(lyrics_beside(self.d / "a.mp3"), ("사랑해", "txt"))
        (self.d / "a.lrc").write_text("[00:01.00]one", encoding="utf-8")
        self.assertEqual(lyrics_beside(self.d / "a.mp3")[1], "lrc")
        self.assertEqual(lyrics_beside(self.d / "b.mp3"), ("", ""))

    def test_identity_from_content(self):
        from features.files.read import file_hash
        a, b, c = self.d / "a.mp3", self.d / "renamed.mp3", self.d / "c.mp3"
        a.write_bytes(os.urandom(3_000_000))
        shutil.copyfile(a, b)
        c.write_bytes(os.urandom(3_000_000))
        self.assertEqual(file_hash(a), file_hash(b))
        self.assertNotEqual(file_hash(a), file_hash(c))

    def test_app_files_refused(self):
        import paths
        from features.files.read import FileError, library_of
        _, api, _ = kmtest.app()
        paths.AUDIO.mkdir(parents=True, exist_ok=True)
        own = paths.AUDIO / "own-test.mp3"
        own.write_bytes(b"x" * 100)
        self.assertTrue(library_of(own))
        self.assertIsNone(library_of(self.d / "a.mp3"))
        with self.assertRaises(FileError) as e:
            api.add_file(own)
        self.assertEqual(e.exception.code, "IN-LIBRARY")
        (self.d / "notes.pdf").write_bytes(b"x")
        with self.assertRaises(FileError) as e:
            api.add_file(self.d / "notes.pdf")
        self.assertEqual(e.exception.code, "FILE-FORMAT")
        (self.d / "renamed.mp3").write_text("not a song, just text", encoding="utf-8")  # a .txt renamed .mp3
        with self.assertRaises(FileError) as e:
            api.add_file(self.d / "renamed.mp3")
        self.assertEqual(e.exception.code, "FILE-FORMAT")

    def test_window_only(self):
        code, out, _ = kmtest.phone_call("add_files", {"paths": [str(self.d / "a.mp3")]})
        self.assertNotEqual(code, 200) if code != 200 else self.assertFalse(out.get("ok"), out)
        code, out, _ = kmtest.phone_call("imports")
        self.assertTrue(out.get("ok"), out)


@unittest.skipUnless(FFMPEG, "needs ffmpeg")
class AddFiles(unittest.TestCase):
    def setUp(self):
        _, self.api, _ = kmtest.app()
        self.d = Path(tempfile.mkdtemp(prefix="km-own-"))
        # no speech model here: the steps after adding (transcription, word timing, genre) are only noted
        self.queued = []
        api = self.api
        for name in ("_queue_timing", "_queue_transcription", "_done"):
            setattr(api, name, (lambda n: lambda sid, *a: self.queued.append((n, sid)))(name))
        self.addCleanup(lambda: [api.__dict__.pop(n, None) for n in ("_queue_timing", "_queue_transcription", "_done")])
        self.addCleanup(self.settle)

    def settle(self):
        """The songs this test added stop before the stand-ins go (no speech model download in the background)."""
        for r in self.api.store.q("SELECT id FROM songs WHERE id LIKE 'file-%' AND status IN ('queued', 'working', 'new')"):
            self.api.cancel(r["id"])
        wait(lambda: not any(step == "file" for _, step, _ in self.api.jobs.snapshot()[1]), 5)

    def song(self, sid):
        return self.api.store.song(sid) or {}

    def test_mp3_with_tags_and_lrc(self):
        import paths
        f = make_audio(self.d / "whatever name.mp3", title="星の歌", artist="歌手", album="最初のアルバム", secs=6)
        (self.d / "whatever name.lrc").write_text("[00:01.00]夜空の星\n[00:03.00]明日も歌う\n", encoding="utf-8")
        r = self.api.add_files([str(f)])[0]
        sid = r["id"]
        self.assertTrue(sid.startswith("file-") and not r["already"])
        s = wait(lambda: self.song(sid).get("status") == "ready" and self.song(sid))
        self.assertTrue(s, self.song(sid))
        self.assertEqual((s["title"], s["artist"], s["album"]), ("星の歌", "歌手", "最初のアルバム"))
        self.assertEqual(s["lang"], "ja")
        self.assertEqual(s["lyrics_source"], "Lyrics file (.lrc)")
        self.assertEqual([l["text"] for l in self.api.store.lines(sid)], ["夜空の星", "明日も歌う"])
        self.assertEqual(self.api.store.lines(sid)[0]["start"], 1.0)
        self.assertTrue((paths.AUDIO / s["audio"]).is_file())  # copied into the library
        self.assertEqual(self.api.add_files([str(f)])[0], {"path": str(f), "id": sid, "already": True})
        self.assertTrue(self.api.song(sid)["audio"].startswith("/media/audio/"))

    def test_plain_lyrics_wait_for_the_transcription(self):
        f = make_audio(self.d / "Artist - Plain.mp3", secs=3)
        (self.d / "Artist - Plain.txt").write_text("hello there\ngoodbye now\n", encoding="utf-8")
        sid = self.api.add_file(f)["id"]
        wait(lambda: self.song(sid).get("lyrics_given"))
        s = self.song(sid)
        self.assertEqual((s["artist"], s["title"]), ("Artist", "Plain"))
        self.assertIn("goodbye now", s["lyrics_given"])
        words = [{"w": w, "s": i * 0.5, "e": i * 0.5 + 0.4} for i, w in enumerate("hello there goodbye now".split())]
        self.assertTrue(self.api._given_lyrics(sid, words))
        self.assertEqual([l["text"] for l in self.api.store.lines(sid)], ["hello there", "goodbye now"])
        self.assertTrue(self.song(sid)["lyrics_source"].startswith("Lyrics file"))

    def test_video_with_srt(self):
        f = make_video(self.d / "clip.mp4", secs=5)
        (self.d / "clip.ja.srt").write_text(
            "1\n00:00:00,500 --> 00:00:01,500\n君の名前\n\n2\n00:00:01,600 --> 00:00:02,500\n夜空の星\n\n"
            "3\n00:00:02,600 --> 00:00:04,000\n明日も歌う\n", encoding="utf-8")
        sid = self.api.add_file(f)["id"]
        s = wait(lambda: self.song(sid).get("status") == "ready" and self.song(sid))
        self.assertTrue(s, self.song(sid))
        self.assertTrue(s["video"] and s["audio"].endswith(".m4a"))
        self.assertEqual(s["lang"], "ja")
        self.assertTrue(s["lyrics_source"].startswith("Subtitles"))
        self.assertEqual(len(self.api.store.lines(sid)), 3)

    def test_left_in_place_played_moved_missing_never_deleted(self):
        f = make_audio(self.d / "Mine - Stay.mp3", secs=3)
        sid = self.api.add_file(f, copy=False)["id"]
        wait(lambda: self.song(sid).get("audio"))
        s = self.song(sid)
        self.assertEqual(s["audio"], str(f))
        url = self.api.song(sid)["audio"]
        self.assertTrue(url.startswith(f"/media/own/{sid}/audio"), url)
        _, _, tok = kmtest.app()
        code, body, _ = kmtest.request(kmtest.window_port(), "GET", url, headers={"X-Token": tok}, raw=True)
        self.assertEqual((code, body), (200, f.read_bytes()))
        code, _, _ = kmtest.request(kmtest.window_port(), "GET", f"/media/own/{sid}/../../x", headers={"X-Token": tok}, raw=True)
        self.assertEqual(code, 404)
        # moved: the same content found again follows its file
        moved = self.d / "sub" / "renamed.mp3"
        moved.parent.mkdir()
        os.replace(f, moved)
        self.api.check_missing()
        self.assertEqual(self.song(sid)["missing"], 1)
        self.assertTrue(self.api.add_file(moved)["already"])
        self.assertEqual((self.song(sid)["source_path"], self.song(sid)["audio"], self.song(sid)["missing"]), (str(moved), str(moved), 0))
        # deleting the song never deletes your file
        self.api._delete_song_op(sid, [str(moved)])
        self.assertIsNone(self.api.store.song(sid))
        self.assertTrue(moved.is_file())

    def test_folder_info_stop_and_remove(self):
        (self.d / "a").mkdir()
        files = [make_audio(self.d / "one.mp3"), make_audio(self.d / "a" / "two.m4a"), make_audio(self.d / "a" / "three.mp3")]
        (self.d / "cover.jpg").write_bytes(b"x")
        info = self.api.folder_info(str(self.d))
        self.assertEqual(info["files"], 3)
        self.assertEqual(info["size"], sum(f.stat().st_size for f in files))
        self.assertTrue(info["copy"] and info["fits"])
        r = self.api.add_folder(str(self.d))
        self.assertEqual(r["files"], 3)
        batch = r["batch"]
        ids = wait(lambda: len(self.api.store.q("SELECT id FROM songs WHERE batch = ?", (batch,))) == 3 and
                   [x["id"] for x in self.api.store.q("SELECT id FROM songs WHERE batch = ?", (batch,))])
        self.assertTrue(ids)
        self.api.stop_import(batch, remove=True)
        self.assertTrue(wait(lambda: all(self.api.store.song(i) is None for i in ids), 20))
        self.assertTrue(all(f.is_file() for f in files))  # your own files stay

    def test_watched_folder(self):
        w = self.d / "watched"
        w.mkdir()
        self.api.watch_add(str(w), copy=False)
        try:
            (w / "still.crdownload").write_bytes(b"x" * 10)
            f = make_audio(w / "New - Arrival.mp3")
            self.api.watch_scan()  # first look: seen
            n = self.api.watch_scan()  # same size and date: steady, added
            self.assertEqual(n, 1)
            from features.files.read import file_hash
            self.assertIsNotNone(self.api.store.song("file-" + file_hash(f)))
            self.assertEqual(self.api.watch_scan(), 0)
        finally:
            self.api.watch_remove(str(w))
        self.assertEqual([x for x in self.api.watch_folders() if x["path"] == str(w)], [])

    def test_drop_and_handoff(self):
        import handoff
        f = make_audio(self.d / "Dropped - Song.mp3")
        q = self.api.events.subscribe()
        r = self.api.handoff_files([str(f), str(self.d / "missing.mp3")])
        self.assertTrue(r["files"][0]["id"])
        self.assertEqual(r["files"][1]["code"], "FILE-MISSING")
        got = []
        while not q.empty():
            got.append(json.loads(q.get()))
        self.assertTrue(any(m["type"] == "files" for m in got))
        # a second start hands its files to the running copy through the window route
        g = make_audio(self.d / "Second - Start.mp3", secs=2)
        _, _, tok = kmtest.app()
        data = Path(tempfile.mkdtemp(prefix="km-run-"))
        (data / handoff.NAME).write_text(json.dumps({"pid": os.getppid(), "port": kmtest.window_port(), "token": tok}))
        self.assertTrue(handoff.pass_to_running(data, [g]))
        from features.files.read import file_hash
        self.assertIsNotNone(self.api.store.song("file-" + file_hash(g)))
        (data / handoff.NAME).write_text(json.dumps({"pid": os.getppid(), "port": kmtest.window_port(), "token": "wrong"}))
        self.assertFalse(handoff.pass_to_running(data, [g]))


if __name__ == "__main__":
    unittest.main()
