"""Files dropped on the window (handoff.page_drops), with a stand-in for pywebview's window."""
import sys
import types
import unittest
from unittest import mock

import kmtest
import handoff


kmtest  # (puts the app on the path)


class Window:
    def __init__(self, answer="yes"):
        self.dom = types.SimpleNamespace(_elements={})
        self.scripts, self.answer = [], answer

    def run_js(self, script):
        self.scripts.append(script)
        return self.answer

    def evaluate_js(self, *a):  # pywebview runs it through eval, which the page refuses (httpd.CSP)
        raise AssertionError("evaluate_js can't run on the app's pages")


class Drops(unittest.TestCase):
    def setUp(self):
        self.state = {"num_listeners": 0, "paths": []}
        dom = types.ModuleType("webview.dom")
        dom._dnd_state = self.state
        p = mock.patch.dict(sys.modules, {"webview": types.ModuleType("webview"), "webview.dom": dom})
        p.start()
        self.addCleanup(p.stop)

    def drop(self, w, files):
        for h in w.dom._elements["app-drop"]._event_handlers["drop"]:
            h({"type": "drop", "dataTransfer": {"files": files}})

    def test_paths_reach_the_app(self):
        w, got = Window(), []
        self.assertTrue(handoff.page_drops(w, got.append))
        self.drop(w, [{"name": "a.mp3", "pywebviewFullPath": "/m/a.mp3"}, {"name": "unknown.mp3"}])
        self.drop(w, [])
        self.assertEqual(got, [["/m/a.mp3"]])

    def test_listens_again_after_a_reload(self):
        w, got = Window(), []
        handoff.page_drops(w, got.append)
        w.dom._elements = {}  # (pywebview empties it at each load)
        handoff.page_drops(w, got.append)
        self.drop(w, [{"pywebviewFullPath": "/m/b.mp3"}])
        self.assertEqual((got, self.state["num_listeners"], len(w.scripts)), ([["/m/b.mp3"]], 1, 2))

    def test_says_when_it_cannot(self):
        self.assertFalse(handoff.page_drops(Window("no"), print))


if __name__ == "__main__":
    unittest.main()
