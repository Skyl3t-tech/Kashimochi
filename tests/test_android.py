"""The Android side on a computer (R4/R5): steps and yt-dlp as threads (plat/inproc.py), the programs' paths, the
Whisper window walk with a stand-in sherpa-onnx, Japanese without fugashi (Janome), Korean without Kiwi, and the
whole server started the way the Android shell starts it (main_android.start)."""
import json
import os
import subprocess
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path

import kmtest

APP = kmtest.ROOT / "app"


class InProcTest(unittest.TestCase):
    def setUp(self):
        from plat import inproc
        self.inproc = inproc

    def test_prints_become_lines_and_errors_end_the_step(self):
        def ok():
            print("@@ 0.5 3 half", flush=True)
            print("plain text")
            return 0

        def bad():
            print("@@ 0.1 -1 start")
            raise RuntimeError("model missing")
        h = self.inproc.ThreadHandle(ok, "t").start()
        self.assertEqual(list(h.lines()), ["@@ 0.5 3 half", "plain text"])
        self.assertEqual(h.wait(5), 0)
        h = self.inproc.ThreadHandle(bad, "t").start()
        self.assertEqual(list(h.lines()), ["@@ 0.1 -1 start", "!! RuntimeError: model missing"])
        self.assertEqual(h.wait(5), 1)

    def test_two_steps_keep_their_own_lines(self):
        def say(tag):
            def f():
                for i in range(50):
                    print(f"{tag} {i}")
                    time.sleep(0.001)
            return f
        a = self.inproc.ThreadHandle(say("a"), "a").start()
        b = self.inproc.ThreadHandle(say("b"), "b").start()
        la, lb = list(a.lines()), list(b.lines())
        self.assertEqual(la, [f"a {i}" for i in range(50)])
        self.assertEqual(lb, [f"b {i}" for i in range(50)])

    def test_stop_ends_the_step_at_its_next_print_even_inside_except_exception(self):
        def busy():
            for i in range(10000):
                try:
                    print(f"@@ {i / 10000} -1 working")
                except Exception:  # a step's own catch-all doesn't swallow the Stop
                    pass
                time.sleep(0.002)
            return 0
        h = self.inproc.ThreadHandle(busy, "t").start()
        time.sleep(0.05)
        h.stop(3)
        self.assertFalse(h.alive())
        self.assertEqual(h.returncode, -9)

    @unittest.skipUnless(sys.platform == "linux", "a thread's own priority: Linux and Android")
    def test_steps_give_way_to_the_window(self):
        import threading
        mod = types.ModuleType("km_fake_nice")

        def prio():
            return os.getpriority(os.PRIO_PROCESS, threading.get_native_id())

        def main(argv):
            got = []
            t = threading.Thread(target=lambda: got.append(prio()))  # a thread started by the step, as its model's are
            t.start()
            t.join()
            print(prio(), got[0])
        mod.main = main
        sys.modules["km_fake_nice"] = mod
        self.inproc.SCRIPTS["km_fake_nice.py"] = "km_fake_nice"
        self.addCleanup(self.inproc.SCRIPTS.pop, "km_fake_nice.py")
        before = prio()
        h = self.inproc.script_handle("km_fake_nice.py", [])
        self.assertEqual(list(h.lines()), ["5 5"])
        self.assertEqual(prio(), before)  # the app's own threads stay as they were

    def test_script_runs_with_its_command_line_and_sys_exit(self):
        mod = types.ModuleType("km_fake_step")

        def main(argv):
            print("@@ 1.0 0 " + " ".join(argv))
            raise SystemExit(3)
        mod.main = main
        sys.modules["km_fake_step"] = mod
        self.inproc.SCRIPTS["km_fake_step.py"] = "km_fake_step"
        try:
            h = self.inproc.script_handle("km_fake_step.py", ["a", 2])
            self.assertEqual(list(h.lines()), ["@@ 1.0 0 a 2"])
            self.assertEqual(h.wait(5), 3)
        finally:
            del self.inproc.SCRIPTS["km_fake_step.py"], sys.modules["km_fake_step"]


