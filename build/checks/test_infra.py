"""Tests for app/infra (safe file operations and the operation journal). Run by build/checks/run.sh."""
import json
import os
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app"))
from infra import fs, ops  # noqa: E402


def main():
    d = Path(tempfile.mkdtemp())
    fs.init(d)
    ops.init(d)

    # atomic writes leave no temp file
    p = d / "a.json"
    fs.atomic_write_json(p, {"v": 1})
    fs.atomic_write_json(p, {"v": 2})
    assert json.loads(p.read_text()) == {"v": 2}
    assert not [f for f in os.listdir(d) if f.startswith(".tmp-")]

    # move replaces the target
    q = d / "b.json"
    fs.move(p, q)
    assert q.exists() and not p.exists()

    # a delete blocked by Windows is queued, then done at the next start
    real = fs._remove
    fs._remove = lambda path: (_ for _ in ()).throw(PermissionError("in use"))
    fs._retry.__defaults__ = (2, 0.01)
    assert fs.delete(q) is False
    fs._remove = real
    assert [x["path"] for x in json.loads((d / "pending-deletes.json").read_text())] == [str(q)]
    fs.retry_pending()
    assert not q.exists()

    # ... but a file made again since (same name, newer) is kept
    r = d / "song.m4a"
    r.write_text("old")
    fs._queue(r)
    time.sleep(0.05)
    r.write_text("new download")
    os.utime(r, (time.time() + 5, time.time() + 5))
    fs.retry_pending()
    assert r.read_text() == "new download"

    # folders, missing files
    (d / "dir" / "sub").mkdir(parents=True)
    (d / "dir" / "sub" / "x").write_text("x")
    assert fs.delete(d / "dir") is True and not (d / "dir").exists()
    assert fs.delete(d / "missing") is True

    # delete_soon: gone at once when nothing holds it
    s = d / "s.txt"
    s.write_text("s")
    fs.delete_soon([s])
    assert not s.exists()

    # ops: an operation stopped midway is finished at the next start
    calls = []

    def op(x, fail=False):
        calls.append(x)
        if fail and len(calls) == 1:
            raise RuntimeError("power cut")
    ops.register("demo.op", op)
    try:
        ops.run("demo.op", x=1, fail=True)
    except RuntimeError:
        pass
    assert len(list((d / "ops").glob("*.json"))) == 1
    ops.resume()
    assert calls == [1, 1] and not list((d / "ops").glob("*.json"))

    # begin / end, and giving up after three failed starts
    t = ops.begin("demo.op", x=2)
    ops.end(t)
    assert not list((d / "ops").glob("*.json"))
    ops.register("demo.bad", lambda: 1 / 0)
    ops.begin("demo.bad")
    for _ in range(3):
        ops.resume()
    assert not list((d / "ops").glob("*.json")) and len(list((d / "ops" / "failed").glob("*.json"))) == 1
    print("infra ok")


if __name__ == "__main__":
    main()
