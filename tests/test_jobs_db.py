"""Jobs kept in the library (table `jobs`): a job cut off by a crash goes back in the queue at the next start, a job cut
off twice fails with a plain message instead of starting again, and a busy library is waited for (store calls) or the
step is queued again a little later (bounded)."""
import os
import sqlite3
import tempfile
import threading
import time
import unittest
from pathlib import Path

import kmtest

assert kmtest.ROOT

from infra import jobs as J  # noqa: E402
from plat import fake  # noqa: E402
from store import Store  # noqa: E402

from test_jobs import Settings, until  # noqa: E402


def library():
    return Store(Path(tempfile.mkdtemp(prefix="km-jobs-")) / "library.db")


class RestartTest(unittest.TestCase):
    def make(self, store, steps=("transcribe",)):
        jobs = J.Jobs(J.LibraryRows(store), None, fake.make(), Settings(parallel=1))
        ran, failed = [], []
        for st in steps:
            jobs.register(st, lambda ctx, song, args: ran.append((song, ctx.job.attempt, args)), "heavy",
                          on_fail=lambda song, msg: failed.append((song, msg)))
        return jobs, ran, failed

    def crash(self, store, song="s1", args=None, attempt=0, state="running", pid=0):
        """What a crash leaves: a row still "running" (or "queued")."""
        rows = J.LibraryRows(store)
        return rows.add(song=song, step="transcribe", resource="heavy", state=state, attempt=attempt, run=1, tier="",
                        progress=0.4, eta_s=30, error="", pid=pid, args=args or {"model": "small"}, created=time.time())

    def test_running_goes_back_to_queued_on_restart(self):
        store = library()
        jid = self.crash(store, args={"model": "small"})
        jobs, ran, failed = self.make(store)
        self.assertEqual(jobs.resume(), ["s1"])
        row = J.LibraryRows(store).get(jid)
        self.assertEqual((row["state"], row["attempt"]), ("queued", 1))
        jobs.start()
        self.assertTrue(until(lambda: J.LibraryRows(store).get(jid)["state"] == "done"))
        self.assertEqual(ran, [("s1", 1, {"model": "small"})])  # same job, same options, one more attempt
        self.assertEqual(failed, [])

    def test_queued_keeps_its_place_without_an_attempt(self):
        store = library()
        a = self.crash(store, song="a", state="queued")
        b = self.crash(store, song="b", state="queued")
        jobs, ran, _ = self.make(store)
        self.assertEqual(jobs.resume(), ["a", "b"])
        jobs.start()
        self.assertTrue(until(lambda: len(ran) == 2))
        self.assertEqual([(s, n) for s, n, _ in ran], [("a", 0), ("b", 0)])
        self.assertEqual(J.LibraryRows(store).get(a)["state"], "done")
        self.assertEqual(J.LibraryRows(store).get(b)["state"], "done")

    def test_third_attempt_fails_with_plain_message(self):
        store = library()
        jid = self.crash(store, attempt=1)  # cut off once already, then cut off again
        jobs, ran, failed = self.make(store)
        self.assertEqual(jobs.resume(), [])
        row = J.LibraryRows(store).get(jid)
        self.assertEqual(row["state"], "failed")
        self.assertEqual(row["error"], J.TRIED_OUT)
        self.assertEqual(failed, [("s1", J.TRIED_OUT)])
        jobs.start()
        time.sleep(0.2)
        self.assertEqual(ran, [])

    def test_crash_twice_in_a_row(self):
        """Start, crash, start, crash, start: the second start runs it again, the third doesn't."""
        store = library()
        jid = self.crash(store)
        jobs, _, _ = self.make(store)
        jobs.resume()  # start 2: attempt 1, queued; then it "crashes" again while running
        J.LibraryRows(store).set(jid, state="running")
        jobs3, ran3, failed3 = self.make(store)
        jobs3.resume()
        self.assertEqual(J.LibraryRows(store).get(jid)["state"], "failed")
        self.assertEqual(len(failed3), 1)

    def test_orphan_process_is_ended_by_its_pid(self):
        store = library()
        self.crash(store, pid=424242)
        jobs, _, _ = self.make(store)
        killed = []
        jobs.resume(kill=killed.append)
        self.assertEqual(killed, [424242])

    def test_clean_quit_does_not_count_as_an_attempt(self):
        store = library()
        jobs, _, _ = self.make(store, steps=())
        go = threading.Event()
        jobs.register("transcribe", lambda ctx, song, args: go.wait(5), "heavy")
        jobs.start()
        jid = jobs.submit("s", "transcribe")
        self.assertTrue(until(lambda: J.LibraryRows(store).get(jid)["state"] == "running"))
        jobs.shutdown(wait=0.2)
        go.set()
        self.assertEqual(J.LibraryRows(store).get(jid)["state"], "queued")
        again, ran, _ = self.make(store)
        again.resume()
        again.start()
        self.assertTrue(until(lambda: ran))
        self.assertEqual(ran[0][1], 0)