class AndroidPlatformTest(unittest.TestCase):
    def setUp(self):
        from plat import android
        self.android = android
        self.saved = dict(android._CONFIG), dict(android._BRIDGE)
        self.d = Path(tempfile.mkdtemp())
        native = self.d / "native"
        native.mkdir()
        for n in ("libffmpeg.so", "libqjs.so"):
            (native / n).write_text("")
        android.configure(data=self.d / "data", media=self.d / "media", native=native)
        self.p = android.make()

    def tearDown(self):
        self.android._CONFIG.clear(), self.android._CONFIG.update(self.saved[0])
        self.android._BRIDGE.clear(), self.android._BRIDGE.update(self.saved[1])
        sys.modules.pop("yt_dlp", None)

    def test_folders_and_programs(self):
        p, d = self.p, self.d
        self.assertEqual(p.paths.named()["AUDIO"], d / "media" / "audio")
        self.assertEqual(p.paths.named()["DATA"], d / "data")
        self.assertTrue(p.tools.ffmpeg().endswith("libffmpeg.so"))
        self.assertEqual(p.tools.js_runtime(), ("quickjs", str(d / "native" / "libqjs.so")))
        self.assertEqual(p.tools.tool("yt-dlp"), "yt-dlp")
        from plat import NotAvailable
        with self.assertRaises(NotAvailable):
            p.tools.tool("ffprobe")  # not in this (fake) build
        self.assertIsNone(p.tools.python())
        self.assertTrue(p.procs.in_process)

    def test_ytdlp_runs_as_a_thread_with_the_phones_programs(self):
        seen = {}
        fake = types.ModuleType("yt_dlp")

        def main(argv):
            seen["argv"] = argv
            sys.stderr.write("WARNING: a warning on stderr\n")
            print(json.dumps({"id": "x1", "title": "Song"}))
            sys.exit(0)
        fake.main = main
        sys.modules["yt_dlp"] = fake
        r = self.p.procs.run(["yt-dlp", "-J", "https://example.com/v"], timeout=10)
        self.assertEqual(r.code, 0)
        self.assertEqual(json.loads(r.out)["id"], "x1")
        self.assertIn("WARNING", r.err)
        a = seen["argv"]
        self.assertIn("--ffmpeg-location", a)
        self.assertIn("quickjs:" + str(self.d / "native" / "libqjs.so"), a)
        self.assertEqual(a[-2:], ["-J", "https://example.com/v"])

    def test_ytdlp_spawn_gives_progress_lines(self):
        fake = types.ModuleType("yt_dlp")

        def main(argv):
            for pc in (10, 50, 100):
                print(f"[download]  {pc}.0% of 3.00MiB at 1.00MiB/s ETA 00:0{3 - pc // 50}")
            print("/x/audio/a.m4a")
            return 0
        fake.main = main
        sys.modules["yt_dlp"] = fake
        h = self.p.procs.spawn(["yt-dlp", "-f", "bestaudio", "u"])
        lines = list(h.lines())
        self.assertEqual(h.wait(), 0)
        self.assertEqual(lines[-1], "/x/audio/a.m4a")
        self.assertEqual(len(lines), 4)

    def test_hooks_reach_kotlin_and_stop_button(self):
        calls, stopped = [], []

        class Bridge:
            def jobStarted(self, t):
                calls.append(("start", t))

            def jobProgress(self, t, f, eta):
                calls.append(("progress", t, f, eta))

            def jobsIdle(self):
                calls.append(("idle",))
        self.android.configure(bridge=Bridge())
        self.p.hooks.job_started("Song")
        self.p.hooks.job_progress("Song", 0.5, None)
        self.p.hooks.jobs_idle()
        self.assertEqual(calls, [("start", "Song"), ("progress", "Song", 0.5, -1), ("idle",)])
        self.p.hooks.on_stop_pressed(lambda: stopped.append(1))
        self.android.stop_pressed()
        self.assertEqual(stopped, [1])


