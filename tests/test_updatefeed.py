"""R6: the name in one place (app/appname.py), the update feed (app/updatefeed.py, build/release_feed.py) and how the
app and 1.10.2 read a 2.0 release. No network: the feed and GitHub's answer are given to the code."""
import hashlib
import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import kmtest

ROOT = kmtest.ROOT
sys.path.insert(0, str(ROOT / "build"))

import appname  # noqa: E402
import updatefeed  # noqa: E402

SHA = "ab" * 32
# 1.10.2's own updater asks releases/latest for these fixed names (main: app/features/models/downloads.py
# UPDATE_FILES, plus mac-legacy/mac-intel by its build); 1.4 (Lyricards) for the last two.
NAMES_1X_LOOKS_FOR = {"Kashimochi-Setup.exe", "Kashimochi-mac.dmg", "Kashimochi-mac-legacy.dmg", "Kashimochi-mac-intel.dmg",
                      "Lyricards-Setup.exe", "Lyricards-mac.dmg"}


def num_1_10_2(v):
    """1.10.2's own version compare (features/models/api.py on main): the first three numbers."""
    import re
    return tuple(int(x) for x in re.findall(r"\d+", v)[:3])


def feed_for(version="2.0.1", **over):
    files = {k: (n, SHA, 1000 + i) for i, (k, n) in enumerate(appname.asset_names(version).items())}
    f = updatefeed.make(appname.NAME, version, appname.REPO, files, appname.OLD_UPDATE_COPIES, notes="new things")
    f.update(over)
    return f


class Versions(unittest.TestCase):
    def test_order(self):
        order = ["1.9.0", "1.10.2", "2.0.0-dev", "2.0.0-beta.1", "2.0.0-beta.2", "2.0.0-rc.1", "2.0.0", "v2.0.1", "2.1", "10.0.0"]
        keys = [updatefeed.version_key(v) for v in order]
        self.assertEqual(keys, sorted(keys))
        self.assertEqual(len(set(keys)), len(keys))

    def test_newer(self):
        self.assertTrue(updatefeed.newer("2.0.0", "1.10.2"))
        self.assertTrue(updatefeed.newer("2.0.0", "2.0.0-dev"))  # a test build is offered the release
        self.assertFalse(updatefeed.newer("2.0.0-dev", "2.0.0"))
        self.assertFalse(updatefeed.newer("1.10.2", "2.0.0-dev"))  # before 2.0 is out, 1.10.2 is "latest"
        self.assertFalse(updatefeed.newer("2.0.0", "2.0.0"))
        self.assertFalse(updatefeed.newer("", "2.0.0"))
        self.assertFalse(updatefeed.newer("nightly", "2.0.0"))

    def test_platform_keys(self):
        self.assertEqual(updatefeed.platform_key("win32"), "windows")
        self.assertEqual(updatefeed.platform_key("darwin", ""), "mac-arm64")
        self.assertEqual(updatefeed.platform_key("darwin", "mac-legacy"), "mac-arm64-legacy")
        self.assertEqual(updatefeed.platform_key("darwin", "mac-intel"), "mac-intel")
        self.assertIsNone(updatefeed.platform_key("linux"))
        for k in updatefeed.PLATFORM_KEYS:
            self.assertIn(k, appname.asset_names("2.0.0"))


class Feed(unittest.TestCase):
    def test_made_feed_reads_back(self):
        f = updatefeed.parse(json.loads(json.dumps(feed_for())))
        self.assertEqual(f["version"], "2.0.1")
        win = updatefeed.pick(f, "windows")
        self.assertEqual(win["name"], appname.asset_names("2.0.1")["windows"])
        self.assertEqual(win["sha256"], SHA)
        self.assertTrue(win["url"].startswith(f"https://github.com/{appname.REPO}/releases/download/v2.0.1/"))
        self.assertEqual(f["notes_url"], f"https://github.com/{appname.REPO}/releases/tag/v2.0.1")
        self.assertIsNone(updatefeed.pick(f, "android"))

    def test_untrustworthy_feeds_are_refused(self):
        good = feed_for()
        name = appname.asset_names("2.0.1")["windows"]
        bad = []
        for change in (
            lambda f: f.update(format=0),
            lambda f: f.update(version="latest"),
            lambda f: f["files"][name].update(sha256="nope"),
            lambda f: f["files"][name].update(url="http://github.com/x"),
            lambda f: f["files"][name].update(size=0),
            lambda f: f["platforms"].update(windows="missing.exe"),
            lambda f: f["files"].update({"../x.exe": {"sha256": SHA, "size": 1, "url": "https://github.com/x"}}),
        ):
            f = json.loads(json.dumps(good))
            change(f)
            bad.append(f)
        for f in [[], "x", *bad]:
            with self.assertRaises(ValueError, msg=str(f)[:80]):
                updatefeed.parse(f)

    def test_later_formats_with_more_keys_are_read(self):
        f = feed_for(format=2, delta={"x": 1})
        self.assertEqual(updatefeed.parse(f)["format"], 2)

    def test_1_10_2_sees_2_0(self):
        """What 1.10.2 needs from the 2.0 release: a newer tag by its compare, and its fixed file names among the assets."""
        f = feed_for("2.0.0")
        self.assertGreater(num_1_10_2("v2.0.0"), num_1_10_2("1.10.2"))
        self.assertLessEqual(NAMES_1X_LOOKS_FOR, set(f["files"]))
        for key, copies in appname.OLD_UPDATE_COPIES.items():  # each copy is the same bytes as its platform's file
            for c in copies:
                self.assertEqual(f["files"][c]["sha256"], f["files"][f["platforms"][key]]["sha256"])


