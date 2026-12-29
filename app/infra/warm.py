"""Big files read once from start to end, in the background, so the system keeps them in memory.

The dictionaries are read a few kB here and there. From a hard disk each of those reads takes about 10 ms when the file
isn't in memory yet, and MeCab (Japanese) holds up the whole app meanwhile: the first songs took 10 to 25 s to open
(V, 29 Dec). Read in one go, the same 250 MB take 2 or 3 s."""
import threading
import time

from infra import log


def read(paths):
    """The files, read and let go. -> MB read. A file that isn't there is skipped."""
    n = 0
    for p in paths:
        try:
            with open(p, "rb", buffering=0) as f:
                while b := f.read(1 << 20):
                    n += len(b)
        except OSError:
            pass
    return n / 1e6


def later(steps):
    """Runs each step (-> the files to read, then what to load), one after another, without holding anyone up."""
    def run():
        for name, files, load in steps:
            t = time.monotonic()
            try:
                mb = read(files())
                load()
            except Exception as e:
                log.say("warm", f"{name}: {type(e).__name__}: {e}")
                continue
            if time.monotonic() - t > 2:
                log.say("warm", f"{name}: {mb:.0f} MB in {time.monotonic() - t:.1f}s")
    threading.Thread(target=run, daemon=True, name="warm").start()
