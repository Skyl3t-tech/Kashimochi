"""The job runner (infra/jobs.py, F09) on a fake platform: slot limits, a stale result dropped, Stop of a waiting and of
a running job, and every way out of a job ending in a final state."""
import tempfile
import threading
import time
import unittest
from pathlib import Path

import kmtest

assert kmtest.ROOT  # the app's path and a test data folder

from infra.errors import UserError  # noqa: E402
from infra.jobs import Jobs, MemoryRows  # noqa: E402
from plat import fake  # noqa: E402


class Settings(dict):
    def get(self, k, default=None):
        return super().get(k, default)


class Handle:
    """A stand-in for a tool process: stop() is remembered."""
    def __init__(self):
        self.stopped = threading.Event()

    def stop(self):
        self.stopped.set()

    def alive(self):
        return not self.stopped.is_set()


def until(cond, seconds=5.0):
    end = time.time() + seconds
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.01)
    return cond()


class Runner:
    """Jobs on the fake platform with steps the test drives: each running step waits for its gate."""
    def __init__(self, parallel=1, android=False):
        self.P = fake.make()
        if android:
            self.P.procs.in_process = True
        self.rows = MemoryRows()
        self.jobs = Jobs(self.rows, None, self.P, Settings(parallel=parallel))
        self.gates, self.active, self.max_active, self.log = {}, {}, {}, []
        self.lock = threading.Lock()
        self.failed = []
        for step, res in (("heavy", "heavy"), ("sep", "sep"), ("net", "net"), ("light", "light")):
            self.jobs.register(step, self.step, res, on_fail=lambda song, msg: self.failed.append((song, msg)))
        self.jobs.start()

    def gate(self, song):
        return self.gates.setdefault(song, threading.Event())

    def step(self, ctx, song, args):
        res = ctx.job.resource
        with self.lock:
            self.active[res] = self.active.get(res, 0) + 1
            self.max_active[res] = max(self.max_active.get(res, 0), self.active[res])
            self.log.append(("start", song, ctx.job.step))
        try:
            if args.get("handle"):
                ctx.track(args["handle"])
            while not self.gate(song).wait(0.02):
                ctx.check()
            if args.get("raise"):
                raise args["raise"]
            if args.get("temp"):
                ctx.temp(args["temp"])
                Path(args["temp"]).write_text("partial result")
            ctx.check()  # before the result is written
            self.log.append(("result", song, ctx.job.run))
        finally:
            with self.lock:
                self.active[res] -= 1

    def state(self, jid):
        return self.rows.get(jid)["state"]


