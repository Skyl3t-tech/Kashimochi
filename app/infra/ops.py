"""Operations that must not stay half-done (App Framework §3.5): deleting a song or a deck, starting a song over.

    ops.register("library.delete_song", self._delete_song)   # the handler must be safe to run twice
    ops.run("library.delete_song", id="abc")

    token = ops.begin("decks.delete", id=5)   # work that ends in a background thread
    ...                                       # when it's done: ops.end(token)

run() writes the intent to data/ops/ first and removes it once the handler has finished. If the app stops midway (a
crash, the PC turned off), resume() runs the same handler again at the next start and finishes the job.
"""
import json
import os
import traceback
import uuid
from pathlib import Path

from . import fs

_dir = None
_handlers = {}


def init(data_dir):
    global _dir
    _dir = Path(data_dir) / "ops"
    _dir.mkdir(parents=True, exist_ok=True)


def register(name, fn):
    _handlers[name] = fn


def run(name, **args):
    """Runs the handler now. Its intent stays on disk until it has finished (also when it raised)."""
    rec = None
    if _dir:
        rec = _dir / f"{uuid.uuid4().hex[:8]}.json"
        fs.atomic_write_json(rec, {"name": name, "args": args})
    result = _handlers[name](**args)
    if rec:
        fs.delete(rec, queue=False)
    return result


def begin(name, **args):
    """For work that ends later (in a background thread): writes the intent now; end(token) once it's done."""
    if not _dir:
        return None
    rec = _dir / f"{uuid.uuid4().hex[:8]}.json"
    fs.atomic_write_json(rec, {"name": name, "args": args})
    return rec


def end(token):
    if token:
        fs.delete(token, queue=False)


def resume():
    """At start-up, once every handler is registered: finishes the operations a stop interrupted."""
    if not _dir:
        return
    for rec in sorted(_dir.glob("*.json"), key=os.path.getmtime):
        op = None
        try:
            op = json.loads(rec.read_text(encoding="utf-8"))
            print("finishing an interrupted operation:", op["name"], op["args"])
            _handlers[op["name"]](**op["args"])
            fs.delete(rec, queue=False)
        except Exception:
            traceback.print_exc()
            op = op or {}
            op["tries"] = op.get("tries", 0) + 1
            if op["tries"] >= 3:  # kept for a problem report, not tried at every start forever
                (_dir / "failed").mkdir(exist_ok=True)
                fs.move(rec, _dir / "failed" / rec.name)
                print("gave up on", rec.name, "(in data/ops/failed)")
            else:
                fs.atomic_write_json(rec, op)
                print("couldn't finish", rec.name, "- tried again at the next start")
