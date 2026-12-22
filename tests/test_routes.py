"""The route table against the window's own pages (F42, F44): every call the pages make is listed, every call a phone's
pages make is on the phone list (or is one 1.10.2 already refused phones), and the party page's calls are the guest
list. A new api('name') in a page without a route fails here, before it fails for a user."""
import ast
import inspect
import re
import unittest

import kmtest

WEB = kmtest.ROOT / "app" / "web"
# pages a phone never opens: the Studio is computer-only (app.js isPhone), the developer page is off for everyone
NOT_ON_PHONES = re.compile(r"pages/(studio[\w-]*|dev)\.js$|parts/(own-files|same-song|transfer)\.js$")  # own-files, same-song, transfer: not drawn on phones (REMOTE)
# what 1.10.2's PHONE_REFUSED kept from phones (so the pages on a phone never got these to work)
REFUSED_BEFORE = ("phone_", "dev_", "quit_now", "window_", "show_in_folder", "open_url", "open_logs", "pick_", "install_update",
                  "download_update", "mic_")


def calls_in(files, fn=r"(?:api|call)"):
    """Names in api('name')/call('name') (also both names of call(x ? 'a' : 'b'))."""
    out = {}
    for f in files:
        text = f.read_text(encoding="utf-8")
        for m in re.finditer(r"\b" + fn + r"\(\s*([^,)]*)", text):
            for name in re.findall(r"['\"`]([a-zA-Z_]\w*)['\"`]", m.group(1)):
                out.setdefault(name, f.relative_to(WEB).as_posix())
    return out


def window_files():
    return [f for f in sorted(WEB.rglob("*.js")) if "vendor" not in f.parts and "party" not in f.parts and f.name != "gallery.js"]


class RoutesAgainstPages(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import server
        cls.server = server
        cls.routes = server.ROUTES

    def test_every_window_call_is_a_route(self):
        missing = {n: f for n, f in calls_in(window_files()).items() if not self.routes.allowed(n, "window")}
        self.assertEqual(missing, {}, "calls the window makes that no manifest lists")

    def test_every_phone_page_call_is_on_the_phone_list(self):
        files = [f for f in window_files() if not NOT_ON_PHONES.search(f.relative_to(WEB).as_posix())]
        calls = calls_in(files)
        missing = {n: f for n, f in calls.items() if not self.routes.allowed(n, "phone") and not n.startswith(REFUSED_BEFORE)
                   and n not in ("source_open", "song_show_file", "speak", "restore_backup", "cancel_restore", "restore_result", "song_meta", "pull_pair", "oldlib_find", "oldlib_move")}  # oldlib_*: a computer's 1.10 library (REMOTE never asks); pull_pair: only inside the Android app (androidShared); song_meta: editing practice parts is computer-only (REMOTE hides it, 22 Dec); source_open: a phone can still open links, not files (F39; see docs/security.md); song_show_file, speak: only on the computer (REMOTE: a phone uses its own voices); restore_backup, cancel_restore: the Restore row isn't drawn on a phone (review, 20 Dec)
        self.assertEqual(missing, {}, "calls a phone's pages make that phones may not")
        self.assertGreater(len(calls), 100)

    def test_party_page_calls_are_the_guest_list(self):
        calls = calls_in([WEB / "party" / "party.js"], fn=r"(?:call|act)")
        self.assertEqual(set(calls) - self.routes.guest, set(), "party page calls missing from the guest list")
        self.assertEqual(self.routes.guest - set(calls), set(), "guest calls no page uses")
        from features.party.api import PartyApi
        for name in self.routes.guest:
            self.assertTrue(callable(getattr(PartyApi, f"_guest_{name}", None)), name)

    def test_phone_list_keeps_the_computers_own(self):
        for name in self.routes.for_class("phone"):
            self.assertFalse(name.startswith(REFUSED_BEFORE), name)
        for name in ("source_open", "show_in_folder", "open_url", "pick_folder", "pick_file", "dev_setting", "quit_now",
                     "install_update", "download_update", "phone_pair", "phone_forget", "mic_start"):
            self.assertFalse(self.routes.allowed(name, "phone"), name)

    def test_every_route_is_a_public_method(self):
        for name in self.routes.table:
            self.assertFalse(name.startswith("_"), name)
            self.assertTrue(callable(getattr(self.server.Api, name, None)), name)

    def test_no_path_parameters(self):
        """F39: no listed call takes a file path; the ones that look like it are listed in docs/security.md."""
        bad = re.compile(r"path|file|folder|dir$|dest|^src")
        allowed = {("show_in_folder", "path")}  # window only, and only files the app made
        # songs from your own files (F01–F04, docs/security.md row 34): window only, files are only read, never deleted
        allowed |= {("add_files", "paths"), ("add_folder", "path"), ("folder_info", "path"), ("pick_songs", "folder"),
                    ("drop_add", "paths"), ("watch_add", "path"), ("watch_remove", "path"), ("handoff_files", "paths")}
        found = []
        for name in self.routes.table:
            for p in list(inspect.signature(getattr(self.server.Api, name)).parameters)[1:]:
                if bad.search(p) and (name, p) not in allowed:
                    found.append(f"{name}({p})")
        self.assertEqual(found, [])

    def test_manifests_parse(self):
        for p in sorted((kmtest.ROOT / "app" / "features").glob("*/__init__.py")):
            tree = ast.parse(p.read_text(encoding="utf-8"))
            self.assertTrue(any(isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "FEATURE" for n in tree.body), p)


class ArgumentGuard(unittest.TestCase):
    def test_ids(self):
        from infra.routes import check_args
        for ok in ({"id": "Youtube-abc_DEF-12"}, {"id": 12}, {"ids": [1, 2]}, {"take": "x-20240101-120000.studio"}, {"id": None}):
            check_args(ok)
        for bad in ({"id": "../x"}, {"id": "a/b"}, {"id": "a\\b"}, {"id": ".."}, {"sid": "C:"}, {"ids": ["../x"]},
                    {"take": "../x"}, {"take": ".hidden"}, {"song_id": {"x": 1}}, {"id": "a" * 300}):
            with self.assertRaises(ValueError, msg=bad):
                check_args(bad)


if __name__ == "__main__":
    unittest.main()
