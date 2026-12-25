"""Heavy steps in their own processes (F10): the same command lines as 1.10, "@@" lines become progress, a crash or an
"!! message" ends the job as failed with that message, a Stop ends the process, a hung process is ended, a child ends
by itself when the app is gone, and only the app's own leftover workers are ended at the next start."""
import os
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest
from pathlib import Path

import kmtest

assert kmtest.ROOT

from infra import proc  # noqa: E402
from infra.jobs import Jobs, MemoryRows  # noqa: E402
from infra.workers import WorkerFailed, parse, run_worker  # noqa: E402
from plat import P, fake  # noqa: E402

from test_jobs import Settings, until  # noqa: E402
from test_procs import gone, wait_gone  # noqa: E402


def script(body, name="worker.py"):
    d = Path(tempfile.mkdtemp(prefix="km-worker-"))
    p = d / name
    p.write_text(textwrap.dedent(body), encoding="utf-8")
    return str(p)


GOOD = script("""
    import time
    print("loading", flush=True)
    for i in range(1, 4):
        print(f"@@ {i / 4:.3f} {9 - 3 * i} Listening to the song: {i} of 3", flush=True)
    print("@@ 1.000 0 Done", flush=True)
""")
BAD = script("""
    import sys
    print("@@ 0.100 -1 Loading the speech model...", flush=True)
    print("!! RuntimeError: CUDA failed with error out of memory", flush=True)
    sys.exit(1)
""")
CRASH = script("""
    import os
    print("@@ 0.200 -1 Listening", flush=True)
    print("Fatal Python error: Segmentation fault", flush=True)
    os._exit(139)
""")
SLOW = script("""
    import subprocess, sys, time
    g = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"])
    print(f"@@ 0.100 -1 child {g.pid}", flush=True)
    time.sleep(120)
""")
SILENT = script("""
    import time
    print("@@ 0.100 -1 starting", flush=True)
    time.sleep(120)
""")


def runner():
    jobs = Jobs(MemoryRows(), None, fake.make(), Settings(parallel=1))
    shown, failed = [], []
    jobs._progress = lambda job, text: shown.append((round(job.progress, 3), job.eta_s, text))
    return jobs, shown, failed


class WorkerJobTest(unittest.TestCase):
    def job(self, path, **kw):
        jobs, shown, failed = runner()
        tail = []

        def step(ctx, song, args):
            tail.extend(run_worker("script", {"script": path}, ctx=ctx, platform=jobs.P,
                                   on_progress=lambda f, eta, text: ctx.progress(f, text, eta), **kw))
        jobs.register("work", step, "heavy", on_fail=lambda song, msg: failed.append(msg))
        jobs.start()
        jid = jobs.submit("s", "work")
        self.assertTrue(until(lambda: jobs.rows.get(jid)["state"] in ("done", "failed", "stopped"), 20))
        return jobs, jid, shown, failed, tail

    def test_progress_lines_become_progress(self):
        jobs, jid, shown, failed, tail = self.job(GOOD)
        self.assertEqual(jobs.rows.get(jid)["state"], "done")
        self.assertEqual(shown, [(0.25, 6.0, "Listening to the song: 1 of 3"), (0.5, 3.0, "Listening to the song: 2 of 3"),
                                 (0.75, 0.0, "Listening to the song: 3 of 3"), (1.0, 0.0, "Done")])
        self.assertEqual(tail, ["loading"])
        self.assertEqual(failed, [])

    def test_error_line_is_the_failure_message(self):
        jobs, jid, shown, failed, _ = self.job(BAD)
        row = jobs.rows.get(jid)
        self.assertEqual(row["state"], "failed")
        self.assertEqual(row["error"], "RuntimeError: CUDA failed with error out of memory")
        self.assertEqual(failed, ["RuntimeError: CUDA failed with error out of memory"])

    def test_a_crash_fails_the_job_not_the_app(self):
        jobs, jid, _, failed, _ = self.job(CRASH)
        self.assertEqual(jobs.rows.get(jid)["state"], "failed")
        self.assertEqual(jobs.rows.get(jid)["error"], "Fatal Python error: Segmentation fault")

    def test_stop_ends_the_worker_and_its_children(self):
        jobs, shown, _ = runner()
        pids = []

        def step(ctx, song, args):
            run_worker("script", {"script": SLOW}, ctx=ctx, platform=jobs.P,
                       on_progress=lambda f, eta, text: pids.append(int(text.split()[1])))
        jobs.register("work", step, "heavy")
        jobs.start()
        jid = jobs.submit("s", "work")
        self.assertTrue(until(lambda: pids and jobs.running))
        worker = next(iter(jobs.running.values())).handles[0].pid
        self.assertEqual(jobs.rows.get(jid)["pid"], worker)  # kept for the next start, in case the app crashes now
        t = time.time()
        jobs.stop("s")
        self.assertTrue(wait_gone([worker, pids[0]], 3.0 - (time.time() - t)))
        self.assertTrue(until(lambda: not jobs.running))
        self.assertEqual(jobs.rows.get(jid)["state"], "stopped")

    def test_silent_worker_is_ended(self):
        with self.assertRaises(WorkerFailed) as e:
            run_worker("script", {"script": SILENT}, silence=0.6)
        self.assertTrue(e.exception.hung)


