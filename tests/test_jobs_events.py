"""What the job runner tells: the "job" event's shape and its throttle (4 a second per job), ETAs learnt per step, the
phone's memory budget per RAM tier (with fake device facts), and the platform hooks."""
import threading
import time
import unittest

import kmtest

assert kmtest.ROOT

from infra import budget, jobsignals  # noqa: E402
from infra.events import Events  # noqa: E402
from infra.jobs import Job, Jobs, MemoryRows  # noqa: E402
from plat import fake  # noqa: E402

from test_jobs import Settings, until  # noqa: E402

GB = 1 << 30
MB = 1 << 20


def collect(q):
    import json
    out = []
    while not q.empty():
        out.append(json.loads(q.get_nowait()))
    return out


class EventTest(unittest.TestCase):
    def test_shape_and_throttle(self):
        ev = Events()
        q = ev.subscribe()
        jobs = Jobs(MemoryRows(), ev, fake.make(), Settings(parallel=1))

        def step(ctx, song, args):
            for i in range(200):  # 200 progress calls in about 0.6 s
                ctx.progress(i / 200, "Listening", 30)
                time.sleep(0.003)
        jobs.register("transcribe", step, "heavy")
        jobs.start()
        t = time.time()
        jid = jobs.submit("s1", "transcribe")
        self.assertTrue(until(lambda: jobs.rows.get(jid)["state"] == "done"))
        took = time.time() - t
        got = [m for m in collect(q) if m["type"] == "job"]
        self.assertTrue(got)
        for m in got:
            self.assertEqual(set(m), {"type", "id", "song", "step", "state", "progress", "eta_s", "tier", "run"})
            self.assertEqual((m["id"], m["song"], m["step"]), (jid, "s1", "transcribe"))
        self.assertEqual(got[0]["state"], "running")
        self.assertEqual(got[-1]["state"], "done")
        self.assertEqual(got[-1]["progress"], 1.0)
        progress = [m for m in got if m["state"] == "running"]
        self.assertLessEqual(len(progress), 2 + int(took * 4) + 1)  # at most 4 a second (plus the first)
        self.assertGreaterEqual(len(progress), 2)
        self.assertEqual([m["progress"] for m in progress], sorted(m["progress"] for m in progress))

    def test_states_always_sent(self):
        ev = Events()
        q = ev.subscribe()
        jobs = Jobs(MemoryRows(), ev, fake.make(), Settings(parallel=1))
        go = threading.Event()
        jobs.register("t", lambda ctx, song, args: go.wait(5), "heavy")
        jobs.start()
        a = jobs.submit("a", "t")
        jobs.submit("b", "t")
        self.assertTrue(until(lambda: jobs.rows.get(a)["state"] == "running"))
        jobs.stop("b")
        go.set()
        self.assertTrue(until(lambda: jobs.rows.get(a)["state"] == "done"))
        states = [(m["song"], m["state"]) for m in collect(q) if m["type"] == "job"]
        self.assertIn(("b", "stopped"), states)
        self.assertEqual([s for s in states if s[0] == "a"], [("a", "running"), ("a", "done")])
        self.assertNotIn(("b", "running"), states)

    def test_eta_from_usual_length(self):
        settings = Settings(parallel=1)
        jobs = Jobs(MemoryRows(), None, fake.make(), settings)
        seen = []
        jobs.register("t", lambda ctx, song, args: (time.sleep(0.2), ctx.progress(0.5)), "heavy")
        jobs.start()
        j = jobs.submit("a", "t")
        self.assertTrue(until(lambda: jobs.rows.get(j)["state"] == "done"))
        self.assertIn("t", settings["job_rates"])  # kept in the settings
        jobs2 = Jobs(MemoryRows(), None, fake.make(), settings)
        jobs2.register("t", lambda ctx, song, args: (ctx.progress(0.5), seen.append(ctx.job.eta_s)), "heavy")
        jobs2.start()
        j = jobs2.submit("a", "t")
        self.assertTrue(until(lambda: jobs2.rows.get(j)["state"] == "done"))
        rate = settings["job_rates"]["t"]
        self.assertGreater(rate, 0)
        self.assertEqual(seen, [max(0, round(rate * 0.5))])