class SlotTest(unittest.TestCase):
    def test_heavy_follows_parallel_setting(self):
        for parallel in (1, 2, 3):
            r = Runner(parallel=parallel)
            ids = [r.jobs.submit(f"s{i}", "heavy") for i in range(5)]
            self.assertTrue(until(lambda: len(r.jobs.running) == parallel))
            time.sleep(0.1)
            self.assertEqual(len(r.jobs.running), parallel)
            for i in range(5):
                r.gate(f"s{i}").set()
            self.assertTrue(until(lambda: all(r.state(j) == "done" for j in ids)))
            self.assertEqual(r.max_active["heavy"], parallel)

    def test_sep_net_light_limits_and_independence(self):
        r = Runner(parallel=3)
        ids = [r.jobs.submit(f"a{i}", "sep") for i in range(3)] + [r.jobs.submit(f"b{i}", "net") for i in range(3)] + \
              [r.jobs.submit(f"c{i}", "light") for i in range(4)] + [r.jobs.submit("d", "heavy")]
        self.assertTrue(until(lambda: len(r.jobs.running) == 1 + 1 + 2 + 1))  # sep 1, net 1, light 2, heavy (not blocked)
        for g in list("abcd"):
            for i in range(4):
                r.gate(f"{g}{i}" if g != "d" else "d").set()
        self.assertTrue(until(lambda: all(r.state(j) == "done" for j in ids)))
        self.assertEqual((r.max_active["sep"], r.max_active["net"], r.max_active["light"]), (1, 1, 2))

    def test_same_step_submitted_at_once_queues_once(self):
        """Many submits of one song's step at the same instant: one job (review, 20 Dec)."""
        r = Runner(parallel=1)
        first = r.jobs.submit("busy", "heavy")
        self.assertTrue(until(lambda: len(r.jobs.running) == 1))
        got, start = [], threading.Event()

        def go():
            start.wait()
            got.append(r.jobs.submit("q", "heavy"))
        ts = [threading.Thread(target=go) for _ in range(8)]
        [t.start() for t in ts]
        start.set()
        [t.join() for t in ts]
        self.assertEqual(len(set(got)), 1)
        self.assertEqual(sum(1 for j in r.jobs.queue if j.song == "q"), 1)
        r.gate("busy").set()
        r.gate("q").set()
        self.assertTrue(until(lambda: r.state(first) == "done" and r.state(got[0]) == "done"))

    def test_android_one_heavy_in_total_sep_counts(self):
        r = Runner(parallel=3, android=True)
        ids = [r.jobs.submit("x", "sep"), r.jobs.submit("y", "heavy"), r.jobs.submit("z", "heavy")]
        self.assertTrue(until(lambda: len(r.jobs.running) == 1))
        time.sleep(0.1)
        self.assertEqual([j.song for j in r.jobs.running.values()], ["x"])
        for s in "xyz":
            r.gate(s).set()
        self.assertTrue(until(lambda: all(r.state(j) == "done" for j in ids)))
        self.assertEqual(r.max_active.get("heavy", 0) + r.max_active.get("sep", 0), 2)  # never both at once
        starts = [e[1] for e in r.log if e[0] == "start"]
        self.assertEqual(starts, ["x", "y", "z"])  # in the order they came

    def test_one_job_per_song_at_a_time(self):
        r = Runner(parallel=3)
        a = r.jobs.submit("s", "net")
        b = r.jobs.submit("s", "heavy")
        self.assertTrue(until(lambda: r.state(a) == "running"))
        time.sleep(0.1)
        self.assertEqual(r.state(b), "queued")
        r.gate("s").set()
        self.assertTrue(until(lambda: r.state(b) == "done"))

    def test_nested_sep_slot(self):
        r = Runner(parallel=2)
        inside = []

        def heavy_with_sep(ctx, song, args):
            with ctx.slot("sep"):
                inside.append(song)
                time.sleep(0.1)
                self.assertEqual(r.jobs.used["sep"], 1)
        r.jobs.register("hs", heavy_with_sep, "heavy")
        ids = [r.jobs.submit("p", "hs"), r.jobs.submit("q", "hs")]
        self.assertTrue(until(lambda: all(r.state(j) == "done" for j in ids)))
        self.assertEqual(sorted(inside), ["p", "q"])
        self.assertEqual(r.jobs.used["sep"], 0)


