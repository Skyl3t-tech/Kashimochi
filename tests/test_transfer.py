"""Computer → phone (R8, features/transfer): the computer's window, manifest and files (only to a paired phone, only
while open, only by number); the phone's checks on what it is sent; and a whole transfer into a real Android-mode app
in its own process (its own folders, the songs' sound outside its data folder), resumed after a cut, then put in
place at its next start.

    python tests/run.py transfer
"""
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

import kmtest
from kmtest import phone_call, phone_server, request, window_call, window_port

APP = kmtest.ROOT / "app"


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def library():
    """A small library on the "computer": a song with sound, a cover and karaoke files, one whose file was left
    where it is (an absolute path), a deck with a reviewed card, and a job row."""
    _, api, _ = kmtest.app()
    import paths
    for d in (paths.AUDIO, paths.COVERS, paths.KARAOKE_DIR):
        d.mkdir(parents=True, exist_ok=True)
    (paths.AUDIO / "xfsong1.m4a").write_bytes(os.urandom(700_000))
    (paths.COVERS / "xfsong1.jpg").write_bytes(os.urandom(5000))
    (paths.KARAOKE_DIR / "xfsong1.m4a").write_bytes(os.urandom(300_000))
    (paths.KARAOKE_DIR / "xfsong1.k+1.m4a").write_bytes(os.urandom(1000))  # a song in another key has a + in its name
    (paths.KARAOKE_DIR / "xfsong1.align.json").write_text('{"lines": []}', encoding="utf-8")
    (paths.AUDIO / "half.partial.m4a").write_bytes(b"cut")  # a result being written: never sent
    own = Path(tempfile.mkdtemp()) / "My Song.mp3"
    own.write_bytes(os.urandom(200_000))
    api.store.save_song("xfsong1", title="Sent", artist="A", kind="song", status="ready", audio="xfsong1.m4a",
                        thumb="xfsong1.jpg")
    api.store.save_song("xfown1", title="Own", artist="B", kind="song", status="ready", audio=str(own),
                        source_path=str(own), file_copy=0)
    if _has(api, "jobs"):
        api.store.x("INSERT OR REPLACE INTO jobs(id, song, step, state) VALUES(987654, 'xfsong1', 'transcribe', 'failed')")
    return api, own


def _has(api, table):
    return bool(api.store.q("SELECT name FROM sqlite_master WHERE type = 'table' AND name = ?", (table,)))


def lan_get(port, path, key=None, headers=None):
    return request(port, "GET", path, None, {**({"X-Token": key} if key else {}), **(headers or {})}, raw=True)


