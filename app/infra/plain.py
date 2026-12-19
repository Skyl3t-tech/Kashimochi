"""Unexpected errors in plain words: what happened and what to do, for Mochi to say (the window shows them with him).
The technical text stays in the log (and in the window's "Details"), never as the main message. Each kind of error has a
stable code (plain_code, docs/errors.md): the window explains it by that code, with a button to what fixes it (F31).

plain_code(): Provenance: tobi-engine 0.72.0, tobi_engine/infra/plain.py lines 17–43 (plain_code, _system), written by V; published under this repo's GPL-3.0 on 2026-12-19 (F31 "publish")
"""
import errno
import socket
import subprocess
import sys
import urllib.error

REPORT = "If it happens again, send a problem report from Settings › About."


def _system():
    return {"win32": "Windows", "darwin": "macOS"}.get(sys.platform, "Your computer")


def plain_code(e):
    """The stable code of an unexpected error (docs/errors.md): what the person can do about it is the same for all."""
    text = str(e).lower()
    if isinstance(e, MemoryError) or "out of memory" in text:
        return "MEMORY"
    if isinstance(e, OSError) and (e.errno == errno.ENOSPC or getattr(e, "winerror", None) == 112) \
            or "no space left" in text or "not enough space" in text:
        return "DISK-FULL"
    if isinstance(e, PermissionError) or getattr(e, "winerror", None) in (5, 32, 33) or "being used by another process" in text:
        return "FILE-IN-USE"
    if isinstance(e, (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError, socket.gaierror)) \
            or any(w in text for w in ("timed out", "getaddrinfo", "name or service not known", "connection refused",
                                       "connection reset", "network is unreachable", "temporary failure in name resolution")):
        return "NETWORK"
    if isinstance(e, FileNotFoundError):
        return "FILE-MISSING"
    if isinstance(e, subprocess.CalledProcessError):
        return "HELPER-STOPPED"
    return "UNEXPECTED"


def plain(e):
    """An exception -> one or two short sentences a person can act on."""
    code = plain_code(e)
    if code == "MEMORY":
        return ("Your computer ran out of memory. Close other programs, or pick a smaller model in "
                "Settings › Transcription, then try again.")
    if code == "DISK-FULL":
        return "Your disk is full. Free some space (or move かしもち's files in Settings › Storage), then try again."
    if code == "FILE-IN-USE":
        return f"{_system()} wouldn't let かしもち use a file: another program may have it open. Close it, then try again."
    if code == "NETWORK":
        return "Couldn't reach the internet. Check your connection, then try again."
    if code == "FILE-MISSING":
        return "A file かしもち needs is missing. Try again. " + REPORT
    if code == "HELPER-STOPPED":
        return "A helper program stopped halfway. Try again. " + REPORT
    return "Something went wrong. Try again. " + REPORT

