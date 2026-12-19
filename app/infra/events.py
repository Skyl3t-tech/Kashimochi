"""Events to the window: every open window gets each event as JSON over /events (server-sent events).

Catching up (F30): each event has a number, and the last KEEP are kept. A window reconnecting with ?since=<the last
number it got> is sent what it missed; when that is more than was kept (or the app started again), it gets "missed"
instead (it draws its page again). A window that stops reading (its queue past QUEUE_MAX) is let go: its connection
ends and it reconnects with since=. subscribe() without since (tests, the app's own listeners) gets the messages only.

Provenance: tobi-engine 0.72.0, tobi_engine/infra/events.py lines 1–60, written by V; published under this repo's GPL-3.0 on 2026-12-19 (F30 "publish")
Adapted: this app's event key stays "type" (the window's listeners use it); listen() is the numbered queue the
window's /events uses, subscribe() the plain one 1.10 had.
"""
import collections
import json
import queue
import threading

KEEP = 500
QUEUE_MAX = 2000
MISSED = json.dumps({"type": "missed"})


class Events:
    def __init__(self):
        self.subs, self.lock = [], threading.Lock()
        self.n = 0
        self.kept = collections.deque(maxlen=KEEP)  # (number, message)

    def subscribe(self):
        """A queue of messages (JSON text), as 1.10 had."""
        q = queue.Queue()
        q.numbered = False
        with self.lock:
            self.subs.append(q)
        return q

    def listen(self, since=None):
        """A queue of (number, message) for one window; since: the last number it got before (it's sent what came
        after, or (number, None) meaning "missed" when that's no longer kept)."""
        q = queue.Queue(maxsize=QUEUE_MAX)
        q.numbered, q.overflowed = True, False
        with self.lock:
            if since is not None and since != self.n:  # (more than this run sent: the app started again)
                if 0 <= since < self.n and since >= self.n - len(self.kept):
                    for k, msg in self.kept:
                        if k > since:
                            q.put_nowait((k, msg))
                else:
                    q.put_nowait((self.n, None))
            self.subs.append(q)
        return q

    def unsubscribe(self, q):
        with self.lock:
            if q in self.subs:
                self.subs.remove(q)

    def emit(self, kind, **data):
        msg = json.dumps({"type": kind, **data}, ensure_ascii=False, default=str)  # (never raises in the sender)
        with self.lock:
            self.n += 1
            self.kept.append((self.n, msg))
            for q in list(self.subs):
                if not q.numbered:
                    q.put(msg)
                    continue
                try:
                    q.put_nowait((self.n, msg))
                except queue.Full:  # a window that stopped reading: let go (it catches up when it reconnects)
                    self.subs.remove(q)
                    q.overflowed = True