class ComputerSide(unittest.TestCase):
    def setUp(self):
        self.api, self.own = library()
        self.port, self.key = phone_server()

    def tearDown(self):
        window_call("transfer_close")

    def wait_ready(self):
        for _ in range(200):
            st = window_call("transfer_status")[1]["result"]
            if st["state"] != "preparing":
                return st
            time.sleep(0.05)
        self.fail("the copy wasn't made")

    def test_closed_window_answers_nothing(self):
        code, out, _ = phone_call("transfer_manifest")
        self.assertFalse(out["ok"])
        self.assertIn("Send my songs", out["error"])
        self.assertEqual(lan_get(self.port, "/xfer/abc/0", self.key)[0], 404)

    def test_manifest_and_files(self):
        st = window_call("transfer_open")[1]["result"]
        self.assertTrue(st["open"])
        self.assertTrue(st["pair"]["code"])
        st = self.wait_ready()
        self.assertEqual(st["state"], "ready", st)
        man = phone_call("transfer_manifest")[1]["result"]
        names = {f["name"]: f for f in man["files"]}
        self.assertEqual(man["files"][0]["name"], "library.db")
        for n in ("audio/xfsong1.m4a", "covers/xfsong1.jpg", "karaoke/xfsong1.m4a", "karaoke/xfsong1.align.json",
                  "audio/own-xfown1.mp3"):
            self.assertIn(n, names)
        self.assertNotIn("audio/half.partial.m4a", names)
        self.assertFalse(any("settings" in n for n in names), "settings stay on the computer")
        # a file by its number, whole and from the middle (a cut transfer resumes)
        f = names["audio/xfsong1.m4a"]
        code, body, _ = lan_get(self.port, f"/xfer/{man['id']}/{f['n']}", self.key)
        self.assertEqual(code, 200)
        self.assertEqual(hashlib.sha256(body).hexdigest(), f["sha256"])
        code, part, hdr = lan_get(self.port, f"/xfer/{man['id']}/{f['n']}", self.key, {"Range": "bytes=1000-"})
        self.assertEqual(code, 206)
        self.assertEqual(part, body[1000:])
        # the copy of the library: the own file renamed, no job rows
        db = sqlite3.connect(str(next(Path(x["path"]) for x in self.api._xfer["files"] if x["name"] == "library.db")))
        self.assertEqual(db.execute("SELECT audio, file_copy FROM songs WHERE id = 'xfown1'").fetchone(), ("own-xfown1.mp3", 1))
        if _has(self.api, "jobs"):
            self.assertEqual(db.execute("SELECT COUNT(*) FROM jobs").fetchone()[0], 0)
        db.close()
        # the computer's own library is unchanged
        self.assertEqual(self.api.store.song("xfown1")["audio"], str(self.own))

    def test_only_paired_phones_only_numbers_only_while_open(self):
        window_call("transfer_open")
        self.wait_ready()
        xid = self.api._xfer["id"]
        self.assertEqual(lan_get(self.port, f"/xfer/{xid}/0")[0], 403, "no key")
        self.assertEqual(lan_get(self.port, f"/xfer/{xid}/0", "not-a-key")[0], 403, "unknown key")
        self.assertEqual(lan_get(self.port, f"/xfer/{xid}/0", self.key)[0], 200)
        for bad in (f"/xfer/{xid}/999", f"/xfer/{xid}/-1", "/xfer/other/0", f"/xfer/{xid}/..%2F..%2Fsettings.json",
                    f"/xfer/{xid}/0/../../settings.json", f"/xfer/{xid}/audio%2Fxfsong1.m4a"):
            self.assertIn(lan_get(self.port, bad, self.key)[0], (403, 404), bad)
        # the window's own server doesn't serve them
        code, _, _ = request(window_port(), "GET", f"/xfer/{xid}/0", None, {"X-Token": kmtest.app()[2]}, raw=True)
        self.assertEqual(code, 404)
        # a web page can't rename itself to reach the phones' server
        self.assertEqual(lan_get(self.port, f"/xfer/{xid}/0", self.key, {"Host": "evil.example"})[0], 403)
        # a file of the list that can't be read right now: 503, the phone tries again
        n = next(i for i, f in enumerate(self.api._xfer["files"]) if f["path"] == self.own)
        self.own.rename(self.own.with_suffix(".away"))
        self.assertEqual(lan_get(self.port, f"/xfer/{xid}/{n}", self.key)[0], 503)
        self.own.with_suffix(".away").rename(self.own)
        # the window ran out: nothing more
        self.api._xfer["until"] = time.time() - 1
        self.assertEqual(lan_get(self.port, f"/xfer/{xid}/0", self.key)[0], 404)
        self.assertFalse(phone_call("transfer_manifest")[1]["ok"])

    def test_phones_cannot_open_or_close_it(self):
        for name in ("transfer_open", "transfer_close", "transfer_status", "pull_start", "pull_status", "pull_stop"):
            code, out, _ = phone_call(name)
            self.assertEqual(code, 403, name)


