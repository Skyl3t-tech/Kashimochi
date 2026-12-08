"""Unexpected errors in plain words: what happened and what to do, for Mochi to say (the window shows them with him).
The technical text stays in the log (and in the window's "Details"), never as the main message."""
import errno
import socket
import subprocess
import urllib.error

REPORT = "If it happens again, send a problem report from Settings › About."


def plain(e):
    """An exception -> one or two short sentences a person can act on."""
    text = str(e).lower()
    if isinstance(e, MemoryError) or "out of memory" in text or "cuda error: out of memory" in text:
        return ("Your computer ran out of memory. Close other programs, or pick a smaller model in "
                "Settings › Transcription, then try again.")
    if isinstance(e, OSError) and (e.errno == errno.ENOSPC or getattr(e, "winerror", None) == 112) \
            or "no space left" in text or "not enough space" in text:
        return "Your disk is full. Free some space (or move かしもち's files in Settings › Storage), then try again."
    if isinstance(e, PermissionError) or getattr(e, "winerror", None) in (5, 32, 33) or "being used by another process" in text:
        return "Windows wouldn't let かしもち use a file: another program may have it open. Close it, then try again."
    if isinstance(e, (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError, socket.gaierror)) \
            or any(w in text for w in ("timed out", "getaddrinfo", "name or service not known", "connection refused",
                                       "connection reset", "network is unreachable", "temporary failure in name resolution")):
        return "Couldn't reach the internet. Check your connection, then try again."
    if isinstance(e, FileNotFoundError):
        return "A file かしもち needs is missing. Try again. " + REPORT
    if isinstance(e, subprocess.CalledProcessError):
        return "A helper program stopped halfway. Try again. " + REPORT
    return "Something went wrong. Try again. " + REPORT
