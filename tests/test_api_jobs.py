"""The app's song queue on the job runner, through the real Api with a stand-in transcribe.py (same command line, same
output lines): 1.10's queue order and its "N songs ahead" texts, the same "song" events, the "Couldn't write down the
lyrics" message, and Stop then Try again never leaving a song "working"."""
import json
import tempfile
import textwrap
import time
import unittest
from pathlib import Path

import kmtest

from test_jobs import until
from test_procs import wait_gone

FAKE = textwrap.dedent('''
    import json, os, sys, time
    from pathlib import Path
    audio, lang, model, device, out = sys.argv[1:6]
    gates = Path(os.environ["KM_FAKE_GATES"])
    name = Path(audio).stem
    with open(gates / "started.txt", "a") as f:
        f.write(name + "\\n")
    (gates / f"{name}.pid").write_text(str(os.getpid()))
    print("@@ 0.300 -1 Loading the speech model...", flush=True)
    while not (gates / f"{name}.go").exists():
        if (gates / f"{name}.fail").exists():
            print("!! RuntimeError: boom", flush=True)
            sys.exit(1)
        print("@@ 0.500 20 Listening to the song: 0:30 of 3:00", flush=True)
        time.sleep(0.1)
    words = [{"w": " Hola", "s": 1.0, "e": 1.5, "p": 0.9, "seg_start": True}, {"w": " mundo", "s": 1.6, "e": 2.2, "p": 0.9},
             {"w": " otra", "s": 5.0, "e": 5.5, "p": 0.9, "seg_start": True}, {"w": " vez", "s": 5.6, "e": 6.0, "p": 0.9}]
    Path(out).write_text(json.dumps({"words": words, "device": "cpu", "language": "es", "seconds": 1}))
    print("@@ 1.000 0 Done", flush=True)
''')


class ApiQueueTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv, cls.api, _ = kmtest.app()
        from plat import P
        cls.P = P
        cls.gates = Path(tempfile.mkdtemp(prefix="km-gates-"))
        cls.script = cls.gates / "transcribe.py"
        cls.script.write_text(FAKE, encoding="utf-8")
        cls.saved = dict(P.procs.WORKERS)
        script = str(cls.script)
        P.procs.WORKERS["transcribe"] = lambda a: [script, *cls.saved["transcribe"](a)[1:]]
        import os
        os.environ["KM_FAKE_GATES"] = str(cls.gates)
        cls.api.settings.update({"parallel": 1, "clean_vocals": False, "check_lrclib": False})
        cls.events = cls.api.events.subscribe()

    @classmethod
    def tearDownClass(cls):
        cls.P.procs.WORKERS.clear()
        cls.P.procs.WORKERS.update(cls.saved)
        cls.api.events.unsubscribe(cls.events)

    def tearDown(self):
        # every stand-in still waiting is let go, so nothing of this test keeps the heavy slot
        for f in self.gates.glob("*.pid"):
            (self.gates / (f.stem + ".go")).touch()
        until(lambda: not self.api.jobs.running and not self.api.jobs.queue, 15)

    def song(self, name):
        from paths import AUDIO
        AUDIO.mkdir(parents=True, exist_ok=True)
        (AUDIO / f"{name}.m4a").write_bytes(b"not really audio")
        self.api.store.save_song(name, url=f"https://example.com/{name}", title=name, lang="es", audio=f"{name}.m4a",
                                 status="ready", genre="pop", kind="song")
        return name

    def drain(self):
        got = []
        while not self.events.empty():
            got.append(json.loads(self.events.get_nowait()))
        return got

    def status(self, sid):
        return self.api.store.song(sid)["status"]

    def started(self):
        f = self.gates / "started.txt"
        return f.read_text().split() if f.exists() else []

    def test_queue_order_and_songs_ahead(self):
        a, b, c = self.song("qa"), self.song("qb"), self.song("qc")
        self.drain()
        for sid in (a, b, c):
            self.assertTrue(self.api.retranscribe(sid))
        self.assertTrue(until(lambda: "qa" in self.started()))
        self.assertTrue(until(lambda: self.api.store.song(b)["step"] == "Waiting to be transcribed (1 song ahead)"))
        self.assertEqual(self.api.store.song(c)["step"], "Waiting to be transcribed (2 songs ahead)")
        self.assertEqual((self.status(b), self.status(c)), ("queued", "queued"))
        at = {x["id"]: x.get("queue_at") for x in self.api.songs()}  # the Processing list: in the order they joined
        self.assertLess(at[a], at[b])
        self.assertLess(at[b], at[c])
        ev = []

        def working():
            ev.extend(self.drain())
            return [e for e in ev if e["type"] == "song" and e["id"] == "qa" and e.get("status") == "working"
                    and e.get("progress") and e["progress"] > 0.5]
        self.assertTrue(until(working, 10))  # the stand-in's "@@ 0.500" lines have been read
        self.assertIn({"type": "song", "id": "qc", "status": "queued", "step": "Waiting to be transcribed (2 songs ahead)"}, ev)
        working = working()
        self.assertEqual(set(working[-1]) - {"started", "at"}, {"type", "id", "status", "step", "progress", "eta"})
        self.assertAlmostEqual(working[-1]["progress"], 0.2 + 0.75 * 0.5, places=3)  # 1.10's mapping of "@@" lines
        (self.gates / "qa.go").touch()
        self.assertTrue(until(lambda: self.status(a) == "ready", 10))
        self.assertTrue(until(lambda: self.api.store.song(c)["step"] == "Waiting to be transcribed (1 song ahead)"))
        (self.gates / "qb.go").touch()
        (self.gates / "qc.go").touch()
        self.assertTrue(until(lambda: self.status(c) == "ready", 10))
        self.assertEqual([x for x in self.started() if x in ("qa", "qb", "qc")], ["qa", "qb", "qc"])
        self.assertEqual([l["text"] for l in self.api.store.lines(a)], ["Hola mundo", "otra vez"])
        ev = []

        def ready():  # (the event comes just after the status is saved: waited for)
            ev.extend(self.drain())
            return [e["id"] for e in ev if e["type"] == "song" and e.get("status") == "ready"]
        until(lambda: len(ready()) >= 3, 10)
        self.assertEqual(ready(), ["qa", "qb", "qc"])

    def test_failure_message_is_1_10s(self):
        sid = self.song("qfail")
        (self.gates / "qfail.fail").touch()
        self.api.retranscribe(sid)
        self.assertTrue(until(lambda: self.status(sid) == "failed", 10))
        self.assertEqual(self.api.store.song(sid)["error"], "Couldn't write down the lyrics: RuntimeError: boom")

    def test_stop_then_try_again_never_leaves_working(self):
        sid = self.song("qstop")
        self.api.retranscribe(sid)
        pidf = self.gates / "qstop.pid"
        self.assertTrue(until(pidf.exists))
        self.assertTrue(until(lambda: self.status(sid) == "working"))
        pid = int(pidf.read_text())
        t = time.time()
        self.api.cancel(sid)
        self.assertEqual(self.status(sid), "stopped")  # at once
        self.assertLess(time.time() - t, 1.0)
        self.api.retry_song(sid)  # Try again while the old run is still being ended
        self.assertTrue(wait_gone([pid], 3.0), "the stopped transcription outlived Stop by 3 s")
        self.assertTrue(until(lambda: self.started().count("qstop") == 2, 10))
        self.assertIn(self.status(sid), ("queued", "working"))
        (self.gates / "qstop.go").touch()
        self.assertTrue(until(lambda: self.status(sid) == "ready", 10))
        time.sleep(0.3)
        self.assertEqual(self.status(sid), "ready")  # the stopped run wrote nothing after
        rows = self.api.store.q("SELECT step, state FROM jobs WHERE song = ? ORDER BY id", (sid,))
        self.assertEqual([(r["step"], r["state"]) for r in rows],
                         [("transcribe", "stopped"), ("song", "done"), ("transcribe", "done")])

    def test_stop_a_waiting_song(self):
        a, b = self.song("qw1"), self.song("qw2")
        self.api.retranscribe(a)
        self.api.retranscribe(b)
        self.assertTrue(until(lambda: "qw1" in self.started()))
        self.api.cancel(b)
        self.assertEqual(self.status(b), "stopped")
        (self.gates / "qw1.go").touch()
        self.assertTrue(until(lambda: self.status(a) == "ready", 10))
        time.sleep(0.3)
        self.assertNotIn("qw2", self.started())
        self.assertEqual(self.status(b), "stopped")


