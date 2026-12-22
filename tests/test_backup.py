"""Backups are checked (R3): read back after writing before they get their name; restore refuses a backup it can't
verify (SHA-256 per file, CRC, the library's integrity) or one made by a newer version; a restore whose checks didn't
finish is never put in place."""
import json
import sqlite3
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from unittest import mock

import kmtest
from kmtest import window_call, window_port
from test_security import empty_library, upload


def library_bytes(version=0, damaged=False):
    p = Path(tempfile.mkdtemp()) / "library.db"
    db = sqlite3.connect(p)
    db.execute("CREATE TABLE songs(id TEXT PRIMARY KEY, title TEXT)")
    db.executemany("INSERT INTO songs VALUES(?, ?)", [(f"s{i}", "x" * 300) for i in range(200)])
    db.execute(f"PRAGMA user_version = {version}")
    db.commit()
    db.close()
    b = bytearray(p.read_bytes())
    if damaged:
        b[4096 * 2: 4096 * 2 + 12] = b"\xff" * 12  # a page's header in the middle overwritten
    return bytes(b)


def make_zip(files, manifest):
    p = Path(tempfile.mkdtemp()) / "b.zip"
    with zipfile.ZipFile(p, "w") as z:
        for n, b in files.items():
            z.writestr(n, b)
        z.writestr("manifest.json", json.dumps(manifest))
    return p.read_bytes()


def sha(b):
    import hashlib
    return hashlib.sha256(b).hexdigest()


class Export(unittest.TestCase):
    def setUp(self):
        _, self.api, _ = kmtest.app()
        self.folder = Path(tempfile.mkdtemp())
        self.api.settings.update({"export_folder": str(self.folder)})

    def wait(self, path, timeout=20):
        end = time.time() + timeout
        while time.time() < end:
            try:
                open(path, "rb").close()  # (Windows: there, but refused for the instant it's being renamed)
                return True
            except OSError:
                time.sleep(0.05)
        return False

    def test_backup_is_read_back_before_it_gets_its_name(self):
        from features.backup.api import verify_backup
        out = self.api.export_backup()["path"]
        self.assertTrue(self.wait(out))
        with zipfile.ZipFile(out) as z:
            man = json.loads(z.read("manifest.json"))
        self.assertIn("library.db", man["files"])
        from store import FORMAT
        self.assertEqual(man["format"], FORMAT)
        self.assertTrue(verify_backup(out))
        self.assertEqual([p.name for p in self.folder.iterdir()], [Path(out).name])

    def test_a_backup_that_doesnt_read_back_is_not_kept(self):
        from features.backup import api as bk
        from infra.errors import UserError
        done = []

        def bad(p):
            done.append(p)
            raise UserError("didn't read back")
        with mock.patch.object(bk, "verify_backup", bad):
            out = self.api.export_backup()["path"]
            end = time.time() + 20
            while not done and time.time() < end:
                time.sleep(0.05)
            time.sleep(0.3)
        self.assertTrue(done)
        self.assertFalse(Path(out).exists())
        self.assertEqual(list(self.folder.iterdir()), [])  # the half-way file is gone too