class Flaky:
    """A store whose next n calls say "database is locked"."""
    def __init__(self, store, n):
        self.store, self.n, self.calls = store, n, 0

    def __getattr__(self, name):
        real = getattr(self.store, name)
        if name not in ("x", "q", "one"):
            return real

        def call(*a, **kw):
            self.calls += 1
            if self.n > 0:
                self.n -= 1
                raise sqlite3.OperationalError("database is locked")
            return real(*a, **kw)
        return call


class BusyTest(unittest.TestCase):
    def test_row_writes_are_retried(self):
        flaky = Flaky(library(), 0)
        rows = J.LibraryRows(flaky, sleep=lambda s: None)
        flaky.n = 4
        jid = rows.add(song="s", step="t", resource="heavy", state="queued", attempt=0, run=1, args={})
        self.assertEqual(rows.get(jid)["state"], "queued")

    def test_row_retries_are_bounded(self):
        flaky = Flaky(library(), 0)
        rows = J.LibraryRows(flaky, sleep=lambda s: None)
        flaky.n = 100
        flaky.calls = 0
        with self.assertRaises(sqlite3.OperationalError):
            rows.set(1, state="done")
        self.assertEqual(flaky.calls, J.ROW_TRIES + 1)

    def test_store_waits_for_a_busy_library(self):
        """A real second connection holds the write lock for a moment: the app's write waits and succeeds."""
        store = library()
        store.db.execute("PRAGMA busy_timeout = 50")  # SQLite's own wait shortened so the retry is what's tested
        other = sqlite3.connect(store.path, timeout=0.1, check_same_thread=False)
        other.execute("BEGIN IMMEDIATE")
        other.execute("INSERT INTO playlists(name) VALUES('other program')")
        threading.Timer(0.6, other.commit).start()
        store.x("INSERT INTO playlists(name) VALUES('app')")
        names = sorted(r["name"] for r in store.q("SELECT name FROM playlists"))
        self.assertEqual(names, ["app", "other program"])

    def test_store_retries_are_bounded(self):
        import store as S
        st = library()
        st.db.execute("PRAGMA busy_timeout = 10")
        other = sqlite3.connect(st.path, timeout=0.1)
        other.execute("BEGIN IMMEDIATE")
        t = time.time()
        with self.assertRaises(sqlite3.OperationalError):
            st.x("INSERT INTO playlists(name) VALUES('app')")
        self.assertLess(time.time() - t, 0.05 * 2 ** (S.BUSY_TRIES + 1) + 2)
        other.rollback()

    def test_step_finding_the_library_busy_is_queued_again_then_fails(self):
        store = library()
        jobs = J.Jobs(J.LibraryRows(store), None, fake.make(), Settings(parallel=1))
        jobs.busy_delay = 0.05
        tries, failed = [], []

        def step(ctx, song, args):
            tries.append(time.time())
            if len(tries) <= args["busy_times"]:
                raise sqlite3.OperationalError("database is locked")
        jobs.register("t", step, "heavy", on_fail=lambda song, msg: failed.append(msg))
        jobs.start()
        ok = jobs.submit("ok", "t", {"busy_times": 2})
        self.assertTrue(until(lambda: J.LibraryRows(store).get(ok)["state"] == "done"))
        self.assertEqual(len(tries), 3)
        tries.clear()
        bad = jobs.submit("bad", "t", {"busy_times": 99})
        self.assertTrue(until(lambda: J.LibraryRows(store).get(bad)["state"] == "failed"))
        self.assertEqual(len(tries), 1 + J.BUSY_REQUEUES)
        self.assertEqual(failed, [J.BUSY_FAILED])
        self.assertEqual(J.LibraryRows(store).get(bad)["error"], J.BUSY_FAILED)


class Swap(unittest.TestCase):
    """Store.swap: another library takes the place of the open one (computer -> phone, V, 22 Dec)."""

    def test_swapped_and_put_back_when_the_new_one_cant_be_opened(self):
        d = Path(tempfile.mkdtemp(prefix="km-swap-"))
        a, b = Store(d / "library.db"), Store(d / "new.db")
        a.save_song("old", title="Old", kind="song", status="ready")
        b.save_song("new", title="New", kind="song", status="ready")
        b.db.close()

        def change(undo=False):
            if undo:
                os.replace(d / "aside.db", d / "library.db")
            else:
                os.replace(d / "library.db", d / "aside.db")
                os.replace(d / "new.db", d / "library.db")
        a.swap(change)
        self.assertEqual([r["id"] for r in a.q("SELECT id FROM songs")], ["new"])
        self.assertIsNone(a.save_song("old", position=3), "a late write for a song that isn't there is dropped")
        (d / "new.db").write_bytes(b"not a library" * 1000)
        with self.assertRaises(Exception):
            a.swap(change)
        self.assertEqual([r["id"] for r in a.q("SELECT id FROM songs")], ["new"])
        a.save_song("new", title="Still written to")
        a.db.close()


if __name__ == "__main__":
    unittest.main()
