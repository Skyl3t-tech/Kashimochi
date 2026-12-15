"""The job runner (F09): every heavy or network step of a song runs here, so a Stop really stops, no song stays
"working" for ever, and a result from an older run never lands.

    jobs = Jobs(rows, events, platform, settings)
    jobs.register("transcribe", fn, "heavy", on_fail=api._fail)     # fn(ctx, song, args)
    jobs.submit(song, "transcribe", {"model": "turbo"})
    jobs.stop(song)

The rules (design-r2-platform §3):
- One lock. One Condition guards the queue, the slots and the run numbers. No step code and no row write runs while it
  is held.
- Slots per resource: heavy (desktop: the "parallel" setting, 1-3; Android: 1), sep (1; on Android it also takes the
  heavy slot), net 1, light 2. A song never has two of its jobs running at once; jobs start in the order they came.
- Run numbers: a counter per song, raised by every submit and every stop. A job keeps the number it got; once a Stop
  came after it, it is stale: ctx.check() raises Cancelled, its progress is not shown, its final write is dropped and
  the temporary files it named are deleted.
- Submitting a step already running for that song doesn't start a second one beside it: the running one is run once
  more when it ends (re-timed while timing: timed again). A step already waiting isn't queued twice.
- Stop: the run number goes up, waiting jobs of the song are dropped, running ones are marked "stopped" at once; then
  their tool processes are ended (desktop: the whole tree). The slot is free only when the step has really ended.
- Every end of a job goes through one `finally` that writes a final state: done, failed or stopped.

Written for 2.0 (F09 "rewrite"); no engine code.
"""
import json
import sqlite3
import threading
import time

from infra import fs, log
from plat.base import Cancelled

HUNG = "This step stopped responding. Try again; if it happens again, restart the app."
STATES = ("queued", "running", "done", "failed", "stopped")
RESOURCES = ("heavy", "sep", "net", "light")
MAX_TRIES = 2  # a job the app closed (or crashed) under this many times fails instead of starting again (no crash loop)
TRIED_OUT = ("The app closed twice while working on this, so it won't try again by itself. Press Try again to start "
             "over; if it happens again, pick a smaller model in Settings › Transcription.")
BUSY_REQUEUES, BUSY_DELAY = 3, 10.0  # a step that found the library busy: queued again 10 s later, at most 3 times
BUSY_FAILED = "The library was busy (another program had it open). Close it, then press Try again."
ROW_TRIES = 6


class MemoryRows:
    """Job rows kept in memory (tests; and the shape the library table follows: infra/jobs_db.py)."""
    def __init__(self):
        self.rows, self.next, self.lock = {}, 1, threading.Lock()

    def add(self, **fields):
        with self.lock:
            jid, self.next = self.next, self.next + 1
            self.rows[jid] = {"id": jid, **fields}
            return jid

    def set(self, jid, **fields):
        with self.lock:
            if jid in self.rows:
                self.rows[jid].update(fields)

    def get(self, jid):
        with self.lock:
            r = self.rows.get(jid)
            return dict(r) if r else None

    def unfinished(self):
        with self.lock:
            return [dict(r) for r in sorted(self.rows.values(), key=lambda r: r["id"]) if r["state"] in ("queued", "running")]


def _busy(e):
    return isinstance(e, sqlite3.OperationalError) and any(w in str(e).lower() for w in ("locked", "busy"))