class CommandLineTest(unittest.TestCase):
    """start_worker builds 1.10's own command lines for transcribe.py and separate.py."""
    def capture(self, kind, args):
        got = {}
        procs = P.procs
        real = procs.spawn
        procs.spawn = lambda argv, **kw: got.update(argv=argv, env=kw.get("env")) or "handle"
        try:
            procs.start_worker(kind, args)
        finally:
            procs.spawn = real
        return got

    def test_transcribe(self):
        got = self.capture("transcribe", {"audio": "a.m4a", "lang": "ko", "model": "turbo", "device": "auto", "out": "o.json",
                                          "partial": "p.json", "threads": 3})
        self.assertEqual(got["argv"][0], P.tools.python())
        self.assertEqual(Path(got["argv"][1]), kmtest.ROOT / "app" / "transcribe.py")
        self.assertEqual(got["argv"][2:], ["a.m4a", "ko", "turbo", "auto", "o.json", str(os.getpid()), "p.json"])
        self.assertEqual(got["env"]["LYRICARDS_THREADS"], "3")

    @unittest.skipIf(os.name == "nt", "Windows sets it when the step starts")
    def test_steps_run_below_the_app(self):
        """A heavy step gives way to the song being played (V, 22 Dec)."""
        here = os.getpriority(os.PRIO_PROCESS, 0)
        code = [sys.executable, "-c", "import time; time.sleep(5)"]
        for background, want in ((True, max(here, 5)), (False, here)):
            h = P.procs.spawn(code, background=background)
            try:
                self.assertEqual(os.getpriority(os.PRIO_PROCESS, h.pid), want)
            finally:
                h.stop()

    def test_separate(self):
        got = self.capture("separate", {"src": "a.m4a", "voice": "v.flac", "model": "m.onnx", "device": "cpu",
                                        "music": "k.m4a", "sing": "k.voice.m4a"})
        self.assertEqual(Path(got["argv"][1]), kmtest.ROOT / "app" / "separate.py")
        self.assertEqual(got["argv"][2:], ["a.m4a", "v.flac", "m.onnx", "cpu", str(os.getpid()), "k.m4a", "k.voice.m4a"])

    def test_parse(self):
        self.assertEqual(parse("@@ 0.500 12 Separating: 3 of 6"), ("progress", 0.5, 12.0, "Separating: 3 of 6"))
        self.assertEqual(parse("!! out of memory"), ("error", "out of memory"))
        self.assertEqual(parse("@@ x"), ("text", "@@ x"))


class ProcTest(unittest.TestCase):
    def test_alive(self):
        self.assertTrue(proc.alive(os.getpid()))
        p = subprocess.Popen([sys.executable, "-c", "pass"])
        p.wait()
        self.assertFalse(proc.alive(p.pid) and not gone(p.pid))

    def test_child_ends_when_the_app_is_gone(self):
        """A worker started by a stand-in "app" that then disappears ends itself (watch_parent)."""
        app_dir = str(kmtest.ROOT / "app")
        child = f"import sys, time; sys.path.insert(0, {app_dir!r}); from infra.proc import watch_parent; " \
                "watch_parent(int(sys.argv[1])); time.sleep(60)"  # the app's pid comes on the command line, as in the app
        middle = (f"import os, subprocess, sys; c = subprocess.Popen([sys.executable, '-c', {child!r}, str(os.getpid())], "
                  "stdout=subprocess.DEVNULL, "
                  "stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL); print(c.pid, flush=True)")
        out = subprocess.run([sys.executable, "-c", middle], capture_output=True, text=True, timeout=30).stdout
        pid = int(out.strip())
        self.assertTrue(wait_gone([pid], 8.0), "the worker kept running after its app was gone")

    def test_only_our_own_leftover_workers_are_ended(self):
        ours = subprocess.Popen([sys.executable, script("import time; time.sleep(60)", name="transcribe.py")])
        other = subprocess.Popen([sys.executable, script("import time; time.sleep(60)", name="something.py")])
        try:
            time.sleep(0.3)
            self.assertTrue(proc.is_ours(ours.pid))
            self.assertFalse(proc.is_ours(other.pid))
            self.assertFalse(proc.end_orphan(other.pid))
            self.assertTrue(proc.end_orphan(ours.pid))
            self.assertTrue(wait_gone([ours.pid], 3.0))
            self.assertFalse(gone(other.pid))
            self.assertFalse(proc.is_ours(ours.pid))  # gone now
        finally:
            other.kill()
            ours.kill()


if __name__ == "__main__":
    unittest.main()
