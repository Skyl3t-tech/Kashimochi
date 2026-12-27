# Copyright (c) 2026 Skyl3t-tech. MIT License, see LICENSE.
"""Errors in plain words. A UserError's message is shown as it is; its code is stable (CODES below, docs/errors.md),
so the window can explain an error by its code and offer the button that fixes it (web/app-basics.js errorHelp).
Unexpected errors get a code too (plain_code) and one or two sentences a person can act on (plain).
From tobi-engine 0.72.0 and the free Kashimochi 0.5, written by V."""
import errno
import socket
import subprocess
import sys
import urllib.error

# the codes every app shares; an app adds its own in the window (errorHelp's extra table)
CODES = ("MEMORY", "DISK-FULL", "FILE-IN-USE", "NETWORK", "FILE-MISSING", "HELPER-STOPPED", "UNEXPECTED",
         "SOON", "UNAVAILABLE", "NO-ANSWER", "BACKUP-DAMAGED", "BACKUP-NEWER", "NOT-A-BACKUP")


class UserError(Exception):
    """An error the person can act on: the request answers {"ok": false, "error": message, "code": code}."""
    def __init__(self, message="", code=None):
        super().__init__(message)
        self.code = code


def system_name():
    return {"win32": "Windows", "darwin": "macOS"}.get(sys.platform, "Your computer")


def plain_code(e):
    """The stable code of an unexpected error: what the person can do about it is the same for all."""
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


REPORT = "If it happens again, send a problem report from Settings › About."


def plain(e, word=None):
    """An exception -> (code, one or two short sentences a person can act on). word: the app's name in sentences."""
    if word is None:
        from . import APP
        word = APP.word if APP else "the app"
    code = plain_code(e)
    msg = {
        "MEMORY": "Your computer ran out of memory. Close other programs, then try again.",
        "DISK-FULL": "Your disk is full. Free some space, then try again.",
        "FILE-IN-USE": f"{system_name()} wouldn't let {word} use a file: another program may have it open. Close it, then try again.",
        "NETWORK": "Couldn't reach the internet. Check your connection, then try again.",
        "FILE-MISSING": f"A file {word} needs is missing. Try again. " + REPORT,
        "HELPER-STOPPED": "A helper program stopped halfway. Try again. " + REPORT,
    }.get(code, "Something went wrong. Try again. " + REPORT)
    return code, msg
