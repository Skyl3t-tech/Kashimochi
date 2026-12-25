"""What the app says when YouTube refuses a download."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import media  # noqa: E402


class Messages(unittest.TestCase):
    def test_bot_check_says_to_turn_the_vpn_off(self):
        said = media.friendly("ERROR: [youtube] x: Sign in to confirm you’re not a bot. Use --cookies-from-browser or --cookies")
        self.assertIn("VPN", said)
        self.assertNotIn("Settings", said)  # (the browser sign-in option is gone, V 23 Dec)

    def test_a_private_video(self):
        self.assertIn("needs a sign-in", media.friendly("ERROR: [youtube] x: Private video. Sign in if you've been granted access"))


if __name__ == "__main__":
    unittest.main()
