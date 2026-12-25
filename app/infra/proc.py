"""Whether a process runs, and a child that ends with the app (F10: heavy work in its own processes).

alive() and watch_parent(): Provenance: tobi-engine 0.72.0, tobi_engine/infra/proc.py lines 1–48, written by V; published under this repo's GPL-3.0 on 2026-12-15 (F10 "publish")
(the docstrings reworded for this app; nothing else of the engine's use of it came along). is_ours() and end_orphan()
are this app's own: a job left "running" by a crash names its child's pid, and that child is ended at the next start
only when it is still one of the app's own worker scripts (a pid can be reused by another program after a restart).

Imports only the standard library: transcribe.py and separate.py use watch_parent() at their start.
"""
import os


def alive(pid):
    if pid == os.getpid():
        return True
    if os.name == "nt":
        import ctypes
        k = ctypes.windll.kernel32
        h = k.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return False
        code = ctypes.c_ulong()
        k.GetExitCodeProcess(h, ctypes.byref(code))
        k.CloseHandle(h)
        return code.value == 259  # STILL_ACTIVE
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def watch_parent(pid):
    """In a child process: ends it when the app that started it closes (pid), so no work keeps running on its own.
    Windows waits on the app's handle; elsewhere it checks every 2 s."""
    import threading
    import time
    if not pid:
        return
    if os.name == "nt":
        def wait():
            import ctypes
            k = ctypes.windll.kernel32
            h = k.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
            if not h:
                os._exit(3)
            k.WaitForSingleObject(h, 0xFFFFFFFF)
            os._exit(3)
    else:
        def wait():
            while alive(pid):
                time.sleep(2)
            os._exit(3)
    threading.Thread(target=wait, daemon=True).start()


# ---------------------------------------------------------------------------------------------------- this app's own
WORKERS = ("transcribe.py", "separate.py", "align_run.py", "audio_worker.py")


def command_line(pid):
    """The process's command line as text ("" when it can't be read or the process is gone)."""
    if os.name == "nt":
        return _windows_image(pid)
    try:
        with open(f"/proc/{pid}/cmdline", "rb") as f:
            return f.read().replace(b"\0", b" ").decode("utf-8", "replace")
    except OSError:
        pass
    import subprocess
    try:  # macOS
        return subprocess.run(["ps", "-p", str(int(pid)), "-o", "command="], capture_output=True, text=True,
                              timeout=5, stdin=subprocess.DEVNULL).stdout.strip()
    except (OSError, subprocess.SubprocessError, ValueError):
        return ""


def _windows_image(pid):
    """Windows: the program's file (python.exe) and, through WMI's command line when it answers, the script."""
    import subprocess
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-Command",
                              f"(Get-CimInstance Win32_Process -Filter 'ProcessId={int(pid)}').CommandLine"],
                             capture_output=True, text=True, timeout=20, stdin=subprocess.DEVNULL,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
        return out.strip()
    except (OSError, subprocess.SubprocessError, ValueError):
        return ""


def is_ours(pid, scripts=WORKERS):
    """True only when pid runs and is one of the app's worker scripts."""
    if not pid or pid == os.getpid() or not alive(pid):
        return False
    line = command_line(pid).replace("\\", "/")
    return any(f"/{s}" in line or line.startswith(s) or f" {s}" in line for s in scripts)


def end_orphan(pid):
    """A worker the last run of the app left behind (crash, killed): ended with its own children. False when pid is not
    (or no longer) one of ours, so nothing else is ever touched."""
    if not is_ours(pid):
        return False
    from plat.desktop import kill_tree
    kill_tree(pid)
    return True