class ReleaseFeed(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, True)

    def test_files_copies_feed_and_sums(self):
        import release_feed
        for key, name in appname.asset_names("2.0.0").items():
            (self.dir / name).write_bytes(key.encode() * 100)
        feed = release_feed.make(self.dir, "2.0.0")
        for name in NAMES_1X_LOOKS_FOR:
            self.assertTrue((self.dir / name).is_file(), name)
        on_disk = updatefeed.parse(json.loads((self.dir / "update.json").read_text(encoding="utf-8")))
        self.assertEqual(on_disk["files"].keys(), feed["files"].keys())
        sums = dict(line.split("  ")[::-1] for line in (self.dir / "SHA256SUMS").read_text().splitlines())
        for name, f in on_disk["files"].items():
            data = (self.dir / name).read_bytes()
            self.assertEqual(hashlib.sha256(data).hexdigest(), f["sha256"])
            self.assertEqual(sums[name], f["sha256"])
            self.assertEqual(len(data), f["size"])
        self.assertTrue(on_disk["notes"].startswith(f"{appname.NAME} 2.0.0"))

    def test_release_text_leaves_out_internal_lines(self):
        import release_feed
        log = self.dir / "CHANGELOG.md"
        log.write_text("# Changelog\n\n## 2.0.1\n\n**New**\n- A thing\n\n**Internal**\n- refactor\n\n## 2.0.0\n- old\n",
                       encoding="utf-8")
        text = release_feed.notes_for("2.0.1", log)
        self.assertTrue(text.startswith(f"{appname.NAME} 2.0.1"))
        self.assertIn("- A thing", text)
        self.assertNotIn("refactor", text)
        self.assertNotIn("old", text)

    def test_a_missing_build_stops_the_release(self):
        import release_feed
        (self.dir / appname.asset_names("2.0.0")["windows"]).write_bytes(b"x")
        with self.assertRaises(SystemExit):
            release_feed.make(self.dir, "2.0.0")
        self.assertEqual(release_feed.make(self.dir, "2.0.0", allow_missing=True)["platforms"],
                         {"windows": appname.asset_names("2.0.0")["windows"]})


class CheckUpdate(unittest.TestCase):
    """The app's own check (features/models/api.py): the feed first, GitHub's release list when there's none."""

    def run_check(self, answers):
        import features.models.api as m
        _, api, _ = kmtest.app()
        calls = []

        def fetch_json(url, **kw):
            calls.append(url)
            a = answers[url]
            if isinstance(a, Exception):
                raise a
            return a
        with mock.patch.object(m.net, "fetch_json", fetch_json), \
                mock.patch.object(m.updatefeed, "platform_key", lambda *a: "windows"), \
                mock.patch.object(m, "VERSION", "2.0.0-dev"), mock.patch.object(api, "_can_self_update", lambda: True):
            return api.check_update(), calls

    def test_from_the_feed(self):
        r, calls = self.run_check({appname.FEED_URL: feed_for("2.0.1")})
        self.assertEqual(calls, [appname.FEED_URL])
        self.assertTrue(r["newer"])
        self.assertEqual(r["via"], "feed")
        self.assertEqual(r["file"]["name"], appname.asset_names("2.0.1")["windows"])
        self.assertEqual(r["file"]["sha256"], SHA)
        self.assertTrue(r["can_install"])

    def test_no_feed_while_1_x_is_latest(self):
        import urllib.error
        rel = {"tag_name": "v1.10.2", "html_url": "https://github.com/x", "body": "",
               "assets": [{"name": "Kashimochi-Setup.exe", "browser_download_url": "https://github.com/x/a", "size": 5,
                           "digest": "sha256:" + SHA}]}
        r, calls = self.run_check({appname.FEED_URL: urllib.error.HTTPError(appname.FEED_URL, 404, "Not Found", {}, None),
                                   appname.RELEASES_API: rel})
        self.assertEqual(calls, [appname.FEED_URL, appname.RELEASES_API])
        self.assertFalse(r["newer"])
        self.assertEqual(r["via"], "releases")

    def test_a_bad_feed_is_not_used(self):
        f = feed_for("2.0.1")
        f["files"][f["platforms"]["windows"]]["sha256"] = ""
        rel = {"tag_name": "v2.0.1", "assets": []}
        r, calls = self.run_check({appname.FEED_URL: f, appname.RELEASES_API: rel})
        self.assertEqual(r["via"], "releases")
        self.assertIsNone(r["file"])
        self.assertFalse(r["can_install"])


