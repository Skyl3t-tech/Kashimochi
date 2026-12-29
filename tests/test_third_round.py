"""The last round before Beta 0.5 (V, 25 Dec): a guest's name leaves the queue with its song and with the party, a script
error of the page reaches the log, no button of the window ends in dots."""
import contextlib
import io
import re
import unittest

import kmtest


class ThirdRound(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _, cls.api, _ = kmtest.app()

    def setUp(self):
        keys = ("kara_queue", "kara_queue_by")
        saved = {k: self.api.settings.get(k) for k in keys}
        self.addCleanup(lambda: self.api.settings.update(saved))

    def test_a_song_out_of_the_queue_loses_its_guests_name(self):
        self.api.settings.update({"kara_queue": ["a", "b"], "kara_queue_by": {"a": "Mia", "b": "Leo"}})
        self.api.settings_update({"kara_queue": ["b"]})
        self.assertEqual(self.api.settings.get("kara_queue_by"), {"b": "Leo"})
        self.api.settings_update({"kara_queue": ["b", "a"]})  # added again, by the computer this time
        self.assertEqual(self.api.settings.get("kara_queue_by"), {"b": "Leo"})

    def test_the_names_go_when_the_party_ends(self):
        self.api.settings.update({"kara_queue": ["a", "b"], "kara_queue_by": {"a": "Mia"}})
        self.api._queue_untag()
        self.assertEqual((self.api.settings.get("kara_queue"), self.api.settings.get("kara_queue_by")), (["a", "b"], {}))

    def test_a_page_error_is_one_line_in_the_log(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.api.page_error("TypeError: x is null\n  at draw (app.js:1)" + "y" * 900)
        self.assertRegex(out.getvalue(), r"^page error: TypeError: x is null at draw[^\n]{0,400}\n$")

    def test_a_page_leaves_the_mini_players_buttons_alone(self):
        """The mini player stays over every page: a page that sets every [data-…] of the window took its button over
        (from Settings, it no longer went back to the song)."""
        web = kmtest.ROOT / "app" / "web"
        mini = (web / "parts" / "mini-player.js").read_text(encoding="utf-8")
        own = set(re.findall(r"<[^>]*?\s(data-[a-z]+)[\s>]", mini))
        self.assertIn("data-back", own)
        for f in web.rglob("*.js"):
            for sel in re.findall(r"""\$\$?\((['"`])\[(data-[a-z]+)[^'"`]*\1\)""", f.read_text(encoding="utf-8")):
                self.assertNotIn(sel[1], own, f"{f.name}: say where, $$('#main [{sel[1]}]')")

    def test_a_pages_error_still_reaches_the_log(self):
        """The loading sign waits for a page without swallowing its error (then(done, done) did)."""
        js = (kmtest.ROOT / "app" / "web" / "parts" / "splash.js").read_text(encoding="utf-8")
        self.assertIn("p.finally(done)", js)
        self.assertNotRegex(js, r"p\.(then\([^)]*,|catch\()")

    def test_no_button_ends_in_dots(self):
        web = kmtest.ROOT / "app" / "web"
        bad = [f"{f.name}: {m[-60:]}" for d in ("pages", "parts", "party") for f in (web / d).glob("*.js")
               for m in re.findall(r"<button[^>]*>[^<]*(?:…|\.\.\.)(?:'\)\})?\s*</button>", f.read_text(encoding="utf-8"))]
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
