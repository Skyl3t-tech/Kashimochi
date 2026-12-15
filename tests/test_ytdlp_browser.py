"""The downloader uses a browser's sign-in only when Settings names a known browser; phones can't turn it on."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import media  # noqa: E402
from features.settings import FEATURE  # noqa: E402


class FakeSettings(dict):
    def get(self, k, d=None):
        return dict.get(self, k, d)


class Browser(unittest.TestCase):
    def tearDown(self):
        media.SETTINGS = None

    def test_off_by_default(self):
        media.SETTINGS = FakeSettings(yt_browser="")
        self.assertNotIn("--cookies-from-browser", media.yt())

    def test_known_browser(self):
        media.SETTINGS = FakeSettings(yt_browser="firefox")
        self.assertEqual(media.yt()[1:], ["--cookies-from-browser", "firefox"])

    def test_unknown_value_ignored(self):
        media.SETTINGS = FakeSettings(yt_browser="firefox:../../x --exec calc")
        self.assertNotIn("--cookies-from-browser", media.yt())

    def test_phone_cannot_write(self):
        self.assertIn("yt_browser", FEATURE["phone_no_write"])

    def test_bot_message_mentions_vpn(self):
        self.assertIn("VPN", media.friendly("ERROR: [youtube] x: Sign in to confirm you're not a bot."))


if __name__ == "__main__":
    unittest.main()