class OnePlace(unittest.TestCase):
    """app/appname.py is the one switch: V's name is a two-line change there."""

    def load(self, **values):
        src = (ROOT / "app" / "appname.py").read_text(encoding="utf-8")
        for k, v in values.items():
            lines = [ln for ln in src.splitlines() if ln.startswith(f"{k} = ")]
            self.assertEqual(len(lines), 1, k)
            src = src.replace(lines[0], f"{k} = {v!r}")
        spec = importlib.util.spec_from_loader("appname_v", loader=None)
        mod = importlib.util.module_from_spec(spec)
        exec(compile(src, "appname_v", "exec"), mod.__dict__)
        return mod

    def test_never_collides_with_1_x(self):
        self.assertTrue(appname.SAME_AS_1X)
        self.assertNotIn(appname.MAC_DATA_FOLDER, ("Lyricards", ""))  # 1.10's own library on a Mac
        for old in appname.OLD_NAMES:
            self.assertNotEqual(appname.INSTALL_SLUG.lower(), old.lower())
            self.assertNotEqual(appname.INSTALL_NAME.lower(), old.lower())

    def test_mac_app_name(self):
        """A beta sits beside 1.x; a release has the name 1.10.2's updater takes from the disk image."""
        self.assertEqual(appname.mac_app_name("2.0.0-dev"), "Kashimochi 2")
        self.assertEqual(appname.mac_app_name("2.0.0"), "Kashimochi")

    def test_new_name_is_two_lines(self):
        a = self.load(NAME="Utaneko", SLUG="Utaneko", NAME_NATIVE="うたねこ")
        self.assertFalse(a.SAME_AS_1X)
        self.assertEqual((a.INSTALL_SLUG, a.INSTALL_NAME, a.USER_AGENT), ("Utaneko", "Utaneko", "Utaneko"))
        self.assertEqual(a.asset_names("2.0.0")["windows"], "Utaneko-2.0.0-windows-setup.exe")
        # what never changes with the name
        for k in ("APP_ID", "DATA_ID", "MAC_DATA_FOLDER", "ENV_PREFIX", "ANKI_DECK_ROOT", "ANKI_ID_FIELD", "OLD_NAMES", "REPO", "OLD_UPDATE_COPIES"):
            self.assertEqual(getattr(a, k), getattr(appname, k), k)

    def test_build_values_come_from_appname(self):
        import names
        v = names.values()
        self.assertEqual(v["INSTALL_SLUG"], appname.INSTALL_SLUG)
        self.assertEqual(v["WIN_SETUP"], appname.asset_names(v["VERSION"])["windows"])
        self.assertRegex(v["VERSION_NUM"], r"^\d+\.\d+\.\d+\.0$")
        out = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, out, True)
        names.main(["names.py", "plist", str(ROOT / "build/mac/Info.plist"), str(out / "Info.plist"), "12.0"])
        plist = (out / "Info.plist").read_text(encoding="utf-8")
        self.assertIn(f"<string>{appname.APP_ID}</string>", plist)
        self.assertIn(f"<string>{appname.INSTALL_SLUG}</string>", plist)
        names.main(["names.py", "nsh", str(out / "names.nsh")])
        nsh = (out / "names.nsh").read_text(encoding="utf-8-sig")
        self.assertIn(f'!define INSTALL_SLUG "{appname.INSTALL_SLUG}"', nsh)

    def test_build_files_spell_no_name(self):
        r = subprocess.run([sys.executable, str(ROOT / "build/checks/name.py")], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout)

    @unittest.skipUnless(shutil.which("makensis"), "NSIS not installed")
    def test_installer_scripts_compile(self):
        import names
        work = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, work, True)
        shutil.copytree(ROOT / "build/installer", work / "build/installer")
        stage = work / "build/stage"
        for d in ("app", "python", "tools", "dicts"):
            (stage / d).mkdir(parents=True)
            (stage / d / "x").write_text("x")
        for f in ("icon.ico", "LICENSE", "THIRD_PARTY_NOTICES.md"):
            shutil.copy(ROOT / f, stage / f)
        names.main(["names.py", "nsh", str(stage / "names.nsh")])
        for nsi in ("launcher.nsi", "setup.nsi"):
            r = subprocess.run(["makensis", "-V2", "-WX", "-INPUTCHARSET", "UTF8", nsi], cwd=work / "build/installer",
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue((work / "build" / names.values()["WIN_SETUP"]).is_file())


if __name__ == "__main__":
    unittest.main()