class PhoneChecks(unittest.TestCase):
    def test_addresses(self):
        from features.transfer.pull import parse_address
        from infra.errors import UserError
        self.assertEqual(parse_address("192.168.1.20:47281"), ("192.168.1.20", 47281, ""))
        self.assertEqual(parse_address("http://10.0.0.5:47280/?pair=ABCD-EFGH"), ("10.0.0.5", 47280, "ABCD-EFGH"))
        self.assertEqual(parse_address(" 192.168.1.20 ", "WXYZ-2345"), ("192.168.1.20", 47280, "WXYZ-2345"))
        for bad in ("", "example.com:47280", "8.8.8.8:47280", "https://192.168.1.20:47280/", "169.254.1.1:47280",
                    "file:///etc/passwd", "192.168.1.20:port"):
            with self.assertRaises(UserError, msg=bad):
                parse_address(bad)

    def test_manifest_names(self):
        from features.transfer.pull import checked_files
        from infra.errors import UserError
        h = "a" * 64
        ok = {"files": [{"n": 0, "name": "library.db", "size": 10, "sha256": h},
                        {"n": 1, "name": "audio/x.m4a", "size": 10, "sha256": "b" * 64}]}
        self.assertEqual(len(checked_files(ok)), 2)
        for name in ("karaoke/Youtube-43sVd39aiAw.k+1.voice.m4a", "audio/own-1.mp3", "karaoke/a b (1).m4a", "covers/花.jpg"):
            good = {"files": ok["files"] + [{"n": 2, "name": name, "size": 1, "sha256": "c" * 64}]}
            self.assertEqual(len(checked_files(good)), 3, name)
        for name in ("../library.db", "audio/../x", "audio/sub/x.m4a", "settings.json", "bin/x", "audio/.hidden",
                     "/etc/x", "audio\\x", "audio/", "audio/x:y", "audio/..", "audio/a\nb"):
            bad = {"files": ok["files"] + [{"n": 2, "name": name, "size": 1, "sha256": h}]}
            with self.assertRaises(UserError, msg=name):
                checked_files(bad)
        with self.assertRaises(UserError):
            checked_files({"files": ok["files"][1:]})  # no library
        with self.assertRaises(UserError):
            checked_files({"files": [dict(ok["files"][0], sha256="zz")]})
        with self.assertRaises(UserError):
            checked_files({"files": [dict(ok["files"][0], size=-1)]})


PHONE = r"""
import json, sys, time, urllib.request
import main_android
port = main_android.start('tok', json.dumps({'data': D + '/data', 'media': D + '/media', 'models': D + '/models',
                                             'native': D + '/native'}))
def call(n, **a):
    r = urllib.request.Request(f'http://127.0.0.1:{port}/api/' + n, data=json.dumps(a).encode(),
                               headers={'X-Token': 'tok', 'Content-Type': 'application/json'})
    return json.loads(urllib.request.urlopen(r, timeout=30).read())
out = {}
if MODE == 'pair':
    out['pair'] = call('pull_pair', address=ADDR, code=CODE)
elif MODE.startswith('pull'):
    store = main_android._STATE['api'].store
    if not store.song('phoneown'):
        store.save_song('phoneown', title='Only here', kind='song', status='ready', audio='gone.m4a')
    if MODE == 'pull-busy':
        main_android._STATE['api'].kara['phoneown'] = {'progress': 0}
    if MODE == 'pull-add':  # a word reviewed here, and the phone's own version of a song the computer has too
        store.save_song('xfsong1', title='Mine', kind='song', status='ready')
        api_ = main_android._STATE['api']
        did = store.x("INSERT INTO decks(name, lang, kinds) VALUES('Deck', 'ja', '[]')")
        nid = store.x("INSERT INTO notes(deck_id, lang, lemma, meaning) VALUES(?, 'ja', '花', 'mine')", (did,))
        cid = store.x("INSERT INTO cards(note_id, kind, due, state, reps) VALUES(?, 'recognition', '2030-01-01', 2, 5)", (nid,))
        store.x("INSERT INTO reviews(card_id, rating, at) VALUES(?, 3, '2026-12-20T10:00:00')", (cid,))
    out['unasked'] = call('pull_start', address=ADDR, code=CODE)
    out['start'] = call('pull_start', address=ADDR, code=CODE, how='add' if MODE == 'pull-add' else 'replace')
    for _ in range(600):
        st = call('pull_status')['result']
        if st['state'] != 'working':
            break
        time.sleep(0.1)
    out['status'] = st
    if MODE == 'pull-busy':  # a song is being worked on: the library waits, then comes in
        out['before'] = [x['id'] for x in call('songs')['result']]
        main_android._STATE['api'].kara.clear()
        for _ in range(100):
            out['status'] = call('pull_status')['result']
            if out['status']['placed']:
                break
            time.sleep(0.1)
    # the same running app: its library is the computer's now, and it can be written to
    out['songs'] = [x['id'] for x in call('songs')['result']]
    out['titles'] = {x['id']: x['title'] for x in call('songs')['result']}
    out['words'] = store.q("SELECT d.name, n.lemma, n.meaning, n.uid, c.reps, (SELECT COUNT(*) FROM reviews r WHERE r.card_id = c.id) AS n "
                           "FROM notes n JOIN decks d ON d.id = n.deck_id JOIN cards c ON c.note_id = n.id ORDER BY n.lemma")
    out['kept'] = call('kept_songs')['result']
    if MODE == 'pull-back':
        out['back'] = call('kept_add')
        out['after'] = [x['id'] for x in call('songs')['result']]
        out['kept_after'] = call('kept_songs')['result']
    out['edit'] = call('song_meta', id='xfsong1', values={'bpm': 120}) if 'xfsong1' in out['songs'] else None
else:
    out['boot'] = call('boot')['ok']
sys.__stdout__.write(json.dumps(out) + chr(10))
"""


