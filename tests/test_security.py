"""Attack tests for the server (spec-rebuild §5; F39, F42, F43, F44, F35). Each one tries what an attacker could do
with 1.10.2's server: a paired phone, a web page, or a crafted file. They fail on main (7d0221a) and pass on the
rebuild branch, except the media traversal test, which documents that 1.10.2 already refused it (kept as a guard).

    python tests/run.py security
"""
import io
import json
import socket
import tempfile
import time
import unittest
import zipfile
from pathlib import Path

import kmtest
from kmtest import phone_call, request, window_call, window_port


def a_song(sid="secsong1"):
    _, api, _ = kmtest.app()
    api.store.save_song(sid, title="Test", artist="Tester", kind="song", status="new", audio=f"{sid}.m4a")
    return sid


def upload(port, data, name, key):
    return request(port, "POST", "/upload", data, {"X-Token": key, "X-Name": name, "Content-Type": "application/octet-stream"})


class PhoneCannotReachFiles(unittest.TestCase):
    """F39: a paired phone's key calling save_take with a path made the computer copy, then delete, any file."""

    def test_save_take_with_src_path_from_a_phone(self):
        sid = a_song()
        victim = Path(tempfile.mkdtemp()) / "my-thesis.txt"
        victim.write_text("precious", encoding="utf-8")
        code, out, _ = phone_call("save_take", {"id": sid, "src_path": str(victim)})
        self.assertTrue(victim.exists(), "the phone made the computer delete a file of its choice")
        self.assertFalse(isinstance(out, dict) and out.get("ok"), out)

    def test_save_take_with_src_path_from_the_window(self):
        sid = a_song()
        victim = Path(tempfile.mkdtemp()) / "notes.txt"
        victim.write_text("keep me", encoding="utf-8")
        window_call("save_take", {"id": sid, "src_path": str(victim)})
        self.assertTrue(victim.exists(), "save_take still takes a path")

    def test_a_song_id_cannot_be_a_path(self):
        code, out, _ = window_call("studio_save", {"id": "../../outside", "project": {"x": 1}})
        _, api, _ = kmtest.app()
        import paths
        self.assertFalse((paths.DATA.parent / "outside.studio.json").exists())
        self.assertFalse((paths.TAKES_DIR.parent.parent / "outside.studio.json").exists())
        self.assertFalse(isinstance(out, dict) and out.get("ok"), out)

    def test_lyrics_page_cannot_be_a_local_file(self):
        sid = a_song()
        secret = Path(tempfile.mkdtemp()) / "diary.html"  # any file on the computer with text in a lyrics script
        secret.write_text("<html><body><div>" + "<br>".join(["비밀번호 가나다라 마바사"] * 12) + "</div></body></html>", encoding="utf-8")
        code, out, _ = phone_call("page_lyrics", {"id": sid, "url": secret.as_uri()})
        self.assertNotIn("비밀번호", json.dumps(out, ensure_ascii=False), "a file:// address read a file on the computer")


class OnlyListedRoutes(unittest.TestCase):
    """F42/F44: any public method of Api was callable by name, by the window and (minus a prefix list) by phones."""

    def test_window_cannot_call_an_unlisted_method(self):
        code, out, _ = window_call("lang", {"code": "ko"})
        self.assertIn(code, (403, 404), out)

    def test_phone_cannot_call_an_unlisted_method(self):
        code, out, _ = phone_call("lang", {"code": "ko"})
        self.assertIn(code, (403, 404), out)

    def test_phone_cannot_call_a_window_only_route(self):
        code, out, _ = phone_call("source_open", {"kind": "file", "ref": __file__})
        self.assertIn(code, (403, 404), out)

    def test_wrong_window_token(self):
        code, out, _ = window_call("songs", {}, token="nope")
        self.assertEqual(code, 403)

    def test_window_still_works(self):
        code, out, _ = window_call("songs", {})
        self.assertEqual(code, 200)
        self.assertTrue(out.get("ok"), out)

    def test_phone_still_works(self):
        code, out, _ = phone_call("songs", {})
        self.assertEqual(code, 200)
        self.assertTrue(out.get("ok"), out)

    def test_other_host_name_refused(self):
        """A web page that renamed itself to 127.0.0.1 (DNS rebinding) sends its own name as Host."""
        _, _, tok = kmtest.app()
        code, out, _ = request(window_port(), "POST", "/api/songs", {}, {"X-Token": tok, "Host": "evil.example:80"})
        self.assertEqual(code, 403)