class SherpaWalkTest(unittest.TestCase):
    """The 30-second windows walked over a song, with a stand-in recognizer."""
    def test_windows_and_language(self):
        import numpy as np
        from plat import android_ml
        made = []

        class Result:
            def __init__(self, segs, lang):
                self.segment_timestamps = [s[0] for s in segs]
                self.segment_durations = [s[1] - s[0] for s in segs]
                self.segment_texts = [s[2] for s in segs]
                self.text = " ".join(s[2] for s in segs)
                self.lang = lang

        class Stream:
            def accept_waveform(self, sr, x):
                self.n = len(x)
            result = None

        class Rec:
            def __init__(self, language):
                self.language = language
                made.append(language)

            def create_stream(self):
                return Stream()

            def decode_stream(self, s):
                full = s.n >= 29 * 16000
                # a full window: two sentences and one cut by the window's end; the last (short) window: one sentence
                segs = [(0.0, 10.0, "first line"), (10.0, 20.0, "second line"), (22.0, 30.0, "cut off")] if full \
                    else [(0.0, 4.0, "last line")]
                s.result = Result(segs, "<|ko|>")

        fake = types.SimpleNamespace(OfflineRecognizer=types.SimpleNamespace(
            from_whisper=lambda **k: Rec(k["language"])))
        android_ml._SHERPA[:] = [fake]
        try:
            d = Path(tempfile.mkdtemp())
            for n in ("x-encoder.int8.onnx", "x-decoder.int8.onnx", "x-tokens.txt"):
                (d / n).write_text("")
            t = android_ml.SherpaTranscriber(d, threads=2)
            got = []
            out = t.transcribe(np.zeros(45 * 16000, np.float32), "auto", on_segment=lambda s, total: got.append(s))
        finally:
            android_ml._SHERPA[:] = []
        self.assertEqual(out.lang, "ko")
        self.assertEqual(made, ["", "ko"])  # auto, then the language heard
        self.assertEqual([s.text for s in out.segments], ["first line", "second line", "last line"])
        self.assertEqual([s.start for s in out.segments], [0.0, 10.0, 20.0])  # the cut sentence is decoded again at 20 s
        self.assertEqual(len(got), 3)
        w = out.to_words()
        self.assertEqual([x["w"] for x in w[:2]], [" first", " line"])
        self.assertTrue(w[0]["seg_start"])
        self.assertLessEqual(w[1]["e"], 10.0)

    def test_spread_words_for_cjk(self):
        from plat.android_ml import spread_words
        ws = spread_words("君の名は", 1.0, 5.0, "ja")
        self.assertEqual([w.text for w in ws], ["君", "の", "名", "は"])
        self.assertEqual((ws[0].start, ws[-1].end), (1.0, 5.0))

    def test_model_manifest_is_required(self):
        from plat import android_ml, NotAvailable
        with self.assertRaises(NotAvailable):
            android_ml.model_folder(tempfile.mkdtemp(), "nonexistent-size", lambda *a: None)


class LanguagesWithoutNativeTest(unittest.TestCase):
    def test_japanese_with_janome(self):
        try:
            __import__("janome")
        except ImportError:
            self.skipTest("janome not installed here")
        from lang import ja
        from lang.ja_janome import Tagger
        J = ja.Japanese.__new__(ja.Japanese)
        J.tagger = Tagger()
        segs = J.analyze("私は正義の味方")
        words = [s for s in segs if s.get("w")]
        self.assertTrue(any(s["t"] == "正義" and s.get("rb") for s in segs), segs)
        self.assertTrue(any(w["w"][0]["k"] == "味方" for w in words))

    def test_korean_without_kiwi(self):
        code = ("import sys; sys.modules['kiwipiepy'] = None\n"
                "import lang.base\n"
                "lang.base.Language.__init__ = lambda self, *a, **k: None\n"
                "from lang.ko import Korean\n"
                "K = Korean('.')\n"
                "segs = K.analyze('사랑해 너를')\n"
                "print(segs[0].get('ro'), K.word_forms('사랑해'))\n")
        p = subprocess.run([sys.executable, "-c", code], cwd=str(APP), capture_output=True, text=True, timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr[-800:])
        self.assertIn("{}", p.stdout)


class PhoneTranslatorTest(unittest.TestCase):
    """(V, 23 Dec) the built-in translator on a phone: llama.cpp's program from the APK's native-library folder."""
    def test_engine_from_the_apk(self):
        import builtin_mt as mt
        import plat
        from plat import android
        folder = Path(tempfile.mkdtemp())
        saved, api_level = (plat.NAME, plat.P, mt.SERVER_CMD), mt.android_api
        mt.SERVER_CMD = None

        class Tools:
            @staticmethod
            def tool(name):
                f = folder / android.AndroidTools.NATIVE[name]
                if not f.exists():
                    raise RuntimeError("not in this build")
                return str(f)
        plat.NAME, plat.P = "android", type("P", (), {"tools": Tools})
        try:
            self.assertFalse(mt.supported(), "a build without it doesn't offer it")
            server = folder / "libllama-server.so"
            server.touch()
            self.assertTrue(mt.supported())
            self.assertEqual(mt.server_path(), server)
            mt.android_api = lambda: 27
            self.assertFalse(mt.supported(), "llama.cpp's program needs Android 9")
            for level in (28, 36, 0):  # (0: not known)
                mt.android_api = lambda level=level: level
                self.assertTrue(mt.supported())
            rt = mt.Runtime(None)
            argv = rt.argv()
            self.assertEqual(argv[0], str(server))
            self.assertIn("-t", argv)
            self.assertLessEqual(int(argv[argv.index("-t") + 1]), 6)
            self.assertEqual(mt.phone_env(server)["LD_LIBRARY_PATH"], str(folder))
        finally:
            plat.NAME, plat.P, mt.SERVER_CMD = saved
            mt.android_api = api_level

    def test_the_phones_own_version_is_asked(self):
        """(Fable, 23 Dec) sys.getandroidapilevel() says what Python was built for (24): the translator was off everywhere."""
        import platform

        import builtin_mt as mt
        had = getattr(platform, "android_ver", None)
        platform.android_ver = lambda: types.SimpleNamespace(release="16", api_level=36)
        sys.getandroidapilevel = lambda: 24
        try:
            self.assertEqual(mt.android_api(), 36)
        finally:
            del sys.getandroidapilevel
            if had:
                platform.android_ver = had
            else:
                del platform.android_ver

    def test_the_default_is_switched_once(self):
        """(Fable, 23 Dec) android_mt wasn't among the known settings, so every start put DeepL back to Built-in."""
        import builtin_mt as mt
        import main_android
        _, api, _ = kmtest.app()
        saved = {k: api.settings.get(k) for k in ("tr_default", "deepl_key", "android_mt", "android_setup")}
        real, mt.supported = mt.supported, lambda: True
        try:
            api.settings.update({"tr_default": "deepl", "deepl_key": "", "android_mt": False, "android_setup": True})
            main_android._defaults(api, None)
            self.assertEqual(api.settings.get("tr_default"), "builtin")
            api.settings.update({"tr_default": "deepl"})  # picked by hand, its key not typed yet
            main_android._defaults(api, None)
            self.assertEqual(api.settings.get("tr_default"), "deepl")
        finally:
            mt.supported = real
            api.settings.update(saved)


