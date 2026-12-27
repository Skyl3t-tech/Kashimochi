"""Unexpected errors in plain words: what happened and what to do, for Mochi to say (the window shows them with him).
The technical text stays in the log (and in the window's "Details"), never as the main message. The codes and most of the
words are App basics' (app/app_basics/errors.py, docs/errors.md); two errors name the Settings section that helps here (F31).
"""
from app_basics import errors
from appname import NAME_NATIVE

plain_code = errors.plain_code
OWN = {
    "MEMORY": "Your computer ran out of memory. Close other programs, or pick a smaller model in "
              "Settings › Transcription, then try again.",
    "DISK-FULL": f"Your disk is full. Free some space (or move {NAME_NATIVE}'s files in Settings › Storage), then try again.",
}


def plain(e):
    """An exception -> one or two short sentences a person can act on."""
    code, text = errors.plain(e, NAME_NATIVE)
    return OWN.get(code, text)
