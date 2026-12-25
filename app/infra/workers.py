"""Running a heavy step's own process (F10) and reading what it says: "@@ <fraction> <seconds left> <text>" lines are
progress, "!! <text>" is the error to show, anything else is kept for the log.

    tail = run_worker("transcribe", {...}, ctx=ctx, on_progress=lambda frac, eta, text: ...)

With a job's ctx, a Stop of the job ends the process (and its children) and Cancelled is raised; without one,
on_start(handle) lets the caller keep it where its own Stop finds it (karaoke). silence: seconds without a line after
which the process counts as hung and is ended.
Written for 2.0 (F09 "rewrite"); no engine code.
"""
import threading
import time

from plat import P
from plat.base import Cancelled


class WorkerFailed(Exception):
    """The step's process ended with an error: str() is its own last "!! " line (or its last line)."""
    def __init__(self, message, code=1, tail=None, hung=False):
        super().__init__(message)
        self.code, self.tail, self.hung = code, tail or [], hung


def parse(line):
    """("progress", fraction, eta, text) | ("error", text) | ("text", line)."""
    if line.startswith("@@ "):
        try:
            _, frac, eta, text = (line.split(" ", 3) + [""])[:4]
            return "progress", float(frac), float(eta), text
        except ValueError:
            return "text", line
    if line.startswith("!! "):
        return "error", line[3:]
    return "text", line


def run_worker(kind, args, ctx=None, on_progress=None, on_start=None, silence=None, platform=None):
    """-> the lines it printed that weren't progress. Raises Cancelled (stopped), WorkerFailed (non-zero exit)."""
    procs = (platform or P).procs
    h = procs.start_worker(kind, args, ctx)
    if on_start:
        on_start(h)
    last, hung, done = [time.time()], [], threading.Event()
    if silence:
        def watch():  # no news for `silence` seconds: it's stuck, so it's ended (and the song can try again)
            while not done.wait(2 if silence > 4 else 0.2):
                if time.time() - last[0] > silence:
                    hung.append(True)
                    h.stop()
                    return
        threading.Thread(target=watch, daemon=True).start()
    tail = []
    try:
        for line in h.lines():
            last[0] = time.time()
            if ctx is not None:
                ctx.alive()
            kind_, *rest = parse(line.rstrip())
            if kind_ == "progress":
                if on_progress:
                    on_progress(*rest)
            elif line.strip():
                tail.append(line.rstrip())
        code = h.wait()
    finally:
        done.set()
        if ctx is not None:
            ctx.untrack(h)
    if ctx is not None and ctx.stale():
        raise Cancelled()
    if hung:
        raise WorkerFailed("it stopped responding", code, tail, hung=True)
    if code != 0:
        msg = next((t[3:] for t in reversed(tail) if t.startswith("!! ")), tail[-1] if tail else "unknown error")
        raise WorkerFailed(msg, code, tail)
    return tail