class AndroidStartTest(unittest.TestCase):
    """main_android.start as the shell calls it, on Linux, in its own process."""
    def test_server_starts_and_computer_only_calls_say_so(self):
        d = tempfile.mkdtemp()
        code = f"""
import json, sys, urllib.request
import main_android
port = main_android.start('tok123', json.dumps({{'data': {d!r} + '/data', 'media': {d!r} + '/media',
                                                'models': {d!r} + '/models', 'native': {d!r} + '/native'}}))
def call(n, **a):
    r = urllib.request.Request(f'http://127.0.0.1:{{port}}/api/' + n, data=json.dumps(a).encode(),
                               headers={{'X-Token': 'tok123', 'Content-Type': 'application/json'}})
    return json.loads(urllib.request.urlopen(r, timeout=30).read())
b = call('boot')
out = {{'boot': b['ok'], 'android': b['result']['android'], 'party': call('party_start'), 'mic': call('mic_start'),
       'page': urllib.request.urlopen(f'http://127.0.0.1:{{port}}/?t=tok123', timeout=30).status,
       'link': main_android.shared_link('Listen: https://youtu.be/abc?si=1 shared'),
       'models': [m['id'] for m in b['result']['models']], 'logs': call('open_logs'),
       'video': call('read_video_text', id='x')}}
sys.__stdout__.write(json.dumps(out) + chr(10))
"""
        env = {k: v for k, v in os.environ.items() if not k.startswith("LYRICARDS_")}
        env["KM_PLATFORM"] = "android"
        p = subprocess.run([sys.executable, "-c", code], cwd=str(APP), capture_output=True, text=True, timeout=120,
                           env=env)
        self.assertEqual(p.returncode, 0, p.stderr[-1500:] + p.stdout[-500:])
        out = json.loads(p.stdout.strip().splitlines()[-1])
        self.assertTrue(out["boot"])
        self.assertTrue(out["android"])
        self.assertFalse(out["party"]["ok"])
        self.assertIn("computer", out["party"]["error"])
        self.assertEqual((out["party"]["code"], out["mic"]["code"]), ("UNAVAILABLE", "SOON"), "(V, 24 Dec) coming, or not")
        self.assertEqual(out["page"], 200)
        self.assertEqual(out["link"], "https://youtu.be/abc?si=1")
        self.assertEqual(out["models"], ["turbo", "small", "base", "tiny"], "only the phone's speech models are offered")
        self.assertFalse(out["logs"]["ok"])
        self.assertIn("Copy a report", out["logs"]["error"])
        self.assertIn("reading lyrics from a video", out["video"]["error"])  # (V, 22 Dec: it failed with "No module named 'av'")
        log = (Path(d) / "data" / "log.txt").read_text(encoding="utf-8")
        self.assertIn("(Android) started", log)
        self.assertNotIn("Traceback", log)


class HangUpTest(unittest.TestCase):
    def test_a_window_that_hangs_up_leaves_no_traceback(self):
        import contextlib
        import io

        import httpd
        srv = httpd.LocalServer(("127.0.0.1", 0), httpd.BaseHTTPRequestHandler)
        self.addCleanup(srv.server_close)
        for err, logged in ((ConnectionResetError(104, "reset"), False), (ValueError("a real one"), True)):
            out = io.StringIO()
            with contextlib.redirect_stderr(out):
                try:
                    raise err
                except Exception:
                    srv.handle_error(None, ("127.0.0.1", 1))
            self.assertEqual("Traceback" in out.getvalue(), logged)


if __name__ == "__main__":
    unittest.main()