class LibraryRows:
    """Job rows in the library (table `jobs` in library.db; spec §3). Each write is tried again when the library is
    busy (ROW_TRIES times, a little later each time), then given up with a log line: a row write never stops a job."""
    SCHEMA = ("CREATE TABLE IF NOT EXISTS jobs(id INTEGER PRIMARY KEY, song TEXT, step TEXT, resource TEXT, state TEXT, "
              "attempt INTEGER DEFAULT 0, run INTEGER DEFAULT 0, tier TEXT, progress REAL DEFAULT 0, eta_s REAL DEFAULT -1, "
              "error TEXT, pid INTEGER DEFAULT 0, args TEXT, created REAL, updated REAL)")
    COLS = ("song", "step", "resource", "state", "attempt", "run", "tier", "progress", "eta_s", "error", "pid", "args",
            "created")

    def __init__(self, store, sleep=time.sleep):
        self.store, self.sleep = store, sleep
        self._try(lambda: self.store.x(self.SCHEMA))
        # finished jobs older than a week are only history
        self._try(lambda: self.store.x("DELETE FROM jobs WHERE state IN ('done', 'failed', 'stopped') AND updated < ?",
                                       (time.time() - 7 * 86400,)), quiet=True)

    def _try(self, fn, quiet=False):
        for n in range(ROW_TRIES + 1):
            try:
                return fn()
            except sqlite3.OperationalError as e:
                if not _busy(e) or n == ROW_TRIES:
                    if quiet:
                        return None
                    raise
                self.sleep(0.05 * 2 ** n)

    def add(self, **fields):
        fields = {k: (json.dumps(v, ensure_ascii=False) if k == "args" else v) for k, v in fields.items() if k in self.COLS}
        cols = list(fields)
        return self._try(lambda: self.store.x(
            f"INSERT INTO jobs({', '.join(cols)}, updated) VALUES({', '.join('?' * len(cols))}, ?)",
            (*fields.values(), time.time())))

    def set(self, jid, **fields):
        fields = {k: v for k, v in fields.items() if k in self.COLS}
        if fields:
            self._try(lambda: self.store.x(f"UPDATE jobs SET {', '.join(f'{k} = ?' for k in fields)}, updated = ? WHERE id = ?",
                                           (*fields.values(), time.time(), jid)))

    def get(self, jid):
        r = self._try(lambda: self.store.one("SELECT * FROM jobs WHERE id = ?", (jid,)))
        return self._row(r) if r else None

    def unfinished(self):
        return [self._row(r) for r in self._try(lambda: self.store.q(
            "SELECT * FROM jobs WHERE state IN ('queued', 'running') ORDER BY id"))]

    @staticmethod
    def _row(r):
        r = dict(r)
        try:
            r["args"] = json.loads(r.get("args") or "{}")
        except ValueError:
            r["args"] = {}
        return r


class Job:
    __slots__ = ("id", "song", "step", "resource", "args", "state", "attempt", "run", "tier", "progress", "eta_s", "error",
                 "handles", "temps", "again", "seq", "not_before", "beat", "hung", "ended", "thread", "requeues")

    def __init__(self, song, step, resource, args, run, seq, attempt=0):
        self.id, self.song, self.step, self.resource, self.args = None, song, step, resource, dict(args or {})
        self.state, self.attempt, self.run, self.tier = "queued", attempt, run, ""
        self.progress, self.eta_s, self.error = 0.0, -1, ""
        self.handles, self.temps, self.again, self.seq = [], [], None, seq
        self.not_before, self.beat, self.hung, self.ended, self.thread, self.requeues = 0.0, time.time(), False, False, None, 0

    def public(self):
        return {"id": self.id, "song": self.song, "step": self.step, "state": self.state, "progress": round(self.progress, 4),
                "eta_s": self.eta_s, "tier": self.tier, "run": self.run}