class MediaNeedsTheToken(unittest.TestCase):
    def setUp(self):
        import paths
        paths.COVERS.mkdir(parents=True, exist_ok=True)
        (paths.COVERS / "sec-cover.jpg").write_bytes(b"\xff\xd8\xff fake jpeg")

    def test_media_without_token(self):
        code, _, _ = request(window_port(), "GET", "/media/covers/sec-cover.jpg", raw=True)
        self.assertEqual(code, 403)

    def test_events_without_token(self):
        code, _, _ = request(window_port(), "GET", "/events", raw=True)
        self.assertEqual(code, 403)

    def test_media_with_token(self):
        _, _, tok = kmtest.app()
        code, body, _ = request(window_port(), "GET", f"/media/covers/sec-cover.jpg?t={tok}", raw=True)
        self.assertEqual(code, 200)
        self.assertTrue(body.startswith(b"\xff\xd8"))

    def test_media_with_cookie(self):
        _, _, tok = kmtest.app()
        code, _, headers = request(window_port(), "GET", f"/?t={tok}", raw=True)
        cookie = headers.get("Set-Cookie", "")
        self.assertIn("HttpOnly", cookie)
        self.assertIn("SameSite=Strict", cookie)
        code, _, _ = request(window_port(), "GET", "/media/covers/sec-cover.jpg", raw=True, headers={"Cookie": cookie.split(";")[0]})
        self.assertEqual(code, 200)

    def test_media_path_traversal(self):
        _, _, tok = kmtest.app()
        for bad in ("/media/covers/..%2F..%2Fsettings.json", "/media/covers/..%5C..%5Csettings.json", "/media/audio/..",
                    "/media/covers/%2e%2e/settings.json", "/media/takes/..%2Flibrary.db"):
            code, body, _ = request(window_port(), "GET", f"{bad}?t={tok}", raw=True)
            self.assertNotEqual(code, 200, bad)


class Uploads(unittest.TestCase):
    """F43: an upload was read whole into memory, with no limit; its token could be used by any caller."""

    def test_oversize_upload_refused_before_reading(self):
        _, _, tok = kmtest.app()
        s = socket.create_connection(("127.0.0.1", window_port()), timeout=8)
        try:
            s.sendall((f"POST /upload HTTP/1.1\r\nHost: 127.0.0.1:{window_port()}\r\nX-Token: {tok}\r\nX-Name: big.zip\r\n"
                       f"Content-Length: {300 * (1 << 30)}\r\n\r\n").encode())
            s.sendall(b"x" * 1000)
            got = s.recv(200)
        except socket.timeout:
            got = b""
        finally:
            s.close()
        self.assertTrue(got.startswith(b"HTTP/1.1 413"), got[:60])

    def test_negative_length_refused_before_reading(self):
        """A Content-Length below 0 or not a number is refused at once, not read until the timeout (review, 20 Dec)."""
        _, _, tok = kmtest.app()
        for bad in ("-5", "12abc"):
            s = socket.create_connection(("127.0.0.1", window_port()), timeout=8)
            try:
                s.sendall((f"POST /api/boot HTTP/1.1\r\nHost: 127.0.0.1:{window_port()}\r\nX-Token: {tok}\r\n"
                           f"Content-Length: {bad}\r\n\r\n").encode())
                got = s.recv(200)
            except socket.timeout:
                got = b""
            finally:
                s.close()
            self.assertTrue(got.startswith(b"HTTP/1.1 400"), (bad, got[:60]))

    def test_upload_token_belongs_to_its_sender(self):
        _, _, tok = kmtest.app()
        code, out, _ = upload(window_port(), b"PK not a zip", "backup.zip", tok)
        self.assertEqual(code, 200)
        code, out, _ = phone_call("restore_backup", {"token": out["token"]})
        self.assertFalse(isinstance(out, dict) and out.get("ok"), out)
        self.assertEqual(code, 403)  # a phone can't restore onto the computer at all (review, 20 Dec)

    def test_upload_lands_in_incoming(self):
        import paths
        _, _, tok = kmtest.app()
        code, out, _ = upload(window_port(), b"0123456789" * 300000, "voice.webm", tok)
        self.assertEqual(code, 200)
        files = list(paths.INCOMING.glob("up-*.webm"))
        self.assertTrue(any(f.stat().st_size == 3000000 for f in files))


def empty_library():
    """The bytes of a small real library (restore checks the library in a backup, R3)."""
    import sqlite3
    p = Path(tempfile.mkdtemp()) / "library.db"
    db = sqlite3.connect(p)
    db.execute("CREATE TABLE songs(id TEXT PRIMARY KEY)")
    db.commit()
    db.close()
    return p.read_bytes()


def crafted_backup(extra):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("manifest.json", json.dumps({"app": "Kashimochi", "version": "1.10.2", "created": time.time()}))
        z.writestr("library.db", empty_library())
        for name, data in extra.items():
            z.writestr(name, data)
    return buf.getvalue()