if __name__ == "__main__":
    unittest.main()


RESTART = textwrap.dedent('''
    import json, os, subprocess, sys, time
    sys.path.insert(0, sys.argv[1])
    from pathlib import Path
    gates = Path(os.environ["KM_FAKE_GATES"])
    from plat import P
    real = dict(P.procs.WORKERS)
    P.procs.WORKERS["transcribe"] = lambda a: [str(gates / "transcribe.py"), *real["transcribe"](a)[1:]]
    from paths import AUDIO, DATA
    from store import Store
    from infra.jobs import LibraryRows
    AUDIO.mkdir(parents=True, exist_ok=True)
    st = Store(DATA / "library.db")
    rows = LibraryRows(st)
    # what a crash left: two songs "working", their transcriptions "running"; one already cut off once before
    orphan = subprocess.Popen([sys.executable, str(gates / "transcribe.py"), "x", "es", "turbo", "cpu", "o.json"],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
                              start_new_session=os.name != "nt")
    for sid, attempt, pid in (("r1", 0, orphan.pid), ("r2", 1, 0)):
        (AUDIO / f"{sid}.m4a").write_bytes(b"x")
        st.save_song(sid, title=sid, lang="es", audio=f"{sid}.m4a", status="working", step="Listening...", genre="pop", kind="song")
        rows.add(song=sid, step="transcribe", resource="heavy", state="running", attempt=attempt, run=1, tier="", progress=0.5,
                 eta_s=10, error="", pid=pid, args={"model": None}, created=time.time())
    # a song left "queued" by 1.10 (no job row)
    (AUDIO / "r3.m4a").write_bytes(b"x")
    st.save_song("r3", title="r3", lang="es", audio="r3.m4a", status="queued", genre="pop", kind="song")
    st.db.close()
    (gates / "r1.go").touch(); (gates / "r3.go").touch()
    import server
    api = server.Api()
    api.settings.update({"check_lrclib": False})
    end = time.time() + 20
    while time.time() < end and api.store.song("r1")["status"] != "ready" or api.store.song("r3")["status"] != "ready":
        time.sleep(0.1)
    time.sleep(0.5)
    print(json.dumps({
        "status": {s: api.store.song(s)["status"] for s in ("r1", "r2", "r3")},
        "error_r2": api.store.song("r2")["error"],
        "orphan_gone": orphan.poll() is not None,
        "jobs": [(r["song"], r["step"], r["state"], r["attempt"]) for r in api.store.q("SELECT * FROM jobs ORDER BY id")],
    }))
    api.shutdown()
''')


class RestartTest(unittest.TestCase):
    def test_nothing_stays_working_after_a_crash(self):
        import os
        import subprocess
        import sys
        gates = Path(tempfile.mkdtemp(prefix="km-restart-"))
        (gates / "transcribe.py").write_text(FAKE, encoding="utf-8")
        child = gates / "restart.py"
        child.write_text(RESTART, encoding="utf-8")
        env = {**os.environ, "KM_FAKE_GATES": str(gates), "LYRICARDS_DATA": str(gates / "data"),
               "LYRICARDS_MODELS": str(gates / "models")}
        p = subprocess.run([sys.executable, str(child), str(kmtest.ROOT / "app")], capture_output=True, text=True,
                           timeout=90, env=env, cwd=str(gates))
        (gates / "x.fail").touch()  # the stand-in orphan ends itself now, if it is still there
        self.assertEqual(p.returncode, 0, p.stderr[-2000:])
        got = json.loads(p.stdout.strip().splitlines()[-1])
        self.assertEqual(got["status"], {"r1": "ready", "r2": "failed", "r3": "ready"})
        from infra.jobs import TRIED_OUT
        self.assertEqual(got["error_r2"], TRIED_OUT)
        if os.name != "nt":  # Windows: the orphan check reads the command line through WMI (checked by test_workers)
            self.assertTrue(got["orphan_gone"], "the worker left by the crash was not ended")
        self.assertIn(["r1", "transcribe", "done", 1], got["jobs"])
        self.assertIn(["r2", "transcribe", "failed", 2], got["jobs"])
        self.assertIn(["r3", "transcribe", "done", 0], got["jobs"])
