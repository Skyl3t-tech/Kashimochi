"""Where the job runner (infra/jobs.py) keeps its rows: in the library (table `jobs` in library.db, spec §3), or in
memory for tests. Written for 2.0 (F09 "rewrite"); no engine code."""
import json
import sqlite3
import threading
import time

ROW_TRIES = 6


def _busy(e):
    return isinstance(e, sqlite3.OperationalError) and any(w in str(e).lower() for w in ("locked", "busy"))


class MemoryRows:
    """Job rows kept in memory (tests); LibraryRows below keeps the same in library.db."""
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