class BudgetTest(unittest.TestCase):
    def test_tiers(self):
        self.assertEqual(budget.tier(12 * GB), {"name": "large", "whisper": "turbo", "separation": True})
        self.assertEqual(budget.tier(10 * GB)["name"], "large")
        self.assertEqual(budget.tier(8 * GB), {"name": "medium", "whisper": "small", "separation": "if_free"})
        self.assertEqual(budget.tier(6 * GB)["name"], "medium")
        self.assertEqual(budget.tier(4 * GB), {"name": "small", "whisper": "base", "separation": False})

    def check(self, total, free, what, model=None, free_after=None):
        f = fake.FakeFacts(ram_total=total, ram_free=free)
        waited = []

        def sleep(s):
            waited.append(s)
            if free_after is not None:
                f.free = free_after
        return budget.admit(f, what, model=model, sleep=sleep, collect=lambda: None), waited

    def test_admit_per_tier(self):
        self.assertEqual(self.check(12 * GB, 4 * GB, "whisper", "turbo"), (None, []))
        msg, waited = self.check(12 * GB, 2.6 * GB, "whisper", "turbo")  # 2.3 GB + 0.4 GB margin don't fit in 2.6 GB
        self.assertIn("smaller speech model", msg)
        self.assertEqual(waited, [5])  # collected, waited 5 s, checked once more
        self.assertEqual(self.check(12 * GB, 2.6 * GB, "whisper", "turbo", free_after=4 * GB), (None, [5]))
        self.assertEqual(self.check(12 * GB, 2912 * MB, "whisper", "turbo"), (None, []))  # V's Fold, 23 Dec
        self.assertEqual(self.check(12 * GB, 3 * GB, "separation")[0], None)
        # mid tier: at least 3 GB free, and never less than the peak and the margin (2.9 GB)
        self.assertIsNone(self.check(8 * GB, 3.05 * GB, "separation")[0])
        self.assertIsNotNone(self.check(8 * GB, 2.95 * GB, "separation")[0])
        self.assertEqual(self.check(4 * GB, 4 * GB, "separation"), (budget.SEP_OFF, []))  # off below 6 GB
        self.assertIsNone(self.check(4 * GB, 1.2 * GB, "whisper", "base")[0])

    def test_admit_counts_what_the_app_holds(self):
        f = fake.FakeFacts(ram_total=12 * GB, ram_free=int(2.4 * GB))
        f.ram_own = lambda: int(0.8 * GB)  # the app's own memory, before any heavy step: nothing taken off
        self.assertIsNotNone(budget.admit(f, "whisper", "turbo", sleep=lambda s: None, collect=lambda: None))
        f.ram_own = lambda: int(1.4 * GB)  # 0.6 GB left by an earlier model: 2.7 - 0.6 = 2.1 GB needed
        self.assertIsNone(budget.admit(f, "whisper", "turbo", sleep=lambda s: None, collect=lambda: None))
        f.ram_own = lambda: 100 * MB  # given back to the phone since: nothing taken off
        self.assertIsNotNone(budget.admit(f, "whisper", "turbo", sleep=lambda s: None, collect=lambda: None))

    def test_small_needs_what_was_measured(self):
        """(23 Dec: 1.35 GB measured, 1.0 assumed before) with the margin, 1.8 GB free; base 1.1 GB."""
        self.assertIsNotNone(self.check(12 * GB, 1.7 * GB, "whisper", "small")[0])
        self.assertIsNone(self.check(12 * GB, 1.85 * GB, "whisper", "small")[0])
        self.assertIsNotNone(self.check(12 * GB, 1 * GB, "whisper", "base")[0])

    def test_memory_in_the_log(self):
        """A phone's report shows each heavy step's free memory before it, and the least and the most during it."""
        P = fake.make(ram_total=12 * GB, ram_free=4 * GB)
        P.procs.in_process = True
        P.facts.ram_own = lambda: 300 * MB
        said, real = [], jobsignals.log.say
        jobsignals.log.say = lambda area, *parts: said.append((area, " ".join(map(str, parts))))
        try:
            jobs = Jobs(MemoryRows(), None, P, Settings(parallel=1))

            def step(ctx, song, args):
                P.facts.free = 1 * GB
                time.sleep(1.3)
            jobs.register("transcribe", step, "heavy", memory="whisper")
            jobs.start()
            jobs.submit("s", "transcribe", {"model": "turbo"})
            self.assertTrue(until(lambda: len([1 for a, _ in said if a == "memory"]) == 2, 6))
        finally:
            jobsignals.log.say = real
        first, last = [t for a, t in said if a == "memory"]
        self.assertEqual(first, "transcribe for s with turbo: 4096 MB free, 2755 MB needed, the app holds 300 MB")
        self.assertIn("at least 1024 MB stayed free, the app held up to 300 MB", last)

    def test_a_lighter_speech_model_when_memory_is_short(self):
        """(V, 23 Dec: a Fold refused to write the lyrics down with turbo) small, then base; the refusal comes last."""
        for free, want in ((4, {"model": "turbo"}), (2, {"model": "small", "smaller": True}),
                           (1.2, {"model": "base", "smaller": True}), (0.5, None)):
            P = fake.make(ram_total=12 * GB, ram_free=int(free * GB))
            P.procs.in_process = True
            jobs = Jobs(MemoryRows(), None, P, Settings(parallel=1))
            job = Job("s", "transcribe", "heavy", {"model": "turbo"}, 1, 1)
            jobs.memory["transcribe"] = "whisper"
            real, budget.admit = budget.admit, lambda *a, **k: real(*a, **{**k, "sleep": lambda s: None})
            try:
                refused = jobs._admit(job)
            finally:
                budget.admit = real
            self.assertEqual(refused is None, want is not None, free)
            if want:
                self.assertEqual(job.args, want)

    def test_translator_counts_only_free_memory(self):
        f = fake.FakeFacts(ram_total=12 * GB, ram_free=int(1.9 * GB))
        f.ram_own = lambda: 1 * GB  # its engine is another program: what the app holds doesn't help
        self.assertEqual(budget.admit(f, "translator", sleep=lambda s: None, collect=lambda: None), budget.NO_ROOM_TO_TRANSLATE)
        f.free = int(2.1 * GB)
        self.assertIsNone(budget.admit(f, "translator", sleep=lambda s: None, collect=lambda: None))

    def test_runner_uses_it_on_a_phone_only(self):
        for android, want in ((True, "failed"), (False, "done")):
            P = fake.make(ram_total=4 * GB, ram_free=4 * GB)
            P.procs.in_process = android
            hooks = P.hooks
            jobs = Jobs(MemoryRows(), None, P, Settings(parallel=1))
            ran = []
            jobs.register("separate", lambda ctx, song, args: ran.append(song), "sep", memory="separation")
            jobs.start()
            j = jobs.submit("s", "separate")
            self.assertTrue(until(lambda: jobs.rows.get(j)["state"] in ("done", "failed")))
            row = jobs.rows.get(j)
            self.assertEqual(row["state"], want)
            if android:
                self.assertEqual(row["error"], budget.SEP_OFF)
                self.assertEqual(row["tier"], "small")
                self.assertEqual(ran, [])
            else:
                self.assertEqual(row["tier"], "")
            self.assertTrue(until(lambda: ("idle",) in hooks.calls))
            self.assertEqual(hooks.calls[0][0], "started")


if __name__ == "__main__":
    unittest.main()