class JobContext:
    """What a step gets: report progress, ask whether to go on, hand over what it started so a Stop reaches it."""
    def __init__(self, jobs, job):
        self._jobs, self.job = jobs, job

    @property
    def song(self):
        return self.job.song

    def stale(self):
        return self._jobs._stale(self.job)

    def check(self):
        """Raises Cancelled when the job was stopped (or a newer run took its place)."""
        if self._jobs._stale(self.job) or self.job.hung:
            raise Cancelled()

    def progress(self, fraction, text="", eta_s=-1):
        self.job.beat = time.time()
        if self._jobs._stale(self.job):
            return
        self.job.progress, self.job.eta_s = max(0.0, min(1.0, float(fraction))), eta_s if eta_s is not None else -1
        self._jobs._progress(self.job, text)

    def alive(self):
        """The step is still working (for the silence watchdog), without new progress to show."""
        self.job.beat = time.time()

    def track(self, handle):
        """A process or worker this step started: a Stop ends it. Stopped at once if the Stop came already."""
        with self._jobs.cond:
            self.job.handles.append(handle)
            late = self._jobs._stale(self.job) or self.job.hung
        if late:
            _stop(handle)
        return handle

    def untrack(self, handle):
        with self._jobs.cond:
            if handle in self.job.handles:
                self.job.handles.remove(handle)

    def temp(self, path):
        """A file this step writes and that must go if its result is thrown away (stale, stopped or failed)."""
        self.job.temps.append(path)
        return path

    def rename(self, new_song):
        """The song got its real id while this step ran (a link's "pending-…" id): the job follows it, so a Stop on the
        new id reaches it."""
        self._jobs._rename(self.job, new_song)

    def slot(self, resource):
        """A slot of another resource for part of this step (the voice separation inside a transcription):
        `with ctx.slot("sep"): ...`. Waits for it; a Stop while waiting raises Cancelled."""
        return _Slot(self._jobs, self, resource)


class _Slot:
    def __init__(self, jobs, ctx, resource):
        self.jobs, self.ctx, self.resource = jobs, ctx, resource

    def __enter__(self):
        j = self.jobs
        with j.cond:
            while j.used[self.resource] >= j.limit(self.resource):
                if j._stale(self.ctx.job) or j.closing:
                    raise Cancelled()
                j.cond.wait(0.5)
            j.used[self.resource] += 1
        return self

    def waiting(self):
        j = self.jobs
        with j.cond:
            return j.used[self.resource] >= j.limit(self.resource)

    def __exit__(self, *exc):
        with self.jobs.cond:
            self.jobs.used[self.resource] -= 1
            self.jobs.cond.notify_all()
        return False


def _stop(handle):
    try:
        (getattr(handle, "stop", None) or handle.kill)()
    except Exception:
        log.error("jobs", "couldn't stop a step's process")