class BackupRestore(unittest.TestCase):
    """F35: restore checked paths with a text prefix, so ../restore-pending-x/ got out; any name was accepted."""

    def restore(self, data):
        _, _, tok = kmtest.app()
        code, out, _ = upload(window_port(), data, "backup.zip", tok)
        return window_call("restore_backup", {"token": out["token"]})

    def tearDown(self):
        window_call("cancel_restore")

    def test_prefix_escape(self):
        import paths
        self.restore(crafted_backup({"../restore-pending-evil/evil.txt": "x", "../../escape.txt": "x"}))
        self.assertFalse((paths.DATA / "restore-pending-evil" / "evil.txt").exists())
        self.assertFalse((paths.DATA.parent / "escape.txt").exists())

    def test_unexpected_names_left_out(self):
        import paths
        self.restore(crafted_backup({"evil.exe": "MZ", "covers/ok.jpg": "jpg", "dicts/ko.db": "x"}))
        self.assertTrue((paths.RESTORE / "covers" / "ok.jpg").exists())
        self.assertFalse((paths.RESTORE / "evil.exe").exists())
        self.assertFalse((paths.RESTORE / "dicts" / "ko.db").exists())


class PhoneSecrets(unittest.TestCase):
    """F44: boot and settings_update sent every setting to phones, API keys and the paired phones' list included."""

    def setUp(self):
        _, api, _ = kmtest.app()
        api.settings.update({"deepl_key": "SECRET-DEEPL:fx", "ms_key": "SECRET-MS"})

    def test_boot_from_a_phone_has_no_secrets(self):
        code, out, _ = phone_call("boot")
        self.assertEqual(code, 200)
        text = json.dumps(out)
        self.assertNotIn("SECRET-DEEPL", text)
        self.assertNotIn("SECRET-MS", text)
        self.assertEqual(out["result"]["settings"]["phone_devices"], [])

    def test_settings_update_from_a_phone_has_no_secrets_and_keeps_computer_settings(self):
        code, out, _ = phone_call("settings_update", {"values": {"deepl_key": "stolen", "export_folder": "/tmp/x", "font_size": 110}})
        self.assertNotIn("SECRET-DEEPL", json.dumps(out))
        _, api, _ = kmtest.app()
        self.assertEqual(api.settings.get("deepl_key"), "SECRET-DEEPL:fx")
        self.assertNotEqual(api.settings.get("export_folder"), "/tmp/x")
        self.assertEqual(api.settings.get("font_size"), 110)  # a phone's own kind of setting still changes

    def test_window_sees_a_mask(self):
        """F33: the window is told a key is kept, never the key; the mask sent back changes nothing."""
        _, api, _ = kmtest.app()
        code, out, _ = window_call("boot")
        self.assertEqual(out["result"]["settings"]["deepl_key"], api.settings.SECRET_MASK)
        self.assertNotIn("SECRET-DEEPL", json.dumps(out))
        window_call("settings_update", {"values": {"deepl_key": api.settings.SECRET_MASK}})
        self.assertEqual(api.settings.get("deepl_key"), "SECRET-DEEPL:fx")


class KeysInTheCredentialStore(unittest.TestCase):
    """F33: DeepL and Microsoft keys kept in the computer's credential store (here: secrets.json, the user's alone),
    settings.json holds none; keys a 1.10 settings.json had are moved there at start."""
    def test_moved_and_kept(self):
        import os
        import stat
        import tempfile
        from pathlib import Path
        from store import Settings
        d = Path(tempfile.mkdtemp())
        (d / "settings.json").write_text(json.dumps({"deepl_key": "OLD-KEY:fx", "ui_lang": "fr"}), encoding="utf-8")
        st = Settings(d / "settings.json")
        self.assertEqual(st.get("deepl_key"), "OLD-KEY:fx")
        on_disk = json.loads((d / "settings.json").read_text(encoding="utf-8"))
        self.assertEqual((on_disk["deepl_key"], on_disk["ui_lang"]), ("", "fr"))
        self.assertEqual(json.loads((d / "secrets.json").read_text(encoding="utf-8"))["deepl_key"], "OLD-KEY:fx")
        if os.name != "nt":
            self.assertEqual(stat.S_IMODE((d / "secrets.json").stat().st_mode), 0o600)
        st.update({"ms_key": "NEW-MS"})
        self.assertNotIn("NEW-MS", (d / "settings.json").read_text(encoding="utf-8"))
        self.assertEqual(Settings(d / "settings.json").get("ms_key"), "NEW-MS")  # read back after a restart
        st.update({"ms_key": ""})
        self.assertEqual(Settings(d / "settings.json").get("ms_key"), "")


if __name__ == "__main__":
    unittest.main()