class StopTest(unittest.TestCase):
    def test_stop_a_waiting_job(self):
        r = Runner()
        a, b = r.jobs.submit("a", "heavy"), r.jobs.submit("b", "heavy")
        self.assertTrue(until(lambda: r.state(a) == "running"))
        r.jobs.stop("b")
        self.assertEqual(r.state(b), "stopped")
        self.assertIsNone(r.jobs.position("b"))
        r.gate("a").set()
        r.gate("b").set()
        self.assertTrue(until(lambda: r.state(a) == "done"))
        time.sleep(0.1)
        self.assertNotIn(("start", "b", "heavy"), r.log)

    def test_stop_a_running_job_ends_its_process_and_frees_the_slot_after(self):
        r = Runner()
        h = Handle()
        a = r.jobs.submit("a", "heavy", {"handle": h})
        b = r.jobs.submit("b", "heavy")
        self.assertTrue(until(lambda: r.state(a) == "running"))
        r.jobs.stop("a")
        self.assertEqual(r.state(a), "stopped")  # shown at once
        self.assertTrue(h.stopped.wait(2))
        self.assertTrue(until(lambda: r.state(b) == "running"))
        r.gate("b").set()
        self.assertTrue(until(lambda: r.state(b) == "done"))
        self.assertEqual(r.state(a), "stopped")
        self.assertEqual(r.failed, [])  # a Stop isn't a failure
        self.assertNotIn("a", [e[1] for e in r.log if e[0] == "result"])

    def test_track_after_stop_stops_at_once(self):
        r = Runner()
        late = Handle()
        seen = threading.Event()

        def step(ctx, song, args):
            seen.set()
            while not r.jobs._stale(ctx.job):
                time.sleep(0.01)
            ctx.track(late)  # started its tool just as the Stop came
            ctx.check()
        r.jobs.register("late", step, "heavy")
        j = r.jobs.submit("x", "late")
        self.assertTrue(seen.wait(2))
        r.jobs.stop("x")
        self.assertTrue(late.stopped.wait(2))
        self.assertTrue(until(lambda: "x" not in [k.song for k in r.jobs.running.values()]))
        self.assertEqual(r.state(j), "stopped")


class FollowTest(unittest.TestCase):
    def test_stop_on_the_new_id_reaches_a_renamed_job(self):
        r = Runner()
        h = Handle()
        renamed = threading.Event()

        def step(ctx, song, args):
            ctx.track(h)
            ctx.follow("real-id")  # a link's "pending-…" song got its real id
            renamed.set()
            while True:
                ctx.check()
                time.sleep(0.01)
        r.jobs.register("song", step, "net")
        j = r.jobs.submit("pending-1", "song")
        self.assertTrue(renamed.wait(2))
        self.assertEqual(r.rows.get(j)["song"], "real-id")
        r.jobs.stop("real-id")
        self.assertTrue(h.stopped.wait(2))
        self.assertTrue(until(lambda: not r.jobs.running))
        self.assertEqual(r.state(j), "stopped")


class StaleTest(unittest.TestCase):
    def test_result_of_a_run_older_than_a_stop_is_dropped(self):
        r = Runner()
        tmp = Path(tempfile.mkdtemp()) / "part.json"
        old_written = threading.Event()

        def step(ctx, song, args):
            if args.get("old"):
                ctx.temp(str(tmp))
                tmp.write_text("old run")
                old_written.set()
                # the old run doesn't look at the Stop (a tool that ignored it) and finishes anyway
                while not r.gate("go").is_set():
                    time.sleep(0.01)
                if not ctx.stale():
                    r.log.append(("result", song, ctx.job.run))
            else:
                r.log.append(("result", song, ctx.job.run))
        r.jobs.register("t", step, "heavy")
        r.jobs.register("t2", step, "light")
        old = r.jobs.submit("s", "t", {"old": True})
        self.assertTrue(old_written.wait(2))
        r.jobs.stop("s")               # Stop...
        new = r.jobs.submit("s", "t2")  # ...then Try again, while the old run is still busy
        self.assertGreater(r.rows.get(new)["run"], r.rows.get(old)["run"])
        r.gate("go").set()
        self.assertTrue(until(lambda: r.state(new) == "done"))
        self.assertTrue(until(lambda: not r.jobs.running))
        self.assertEqual([e for e in r.log if e[0] == "result"], [("result", "s", r.rows.get(new)["run"])])
        self.assertEqual(r.state(old), "stopped")  # its final write ("done") was dropped
        self.assertTrue(until(lambda: not tmp.exists()))  # and its temporary file deleted (just after its state)

    def test_progress_of_a_stale_job_is_not_shown(self):
        r = Runner()
        shown = []
        r.jobs._progress = lambda job, text: shown.append(job.progress)
        go = threading.Event()

        def step(ctx, song, args):
            ctx.progress(0.3)
            go.wait(2)
            ctx.progress(0.9)  # after the Stop
        r.jobs.register("p", step, "heavy")
        r.jobs.submit("s", "p")
        self.assertTrue(until(lambda: shown == [0.3]))
        r.jobs.stop("s")
        go.set()
        self.assertTrue(until(lambda: not r.jobs.running))
        self.assertEqual(shown, [0.3])

    def test_submit_while_running_runs_once_more(self):
        r = Runner(parallel=2)
        runs = []
        go = threading.Event()

        def timing(ctx, song, args):
            runs.append(args.get("n"))
            if len(runs) == 1:
                go.wait(2)
        r.jobs.register("timing", timing, "heavy")
        first = r.jobs.submit("s", "timing", {"n": 1})
        self.assertTrue(until(lambda: runs == [1]))
        self.assertEqual(r.jobs.submit("s", "timing", {"n": 2}), first)  # not beside it
        self.assertEqual(len(r.jobs.running), 1)
        go.set()
        self.assertTrue(until(lambda: runs == [1, 2] and not r.jobs.running and not r.jobs.queue))

    def test_waiting_step_is_not_queued_twice(self):
        r = Runner()
        r.jobs.submit("a", "heavy")
        b1 = r.jobs.submit("b", "heavy")
        self.assertEqual(r.jobs.submit("b", "heavy"), b1)
        self.assertEqual(len([j for j in r.jobs.queue if j.song == "b"]), 1)
        r.gate("a").set()
        r.gate("b").set()


