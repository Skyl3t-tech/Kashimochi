"""The library's folder under its present name (0.5.2; V, 26 Dec 2026). 0.5.0 and 0.5.1 kept it in a folder named
OLD_DATA_ID (appname.py); it's now home_folder(), named DATA_ID. On a Mac the folder already had the present name.

carry_over() runs once, at the very start of the app, before anything opens there (lyricards.pyw). Nothing is copied and
nothing is deleted: the folder is renamed in one step, songs, settings, takes, models and all. When Windows says no (a
program still has a file open there), the app goes on in the old folder and tries again at its next start: every
process of the app asks home_folder(), which answers the old folder for as long as the library is still in it. A
library already in the new folder is never replaced or joined."""
import os
import time
import traceback
from pathlib import Path

from homefolder import old_home_folder, old_layout
from infra.proc import alive


def bring_home(before=None):
    """The app's first step (lyricards.pyw). before: called when there's a folder to rename (the copy that started this
    one ends first). Nothing here may import plat or paths: they'd settle on the old folder for the whole session.
    -> a line for the log, or ""."""
    folders = old_home_folder()
    if not folders or old_layout(os.environ, Path(__file__).resolve().parent.parent):
        return ""
    try:
        if before and folders[0].exists():
            before()
        return carry_over(*folders)
    except Exception:
        return "the library's folder: " + traceback.format_exc()


def carry_over(old, new, wait=15.0):
    """old, new: the two home folders (appname names). -> a line for the log, or "" when there was nothing to do."""
    old, new = Path(old), Path(new)
    if not any((old / n).is_dir() for n in ("data", "models")) or (new / "data" / "library.db").exists():
        return ""
    if _running(old):
        return ""  # (a second start: the copy that's open keeps its folder)
    end = time.monotonic() + wait
    while True:
        try:
            _rename(old, new)
            return f"the library's folder has its new name: {new}"
        except OSError as e:
            if time.monotonic() > end:
                return f"the library stays in {old} for now ({type(e).__name__}: {e.strerror}); next start tries again"
            time.sleep(0.5)


def _running(old):
    try:
        pid = int((old / "data" / "app.pid").read_text().strip())
    except (OSError, ValueError):
        return False
    return pid != os.getpid() and alive(pid)


def _rename(old, new):
    """All or nothing. new may exist without a library (something else made it): what's in the way there is set aside."""
    if not new.exists():
        os.rename(old, new)  # check: allow (one step, before infra.fs has a folder to work in; carry_over retries)
        return
    done = []  # [(from, to)], undone in reverse if one step fails
    try:
        # the library last: home_folder() looks for it, so the new folder counts only once everything else is there
        for f in sorted(old.iterdir(), key=lambda f: f.name == "data"):
            to = new / f.name
            if to.exists():
                aside = new / f"{f.name}.before-{time.strftime('%Y%m%d-%H%M%S')}"
                os.rename(to, aside)  # check: allow (one step, before infra.fs has a folder to work in; carry_over retries)
                done.append((to, aside))
            os.rename(f, to)  # check: allow (one step, before infra.fs has a folder to work in; carry_over retries)
            done.append((f, to))
    except OSError:
        for a, b in reversed(done):
            os.rename(b, a)  # check: allow (one step, before infra.fs has a folder to work in; carry_over retries)
        raise
    try:
        old.rmdir()  # check: allow (one step, before infra.fs has a folder to work in; carry_over retries)
    except OSError:
        pass