def run_phone(d, mode, addr="", code=""):
    env = {k: v for k, v in os.environ.items() if not k.startswith("LYRICARDS_")}
    env["KM_PLATFORM"] = "android"
    src = f"D = {str(d)!r}\nMODE = {mode!r}\nADDR = {addr!r}\nCODE = {code!r}\n" + PHONE
    p = subprocess.run([sys.executable, "-c", src], cwd=str(APP), capture_output=True, text=True, timeout=180, env=env)
    assert p.returncode == 0, p.stderr[-2000:] + p.stdout[-500:]
    return json.loads(p.stdout.strip().splitlines()[-1])


class WholeTransfer(unittest.TestCase):
    """The computer (this process) sends; a real app in Android mode (another process) gets."""

    def setUp(self):
        self.api, self.own = library()
        self.port, _ = phone_server()

    def tearDown(self):
        window_call("transfer_close")

    def test_pull_resume_and_put_in_place(self):
        st = window_call("transfer_open")[1]["result"]
        for _ in range(200):
            if self.api._xfer["state"] == "ready":
                break
            time.sleep(0.05)
        files = {f["name"]: f for f in self.api._xfer["files"]}
        d = Path(tempfile.mkdtemp(prefix="km-phone-"))
        # a cut transfer: half of one file already there, and a damaged piece of another
        stage = d / "media" / "transfer-in"
        stage.mkdir(parents=True)
        a = files["audio/xfsong1.m4a"]
        (stage / (a["sha256"] + ".part")).write_bytes(Path(a["path"]).read_bytes()[:350_000])
        k = files["karaoke/xfsong1.m4a"]
        (stage / (k["sha256"] + ".part")).write_bytes(b"\0" * 1000)
        import httpd
        ranges = []
        real = httpd.Handler._file

        cut = []

        def spy(h, p):
            ranges.append((p.name, h.headers.get("Range")))
            if p.name == "My Song.mp3" and not cut:  # its drive goes away in the middle (V, 22 Dec), then is back
                cut.append(1)
                h.send_response(200)
                h.send_header("Content-Length", str(p.stat().st_size))
                h.end_headers()
                h.wfile.write(p.read_bytes()[:50_000])
                h.close_connection = True
                return None
            return real(h, p)
        httpd.LanHandler._file = spy
        try:
            out = run_phone(d, "pull", f"127.0.0.1:{self.port}", st["pair"]["code"])
        finally:
            del httpd.LanHandler._file
        self.assertTrue(out["start"]["ok"], out)
        self.assertEqual(out["status"]["state"], "done", out["status"])
        self.assertEqual(out["status"]["songs"], self.api.store.one("SELECT COUNT(*) AS n FROM songs")["n"])
        self.assertIn(("xfsong1.m4a", "bytes=350000-"), ranges, "the half file was resumed, not sent again")
        self.assertIn(("My Song.mp3", "bytes=50000-"), ranges, "a cut in the middle carries on by itself")
        # the songs' files in the phone's own folders (sound outside its data folder), each the same bytes
        self.assertEqual(sha(d / "media" / "audio" / "xfsong1.m4a"), a["sha256"])
        self.assertEqual(sha(d / "media" / "karaoke" / "xfsong1.m4a"), k["sha256"], "the damaged piece was fetched again")
        self.assertEqual(sha(d / "media" / "audio" / "own-xfown1.mp3"), sha(self.own))
        self.assertEqual(sha(d / "data" / "covers" / "xfsong1.jpg"), files["covers/xfsong1.jpg"]["sha256"])
        # the library is in place in the app that's running (V, 22 Dec: no closing and reopening)
        self.assertTrue(out["status"]["placed"], out["status"])
        self.assertFalse(out["status"]["waiting"])
        self.assertIn("xfsong1", out["songs"])
        self.assertNotIn("phoneown", out["songs"])
        self.assertTrue(out["edit"]["ok"], out["edit"])
        self.assertFalse((d / "data" / "restore-pending").exists())
        self.assertFalse(stage.exists(), "the staging folder is cleared")
        phone_settings = json.loads((d / "data" / "settings.json").read_text(encoding="utf-8"))
        self.assertEqual(phone_settings["pull_from"]["host"], "127.0.0.1")
        # the computer now lists the phone app as a paired phone
        self.assertIn("Android app", [x["name"] for x in self.api.settings.get("phone_devices")])
        # paired once: a second time needs no code, and pairing again with a code keeps one line in the list (V, 22 Dec)
        mine = lambda: [x for x in self.api.settings.get("phone_devices") if x["name"] == "Android app"]  # noqa: E731
        n = len(mine())
        self.assertTrue(out["status"]["paired"])
        again = run_phone(d, "pull")
        self.assertEqual(again["status"]["state"], "done", again["status"])
        self.assertEqual(len(mine()), n)
        code = window_call("transfer_status")[1]["result"]["pair"]["code"]
        again = run_phone(d, "pull", f"127.0.0.1:{self.port}", code)
        self.assertEqual(again["status"]["state"], "done", again["status"])
        self.assertEqual(len(mine()), n)
        self.assertNotIn("app_id", json.dumps(window_call("phone_status")[1]))
        # and still there at the next start, with the phone's own settings
        run_phone(d, "start")
        db = sqlite3.connect(str(d / "data" / "library.db"))
        try:
            got = dict(db.execute("SELECT id, audio FROM songs WHERE id IN ('xfsong1', 'xfown1')").fetchall())
        finally:
            db.close()
        self.assertEqual(got, {"xfsong1": "xfsong1.m4a", "xfown1": "own-xfown1.mp3"})
        self.assertFalse((d / "data" / "restore-pending").exists())
        kept = json.loads((d / "data" / "settings.json").read_text(encoding="utf-8"))
        self.assertEqual(kept.get("pull_from", {}).get("host"), "127.0.0.1", "the phone's own settings are kept")
        self.assertTrue(kept.get("android_setup"), "first-start choices are made once (the speech model isn't reset)")
        self.assertTrue(list((d / "data").glob("before-restore-*")), "the phone's old library is kept aside")

    def _ready(self):
        st = window_call("transfer_open")[1]["result"]
        for _ in range(200):
            if self.api._xfer["state"] == "ready":
                break
            time.sleep(0.05)
        return st

    def _words(self):
        """On the computer: a word the phone has too, reviewed later here, and one only here with the same number as id."""
        x = self.api.store.x
        did = x("INSERT INTO decks(name, lang, kinds) VALUES('deck', 'ja', '[]')")
        for lemma, meaning, at in (("花", "theirs", "2026-12-21T10:00:00"), ("海", "sea", "2026-12-19T10:00:00")):
            nid = x("INSERT INTO notes(deck_id, lang, lemma, meaning, song_id) VALUES(?, 'ja', ?, ?, 'xfown1')", (did, lemma, meaning))
            cid = x("INSERT INTO cards(note_id, kind, due, state, reps) VALUES(?, 'recognition', '2031-01-01', 2, 9)", (nid,))
            x("INSERT INTO reviews(card_id, rating, at) VALUES(?, 3, ?)", (cid, at))
            self.addCleanup(self.api.store.delete_notes, [nid])
        self.addCleanup(x, "DELETE FROM decks WHERE id = ?", (did,))

    def test_added_to_the_phones_songs(self):
        """(V, 23 Dec) The import can add to the phone's library: nothing of the phone's goes."""
        self._words()
        st = self._ready()
        import httpd
        sent = []
        real = httpd.Handler._file
        httpd.LanHandler._file = lambda h, p: (sent.append(p.name), real(h, p))[1]
        d = Path(tempfile.mkdtemp(prefix="km-phone-"))
        try:
            out = run_phone(d, "pull-add", f"127.0.0.1:{self.port}", st["pair"]["code"])
        finally:
            del httpd.LanHandler._file
        self.assertFalse(out["unasked"]["ok"], "never without the person's choice")
        self.assertEqual(out["status"]["state"], "done", out["status"])
        self.assertTrue(out["status"]["placed"])
        self.assertEqual(out["status"]["songs"], self.api.store.one("SELECT COUNT(*) AS n FROM songs")["n"] - 1)
        self.assertEqual(out["titles"]["phoneown"], "Only here")
        self.assertEqual(out["titles"]["xfown1"], "Own")
        self.assertEqual(out["titles"]["xfsong1"], "Mine", "a song on both stays as it is on the phone")
        self.assertNotIn("xfsong1.m4a", sent, "and its files aren't sent")
        self.assertFalse((d / "media" / "audio" / "xfsong1.m4a").exists())
        self.assertEqual(sha(d / "media" / "audio" / "own-xfown1.mp3"), sha(self.own))
        words = {w["lemma"]: w for w in out["words"]}
        self.assertNotIn("deck", {w["name"] for w in out["words"]}, "the same deck, not a second one")
        self.assertEqual((words["花"]["meaning"], words["花"]["reps"], words["花"]["n"]), ("mine", 9, 2), "the later review counts, both histories")
        self.assertEqual((words["海"]["meaning"], words["海"]["reps"], words["海"]["n"]), ("sea", 9, 1))
        self.assertFalse(list((d / "data").glob("before-restore-*")))
        self.assertTrue(list((d / "data" / "backups").glob("library-before-adding-*.db")), "a copy is made first")
        self.assertFalse((d / "media" / "transfer-in").exists())

    def test_songs_a_replaced_library_held_come_back(self):
        """(V, 23 Dec: "there were songs that aren't on the phone anymore")"""
        st = self._ready()
        d = Path(tempfile.mkdtemp(prefix="km-phone-"))
        out = run_phone(d, "pull-back", f"127.0.0.1:{self.port}", st["pair"]["code"])
        self.assertNotIn("phoneown", out["songs"])
        self.assertEqual(out["kept"]["songs"], 1)
        self.assertEqual(out["back"]["result"]["songs"], 1, out["back"])
        self.assertEqual(out["back"]["result"]["missing"], 1, "its sound file isn't there: told")
        self.assertIn("phoneown", out["after"])
        self.assertIn("xfsong1", out["after"])
        self.assertEqual(out["kept_after"], {"songs": 0, "words": 0})
        self.assertTrue(list((d / "data").glob("before-restore-*/library.db")), "the kept library itself stays")

    def test_the_library_waits_for_a_song_being_worked_on(self):
        st = window_call("transfer_open")[1]["result"]
        for _ in range(200):
            if self.api._xfer["state"] == "ready":
                break
            time.sleep(0.05)
        d = Path(tempfile.mkdtemp(prefix="km-phone-"))
        out = run_phone(d, "pull-busy", f"127.0.0.1:{self.port}", st["pair"]["code"])
        self.assertIn("phoneown", out["before"], "nothing changes while it's worked on")
        self.assertTrue(out["status"]["placed"], out["status"])
        self.assertIn("xfsong1", out["songs"])
        self.assertNotIn("phoneown", out["songs"])

    def test_the_qr_code_links_the_app_then_no_code_is_needed(self):
        """(V, 22 Dec) The QR code's address and code, handed over by the phone's browser (kashimochi://pair)."""
        st = window_call("transfer_open")[1]["result"]
        for _ in range(200):
            if self.api._xfer["state"] == "ready":
                break
            time.sleep(0.05)
        d = Path(tempfile.mkdtemp(prefix="km-phone-"))
        out = run_phone(d, "pair", f"127.0.0.1:{self.port}", st["pair"]["code"])["pair"]
        self.assertTrue(out["ok"], out)
        self.assertTrue(out["result"]["paired"])
        self.assertEqual(out["result"]["state"], "idle")
        self.assertFalse((d / "data" / "restore-pending").exists(), "linked only: nothing is fetched")
        self.assertEqual(run_phone(d, "pull")["status"]["state"], "done")
        bad = run_phone(Path(tempfile.mkdtemp(prefix="km-phone-")), "pair", f"127.0.0.1:{self.port}", "ZZZZ-ZZZZ")["pair"]
        self.assertFalse(bad["ok"])

    def test_stop_answers_at_once_even_while_connecting(self):
        """(V, 22 Dec: "couldn't stop") The computer accepts the connection and never answers."""
        import socket
        from features.transfer import pull
        srv = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(srv.close)
        api = pull.PullApi()
        said = []
        api.settings = kmtest.app()[1].settings
        api.store = kmtest.app()[1].store
        before = api.settings.get("pull_from")
        self.addCleanup(lambda: api.settings.update({"pull_from": before}))
        api.settings.update({"pull_from": {}})
        api.events = type("E", (), {"emit": lambda self, kind, **k: said.append(k)})()
        st = api.pull_start(f"127.0.0.1:{srv.getsockname()[1]}", "ABCD-EFGH", how="add")
        self.assertEqual(st["state"], "working")
        conn, _ = srv.accept()
        t = time.time()
        self.assertEqual(api.pull_stop()["state"], "stopped")
        self.assertLess(time.time() - t, 1)
        first = api._pull["thread"]
        conn.close()  # the old run ends with a lost connection: it stays "stopped"
        first.join(10)
        self.assertEqual(api.pull_status()["state"], "stopped")
        self.assertEqual([k["state"] for k in said], ["stopped"])

    def test_a_closed_window_stops_the_phone_with_a_plain_message(self):
        st = window_call("transfer_open")[1]["result"]
        code = st["pair"]["code"]
        window_call("transfer_close")
        d = Path(tempfile.mkdtemp(prefix="km-phone-"))
        out = run_phone(d, "pull", f"127.0.0.1:{self.port}", code)
        self.assertEqual(out["status"]["state"], "error")
        self.assertFalse((d / "data" / "restore-pending").exists())


if __name__ == "__main__":
    unittest.main()
