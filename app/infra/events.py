"""Events to the window: every open window gets each event as JSON over /events (server-sent events)."""
import json
import queue
import threading


class Events:
    def __init__(self):
        self.subs, self.lock = [], threading.Lock()

    def subscribe(self):
        q = queue.Queue()
        with self.lock:
            self.subs.append(q)
        return q

    def unsubscribe(self, q):
        with self.lock:
            if q in self.subs:
                self.subs.remove(q)

    def emit(self, kind, **data):
        msg = json.dumps({"type": kind, **data}, ensure_ascii=False)
        with self.lock:
            for q in self.subs:
                q.put(msg)
