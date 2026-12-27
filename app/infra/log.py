"""One log format (F46): `2026-12-15 14:03:07 area: message`, one line each, to the log (lyricards.pyw sends the
standard output to data/log.txt). Areas name the part of the app: server, phones, backup, library, update, sing…

    from infra import log
    log.say("backup", "restored; the previous library is in", aside)
    log.error("library", "couldn't start over")  # with the traceback of the exception being handled
"""
import sys
import threading
import time
import traceback

_lock = threading.Lock()


def line(area, *parts):
    text = " ".join(str(p) for p in parts).replace("\r", " ")
    text = "\n    ".join(text.splitlines()) or ""
    return f"{time.strftime('%Y-%m-%d %H:%M:%S')} {area}: {text}"


def say(area, *parts):
    with _lock:
        try:
            print(line(area, *parts), file=sys.stdout, flush=True)
        except (OSError, ValueError):  # no console (pythonw) and no log file yet
            pass


def error(area, *parts):
    """A line, then the traceback of the exception being handled (if any)."""
    tb = traceback.format_exc()
    say(area, *parts, *(["\n" + tb.rstrip()] if tb and not tb.startswith("NoneType") else []))


class Steps:
    """What a slow call spent its time on: mark("name") after each step, then done("song") writes one line when the
    whole took longer than `over` seconds. "slow: song by step: lines 0.2s, words 7.9s"."""

    def __init__(self):
        self.t, self.took = time.monotonic(), []

    def mark(self, name):
        now = time.monotonic()
        self.took.append((name, now - self.t))
        self.t = now

    def done(self, what, over=2.0):
        if sum(s for _, s in self.took) > over:
            say("slow", f"{what} by step:", ", ".join(f"{n} {s:.1f}s" for n, s in self.took if s >= 0.05))
