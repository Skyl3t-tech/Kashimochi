"""Android: what runs as a separate program on a computer runs here as a thread of the app's one Python (there is no
python executable to start on a phone). Two kinds:

- the heavy steps' scripts (transcribe.py, separate.py, keyshift.py, songmatch.py, align_run.py): their main(argv) runs
  in a thread, and what they print ("@@ fraction eta text", "!! error") reaches the job exactly as a child process's
  lines do on a computer (infra/workers.py reads both the same way);
- yt-dlp, which is pure Python: yt_dlp.main(argv) runs in a thread, its output read like the program's.

A thread can't be killed, so Stop is a flag: the next line the step prints raises Halted, which no "except Exception"
in the step catches. The heavy steps print often (every separation chunk, every Whisper window), so a Stop takes
effect within seconds.

sys.stdout and sys.stderr are replaced once by a switch that sends each thread's writes to that thread's step, and the
rest where they went before (the log). Imports only the standard library: tested on a computer (tests/test_android.py).
"""
import importlib
import io
import os
import queue
import sys
import threading

from .base import Handle, ToolResult

_SINKS = {}  # thread id -> callable(text) receiving that thread's prints
_LOCK = threading.Lock()


class Halted(BaseException):
    """Raised in a step's thread at its next print once its Stop was pressed. A BaseException, so the step's own
    "except Exception" blocks don't swallow it."""


class _Switch(io.TextIOBase):
    """Stands in for sys.stdout / sys.stderr. No .buffer and no .mode: yt-dlp would write around it through those."""
    def __init__(self, before, kind):
        self.before, self.kind = before, kind

    def write(self, s):
        sink = _SINKS.get(threading.get_ident())
        if sink is not None:
            sink(s, self.kind)
        elif self.before is not None:
            self.before.write(s)
        return len(s)

    def flush(self):
        if _SINKS.get(threading.get_ident()) is None and self.before is not None:
            try:
                self.before.flush()
            except Exception:
                pass

    def isatty(self):
        return False

    def writable(self):
        return True

    @property
    def encoding(self):
        return "utf-8"


def install():
    """Puts the switch in place once (idempotent). Called before a step's thread starts."""
    with _LOCK:
        if not isinstance(sys.stdout, _Switch):
            sys.stdout = _Switch(sys.stdout, "out")
        if not isinstance(sys.stderr, _Switch):
            sys.stderr = _Switch(sys.stderr, "err")


class ThreadHandle(Handle):
    """A step running as a thread: lines(), wait(), poll(), stop()/kill(), returncode, like plat.desktop.ProcHandle.
    merge=False keeps stderr apart (run(): out and err)."""
    pid = 0

    def __init__(self, target, name, on_line=None):
        self._q = queue.Queue()
        self._target, self._on_line = target, on_line
        self._buf = ""
        self.stopped = False
        self.returncode = None
        self.out_text, self.err_text = [], []
        self._done = threading.Event()
        self._t = threading.Thread(target=self._main, name=name, daemon=True)

    def start(self):
        install()
        self._t.start()
        return self

    def _sink(self, s, kind="out"):
        if self.stopped:
            raise Halted()
        (self.out_text if kind == "out" else self.err_text).append(s)
        self._buf += s
        while "\n" in self._buf or "\r" in self._buf:
            cut = min(i for i in (self._buf.find("\n"), self._buf.find("\r")) if i >= 0)
            line, self._buf = self._buf[:cut], self._buf[cut + 1:]
            self._q.put(line)

    def _main(self):
        me = threading.get_ident()
        _SINKS[me] = self._sink
        code = 1
        try:
            got = self._target()
            code = got if isinstance(got, int) else 0
        except Halted:
            code = -9
        except SystemExit as e:  # yt-dlp's main ends with sys.exit
            c = e.code
            if c is None or isinstance(c, int):
                code = c or 0
            else:
                self._emit_safe(str(c))
                code = 1
        except BaseException as e:  # noqa: BLE001  (a step's crash ends the step, never the app)
            code = -9 if self.stopped else 1
            if not self.stopped:
                self._emit_safe(f"!! {type(e).__name__}: {e}")
        finally:
            _SINKS.pop(me, None)
            if self._buf:
                self._q.put(self._buf)
                self._buf = ""
            if self.stopped and code == 0:
                code = -9
            self.returncode = code
            self._q.put(None)
            self._done.set()

    def _emit_safe(self, line):
        self.err_text.append(line + "\n")
        self._q.put(line)

    def lines(self):
        while True:
            line = self._q.get()
            if line is None:
                self._q.put(None)  # a second reader also ends
                return
            yield line

    def wait(self, timeout=None):
        if self._on_line:
            on_line, self._on_line = self._on_line, None
            for line in self.lines():
                on_line(line)
        self._done.wait(timeout)
        return self.returncode

    def poll(self):
        return self.returncode

    def alive(self):
        return not self._done.is_set()

    def stop(self, wait=3.0):
        self.stopped = True
        self._done.wait(wait)

    kill = stop


# ---------------------------------------------------------------------------------------------------- the two kinds
SCRIPTS = {"transcribe.py": "transcribe", "separate.py": "separate", "keyshift.py": "keyshift",
           "songmatch.py": "songmatch", "align_run.py": "align_run"}


def step_back():
    """This thread, and the threads its models start from it, give way to the app's window and its sound (V, 22 Dec: a
    song played slowed down while another was transcribed). 5: below normal, but not Android's background group (10),
    which would leave a step only a small share of the phone."""
    try:
        os.setpriority(os.PRIO_PROCESS, threading.get_native_id(), 5)
    except (AttributeError, OSError):
        pass


def script_handle(script, argv, on_line=None, threads=None):
    """A step's script run as a thread: its main(argv) (argv without the script's name)."""
    mod_name = SCRIPTS.get(os.path.basename(str(script)))
    if not mod_name:
        raise ValueError(f"no in-process step for {script}")

    def target():
        step_back()
        if threads:
            os.environ["LYRICARDS_THREADS"] = str(threads)  # one heavy step at a time on a phone
        mod = importlib.import_module(mod_name)
        return mod.main([str(a) for a in argv])
    return ThreadHandle(target, f"step-{mod_name}", on_line).start()


def ytdlp_handle(argv, on_line=None):
    """yt-dlp's command line (without the program's name) run as a thread."""
    def target():
        import yt_dlp
        return yt_dlp.main([str(a) for a in argv])
    return ThreadHandle(target, "yt-dlp", on_line).start()


def run_to_end(handle, timeout=None):
    """-> ToolResult(code, out, err) of a ThreadHandle: what it printed to stdout and to stderr."""
    for _ in handle.lines():
        pass
    if not handle._done.wait(timeout):
        handle.stop(0)
        import subprocess
        raise subprocess.TimeoutExpired("yt-dlp", timeout)
    return ToolResult(handle.returncode, "".join(handle.out_text), "".join(handle.err_text))