class FinalStateTest(unittest.TestCase):
    def test_every_way_out_writes_a_final_state(self):
        r = Runner(parallel=3)
        cases = {"ok": None, "user": UserError("No singing was found."), "crash": ZeroDivisionError("x"),
                 "mem": MemoryError()}
        ids = {k: r.jobs.submit(k, "heavy", {"raise": e} if e else {}) for k, e in cases.items()}
        ids["stopped"] = r.jobs.submit("stopped", "light")
        self.assertTrue(until(lambda: r.state(ids["stopped"]) == "running"))
        r.jobs.stop("stopped")
        for k in cases:
            r.gate(k).set()
        self.assertTrue(until(lambda: all(r.state(j) in ("done", "failed", "stopped") for j in ids.values())))
        self.assertTrue(until(lambda: not r.jobs.running))
        got = {k: (r.rows.get(j)["state"], r.rows.get(j)["error"]) for k, j in ids.items()}
        self.assertEqual(got["ok"], ("done", ""))
        self.assertEqual(got["user"], ("failed", "No singing was found."))
        self.assertEqual(got["crash"][0], "failed")
        self.assertTrue(got["crash"][1].startswith("Something went wrong"))
        self.assertIn("memory", got["mem"][1])
        self.assertEqual(got["stopped"], ("stopped", ""))
        self.assertEqual(sorted(s for s, _ in r.failed), ["crash", "mem", "user"])
        self.assertEqual(r.jobs.used, {"heavy": 0, "sep": 0, "net": 0, "light": 0})

    def test_silent_step_fails_as_hung(self):
        r = Runner()
        h = Handle()

        def silent(ctx, song, args):
            ctx.track(h)
            while h.alive():
                time.sleep(0.02)
            raise RuntimeError("the tool was ended")
        r.jobs.register("quiet", silent, "heavy", silence=1)
        j = r.jobs.submit("s", "quiet")
        self.assertTrue(until(lambda: r.state(j) == "failed", 6))
        self.assertTrue(h.stopped.is_set())
        self.assertIn("stopped responding", r.rows.get(j)["error"])

    def test_shutdown_puts_running_back_to_queued(self):
        r = Runner()
        h = Handle()
        j = r.jobs.submit("s", "heavy", {"handle": h})
        self.assertTrue(until(lambda: r.state(j) == "running"))
        r.jobs.shutdown()
        self.assertTrue(h.stopped.is_set())
        r.gate("s").set()
        self.assertTrue(until(lambda: not r.jobs.running))
        self.assertEqual(r.state(j), "queued")  # carries on at the next start, not counted as a failed attempt
        self.assertEqual(r.rows.get(j)["attempt"], 0)


if __name__ == "__main__":
    unittest.main()