class Restore(unittest.TestCase):
    def restore(self, data):
        _, _, tok = kmtest.app()
        code, out, _ = upload(window_port(), data, "backup.zip", tok)
        return window_call("restore_backup", {"token": out["token"]})

    def tearDown(self):
        window_call("cancel_restore")

    def assertRefused(self, data, words):
        import paths
        code, out, _ = self.restore(data)
        self.assertFalse(isinstance(out, dict) and out.get("ok", True), out)
        self.assertIn(words, json.dumps(out))
        self.assertFalse(paths.RESTORE.exists())

    def test_a_2_0_backup_is_verified(self):
        import paths
        lib, cover = library_bytes(), b"jpg" * 100
        code, out, _ = self.restore(make_zip({"library.db": lib, "covers/a.jpg": cover},
                                             {"version": "2.0", "format": 1, "files": {"library.db": sha(lib), "covers/a.jpg": sha(cover)}}))
        self.assertEqual(code, 200, out)
        self.assertEqual(out["result"]["verified"], "sha256")
        self.assertTrue((paths.RESTORE / ".verified").is_file())

    def test_a_file_that_differs_from_the_manifest_is_refused(self):
        lib = library_bytes()
        self.assertRefused(make_zip({"library.db": lib, "covers/a.jpg": b"changed"},
                                    {"format": 1, "files": {"library.db": sha(lib), "covers/a.jpg": sha(b"original")}}),
                           "damaged")

    def test_a_file_missing_from_the_backup_is_refused(self):
        lib = library_bytes()
        self.assertRefused(make_zip({"library.db": lib}, {"format": 1, "files": {"library.db": sha(lib), "takes/t.m4a": sha(b"x")}}),
                           "damaged")

    def test_a_damaged_library_is_refused(self):
        lib = library_bytes(damaged=True)
        self.assertRefused(make_zip({"library.db": lib}, {"version": "1.10.2"}), "damaged")

    def test_a_newer_backup_is_refused(self):
        lib = library_bytes()
        self.assertRefused(make_zip({"library.db": lib}, {"format": 999, "files": {"library.db": sha(lib)}}), "newer version")

    def test_a_newer_library_in_an_old_style_backup_is_refused(self):
        self.assertRefused(make_zip({"library.db": library_bytes(version=999)}, {"version": "?"}), "newer version")

    def test_a_1_10_backup_still_restores(self):
        code, out, _ = self.restore(make_zip({"library.db": library_bytes()}, {"app": "Kashimochi", "version": "1.10.2"}))
        self.assertEqual(code, 200, out)
        self.assertEqual(out["result"]["verified"], "crc")

    def test_a_restore_cut_off_half_way_is_not_put_in_place(self):
        import paths
        import server
        kmtest.app()
        paths.RESTORE.mkdir(parents=True, exist_ok=True)
        (paths.RESTORE / "library.db").write_bytes(empty_library())  # no .verified: its checks never finished
        before = (paths.DATA / "library.db").stat().st_mtime_ns
        server.apply_restore()
        self.assertFalse(paths.RESTORE.exists())
        self.assertEqual((paths.DATA / "library.db").stat().st_mtime_ns, before)
        self.assertFalse(list(paths.DATA.glob("before-restore-*")))
        _, api, _ = kmtest.app()
        r = api.restore_result()  # (V, 22 Dec) the window says so once
        self.assertFalse(r["ok"])
        self.assertIsNone(api.restore_result())

    def test_a_restore_put_in_place_is_told_once(self):
        import server
        from unittest import mock
        from features.backup import api as BA
        _, api, _ = kmtest.app()
        data = Path(tempfile.mkdtemp())
        restore = data / "restore-pending"
        restore.mkdir()
        (restore / "library.db").write_bytes(empty_library())
        (restore / "manifest.json").write_text(json.dumps({"created": 1766400000}))
        (restore / BA.VERIFIED).write_text("")
        with mock.patch.object(server, "DATA", data), mock.patch.object(server, "RESTORE", restore), \
                mock.patch.object(BA, "DATA", data):
            server.apply_restore()
            self.assertTrue((data / "library.db").exists())
            r = api.restore_result()
            self.assertTrue(r["ok"], r)
            self.assertEqual(r["created"], 1766400000)
            self.assertIsNone(api.restore_result())

    def test_a_restore_keeps_this_computers_own_settings(self):
        """The backup's paired phones, folders and services don't come back with it (review, 20 Dec)."""
        import server
        d = Path(tempfile.mkdtemp())
        (d / "old.json").write_text(json.dumps({"theme": "dark", "phone_devices": [], "export_folder": "D:/mine"}))
        (d / "new.json").write_text(json.dumps({"theme": "light", "phone_devices": [{"name": "old phone"}],
                                                "export_folder": "C:/theirs", "llm_url": "http://x"}))
        server._keep_own_settings(d / "old.json", d / "new.json")
        got = json.loads((d / "new.json").read_text())
        self.assertEqual(got["theme"], "light")  # the backup's own choices come back
        self.assertEqual(got["phone_devices"], [])
        self.assertEqual(got["export_folder"], "D:/mine")
        self.assertNotIn("llm_url", got)  # not set here before: the default, not the backup's


if __name__ == "__main__":
    unittest.main()