class Jobs:
    def __init__(self, rows, events, platform, settings, on_change=None):
        self.rows, self.events, self.P, self.settings = rows or MemoryRows(), events, platform, settings
        self.on_change = on_change  # called (outside the lock) after the queue changed: the Api tells songs their place
        self.cond = threading.Condition()
        self.steps = {}  # step -> (fn, resource, on_fail, silence)
        self.queue, self.running = [], {}  # waiting Jobs in order; job id -> running Job
        self.used = {r: 0 for r in RESOURCES}
        self.runs, self.floor = {}, {}  # song -> run counter; song -> lowest run number still current
        self.seq, self.closing, self.started = 0, False, False
        self.busy_delay = BUSY_DELAY
        self.android = bool(getattr(platform.procs, "in_process", False)) if platform else False

    # ------------------------------------------------------------------ set-up
    def register(self, step, fn, resource, on_fail=None, silence=None):
        """fn(ctx, song, args) does the step. on_fail(song, message) is told about a failure (not a Stop).
        silence: seconds without progress or ctx.alive() after which the job counts as hung and is failed."""
        assert resource in RESOURCES, resource
        self.steps[step] = (fn, resource, on_fail, silence)

    def start(self):
        if not self.started:
            self.started = True
            threading.Thread(target=self._dispatch, name="jobs", daemon=True).start()
            threading.Thread(target=self._watchdog, name="jobs-watchdog", daemon=True).start()

    # ------------------------------------------------------------------ slots
    def limit(self, resource):
        if resource == "heavy":
            if self.android:
                return 1
            try:
                return max(1, min(3, int(self.settings.get("parallel") or 1)))
            except (TypeError, ValueError):
                return 1
        return {"sep": 1, "net": 1, "light": 2}[resource]

    def _needs(self, resource):
        """The slots a job of this resource takes: on Android a separation also takes the one heavy slot."""
        return ("sep", "heavy") if resource == "sep" and self.android else (resource,)

    def _free(self, job):
        return all(self.used[r] < self.limit(r) for r in self._needs(job.resource))

    # ------------------------------------------------------------------ the public calls
    def submit(self, song, step, args=None, attempt=0):
        """Queues a step for a song; returns the job id (the running one's, when it will run once more)."""
        if step not in self.steps:
            raise KeyError(step)
        fn, resource, _, _ = self.steps[step]
        with self.cond:
            self.runs[song] = self.runs.get(song, 0) + 1
            for j in self.queue:
                if j.song == song and j.step == step:  # already waiting: it keeps its place (and its options)
                    return j.id
            for j in self.running.values():
                if j.song == song and j.step == step and not self._stale(j):
                    j.again = dict(args or j.args)
                    return j.id
            self.seq += 1
            job = Job(song, step, resource, args, self.runs[song], self.seq, attempt)
        job.id = self._write_new(job)
        with self.cond:
            self.queue.append(job)
            self.cond.notify_all()
        self._changed()
        return job.id

    def stop(self, song):
        """Stop pressed: nothing more of this song's work runs, and what runs is ended now."""
        with self.cond:
            self.runs[song] = self.runs.get(song, 0) + 1
            self.floor[song] = self.runs[song]
            dropped = [j for j in self.queue if j.song == song]
            self.queue = [j for j in self.queue if j.song != song]
            hit = [j for j in self.running.values() if j.song == song]
            handles = []
            for j in dropped + hit:
                j.state, j.again = "stopped", None
                handles += j.handles
            self.cond.notify_all()
        for j in dropped + hit:
            self._write(j, state="stopped", error="")
            self._emit(j)
        for h in handles:
            _stop(h)
        self._changed()
        return len(dropped) + len(hit)

    def resume(self, kill=None):
        """Once, at start, before start(): the jobs the last run left. A "running" one was cut off (the app crashed or
        was killed): its tool process is ended if it outlived the app (kill(pid)), and it is queued again with one
        more attempt, unless it has had MAX_TRIES already: then it fails with a plain message. "queued" ones keep
        their place. Returns the songs whose work was queued again."""
        back, failed = [], []
        for r in self.rows.unfinished():
            step = r.get("step")
            if step not in self.steps:
                self._write_id(r["id"], state="failed", error="This kind of step isn't known anymore.")
                continue
            attempt = int(r.get("attempt") or 0)
            if r["state"] == "running":
                if r.get("pid") and kill:
                    try:
                        kill(int(r["pid"]))
                    except Exception:
                        log.error("jobs", "couldn't end a step left from the last run")
                attempt += 1
                if attempt >= MAX_TRIES:
                    self._write_id(r["id"], state="failed", error=TRIED_OUT, attempt=attempt, pid=0)
                    failed.append((r["song"], step))
                    continue
            with self.cond:
                if any(j.song == r["song"] and j.step == step for j in self.queue):
                    dup = True
                else:
                    dup = False
                    self.runs[r["song"]] = self.runs.get(r["song"], 0) + 1
                    self.seq += 1
                    job = Job(r["song"], step, self.steps[step][1], r.get("args"), self.runs[r["song"]], self.seq, attempt)
                    job.id = r["id"]
                    self.queue.append(job)
            if dup:
                self._write_id(r["id"], state="stopped", error="")
                continue
            self._write_id(r["id"], state="queued", attempt=attempt, run=job.run, pid=0)
            back.append(r["song"])
        for song, step in failed:
            on_fail = self.steps[step][2]
            if on_fail:
                try:
                    on_fail(song, TRIED_OUT)
                except Exception:
                    log.error("jobs", "on_fail")
        with self.cond:
            self.cond.notify_all()
        self._changed()
        return back

    def position(self, song):
        """0 = running (or next to start), n = n jobs of the same resource before it; None = not queued."""
        with self.cond:
            if any(j.song == song for j in self.running.values()):
                return 0
            for j in self.queue:
                if j.song == song:
                    same = [x for x in self.queue if x.resource == j.resource]
                    return same.index(j) + sum(1 for x in self.running.values() if x.resource == j.resource)
        return None

    def busy(self, song, steps=None):
        """True when a job of this song (of one of these steps) is waiting or running."""
        with self.cond:
            return any(j.song == song and (steps is None or j.step in steps)
                       for j in list(self.queue) + list(self.running.values()) if j.state in ("queued", "running"))

    def snapshot(self):
        """(waiting, running) as lists of (song, step, resource), in order: for the Api's "N songs ahead" texts."""
        with self.cond:
            return ([(j.song, j.step, j.resource) for j in self.queue],
                    [(j.song, j.step, j.resource) for j in sorted(self.running.values(), key=lambda j: j.seq)])

    def shutdown(self, wait=3.0):
        """The app is closing: nothing new starts; running steps are ended and go back to "queued", so they carry on
        at the next start (resume) without counting as a failed attempt."""
        with self.cond:
            self.closing = True
            running = list(self.running.values())
            handles = [h for j in running for h in j.handles]
            self.cond.notify_all()
        for h in handles:
            _stop(h)
        for j in running:
            self._write(j, state="queued", pid=0)
        end = time.time() + wait
        for j in running:
            if j.thread is not None:
                j.thread.join(max(0.0, end - time.time()))

    # ------------------------------------------------------------------ inside
    def _stale(self, job):
        return job.run < self.floor.get(job.song, 0) or job.state == "stopped"

    def _rename(self, job, new):
        with self.cond:
            old = job.song
            if new == old:
                return
            self.runs[new] = max(self.runs.get(new, 0), self.runs.get(old, 0))
            if old in self.floor:
                self.floor[new] = max(self.floor.get(new, 0), self.floor[old])
            job.song = new
        self._write(job, song=new)

    def _dispatch(self):
        while True:
            with self.cond:
                job = None
                while job is None:
                    if self.closing:
                        return
                    job, wake = self._next()
                    if job is None:
                        self.cond.wait(wake)
                self.queue.remove(job)
                for r in self._needs(job.resource):
                    self.used[r] += 1
                job.state, job.beat = "running", time.time()
                self.running[job.id] = job
                job.thread = threading.Thread(target=self._run, args=(job,), name=f"job-{job.step}", daemon=True)
            job.thread.start()

    def _next(self):
        """The first waiting job that may start now (called with the lock held) -> (job or None, seconds to wait)."""
        now, busy, wake = time.time(), {j.song for j in self.running.values()}, 2.0
        for j in self.queue:
            if j.not_before > now:
                wake = min(wake, j.not_before - now)
                continue
            if j.song in busy or not self._free(j):
                continue
            return j, 0
        return None, max(0.05, wake)

    def _run(self, job):
        fn, _, on_fail, _ = self.steps[job.step]
        ctx = JobContext(self, job)
        final, message = "done", ""
        self._write(job, state="running", attempt=job.attempt)
        self._emit(job)
        try:
            ctx.check()
            fn(ctx, job.song, job.args)
            if job.hung:
                raise Cancelled()
        except Cancelled:
            final = "failed" if job.hung and not self._stale(job) else "stopped"
            message = HUNG if final == "failed" else ""
        except Exception as e:
            final, message = "failed", HUNG if job.hung else _message(e)
            if _busy(e) and not job.hung:
                final, message = ("busy", "") if job.requeues < BUSY_REQUEUES else ("failed", BUSY_FAILED)
                log.say("jobs", f"{job.step} for {job.song}: the library was busy" +
                        (f"; again in {self.busy_delay:.0f} s" if final == "busy" else "; given up"))
            elif not self._stale(job) and not self.closing and not job.hung:
                log.error("jobs", f"{job.step} failed for {job.song}")
        finally:
            self._finish(job, ctx, final, message, on_fail)

    def _finish(self, job, ctx, final, message, on_fail):
        """The one way out of every job: slots freed, a final state written (unless the job is stale: then its state
        was already written by stop() and its temporary files go), the next run queued if one was asked for."""
        for h in list(job.handles):
            if getattr(h, "alive", lambda: False)():
                _stop(h)  # nothing a step started outlives it
        with self.cond:
            self.running.pop(job.id, None)
            for r in self._needs(job.resource):
                self.used[r] -= 1
            stale, closing, again = self._stale(job), self.closing, job.again
            requeue = final == "busy" and not stale and not closing
            if requeue:  # the same job waits BUSY_DELAY seconds, then starts again
                job.state, job.requeues, job.not_before, job.again = "queued", job.requeues + 1, time.time() + self.busy_delay, again
                job.handles, job.hung, job.beat = [], False, time.time()
                self.queue.append(job)
            else:
                job.again, job.ended = None, True
                if not stale and not closing:
                    job.state, job.error = final, message
            self.cond.notify_all()
        if stale or final != "done":
            for f in job.temps:
                fs.delete(f)
            job.temps = []
        if requeue:
            self._write(job, state="queued", pid=0)
            self._emit(job)
            self._changed()
            return
        if closing:
            pass  # shutdown() put the row back to "queued": it carries on at the next start
        elif not stale:
            self._write(job, state=final, error=message, progress=1.0 if final == "done" else job.progress, pid=0)
            self._emit(job)
            if final == "failed" and on_fail:
                try:
                    on_fail(job.song, message)
                except Exception:
                    log.error("jobs", "on_fail")
        if again is not None and not stale and not closing:
            self.submit(job.song, job.step, again)
        self._changed()

    def _watchdog(self):
        while not self.closing:
            time.sleep(1.0)
            now = time.time()
            with self.cond:
                hung = []
                for j in self.running.values():
                    silence = self.steps[j.step][3]
                    if silence and not j.hung and now - j.beat > silence:
                        j.hung = True
                        hung.append(j)
                handles = [h for j in hung for h in j.handles]
            for j in hung:
                log.say("jobs", f"{j.step} for {j.song} sent no news for {self.steps[j.step][3]} s: stopped")
            for h in handles:
                _stop(h)

    # ------------------------------------------------------------------ rows, events
    def _write_new(self, job):
        try:
            return self._add(job)
        except Exception:  # the library stayed busy: the job still runs, its row is only memory
            log.error("jobs", "couldn't write a new job")
            return -job.seq

    def _add(self, job):
        return self.rows.add(song=job.song, step=job.step, resource=job.resource, state="queued", attempt=job.attempt,
                             run=job.run, tier=job.tier, progress=0.0, eta_s=-1, error="", pid=0, args=job.args,
                             created=time.time())

    def _write(self, job, **fields):
        self._write_id(job.id, **fields)

    def _write_id(self, jid, **fields):
        try:
            self.rows.set(jid, **fields)
        except Exception:
            log.error("jobs", "couldn't write a job's state")

    def _emit(self, job):
        pass  # the "job" event (step 8)

    def _progress(self, job, text):
        pass  # the "job" event (step 8)

    def _changed(self):
        if self.on_change:
            try:
                self.on_change()
            except Exception:
                log.error("jobs", "on_change")


def _message(e):
    """A step's error for the person: a UserError's or MediaError's own words, else plain words (infra/plain.py)."""
    from infra.errors import UserError
    from infra.plain import plain
    try:
        import media
        known = (UserError, media.MediaError)
    except Exception:
        known = (UserError,)
    if isinstance(e, known):
        return str(e)
    return plain(e)
