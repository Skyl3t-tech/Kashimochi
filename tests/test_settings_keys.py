"""Every settings key the code reads or writes is in Settings.DEFAULTS: update() drops the others, so a step meant to
run once ran at every start (file_tags, ja_readings_v2, ui_lang_set; review of 20 Dec)."""
import ast
import unittest
from pathlib import Path

import kmtest

kmtest.ROOT  # (importing it puts app/ on the path)
from store import Settings

APP = Path(__file__).resolve().parent.parent / "app"


def _is_settings(node):
    return (isinstance(node, ast.Attribute) and node.attr == "settings") or (isinstance(node, ast.Name) and node.id == "settings")


def used_keys():
    for p in APP.rglob("*.py"):
        tree = ast.parse(p.read_text(encoding="utf-8"))
        for n in ast.walk(tree):
            if not (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and _is_settings(n.func.value) and n.args):
                continue
            a = n.args[0]
            if n.func.attr == "get" and isinstance(a, ast.Constant) and isinstance(a.value, str):
                yield a.value, p
            elif n.func.attr == "update" and isinstance(a, ast.Dict):
                for k in a.keys:
                    if isinstance(k, ast.Constant) and isinstance(k.value, str):
                        yield k.value, p


class SettingsKeys(unittest.TestCase):
    def test_every_key_used_is_known(self):
        known = set(Settings.DEFAULTS) | set(Settings.SECRETS) | {"format"}
        missing = sorted({f"{k} ({p.relative_to(APP)})" for k, p in used_keys() if k not in known})
        self.assertEqual(missing, [])

    def test_the_check_sees_keys(self):
        self.assertIn("file_tags", {k for k, _ in used_keys()})


if __name__ == "__main__":
    unittest.main()
