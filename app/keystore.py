"""Secrets (the DeepL and Microsoft Translator keys) in the computer's own credential store, never in settings.json, the
library or a backup (F33). No new package:

- Windows: Credential Manager (advapi32 CredWriteW / CredReadW / CredDeleteW through ctypes), a "generic" credential
  named "<DATA_ID>/<name>", kept for the signed-in user on this computer only;
- a Mac: the login keychain (the `security` command), service <DATA_ID>, account <name>;
- elsewhere (Linux, the phone for now): secrets.json beside settings.json, readable by the user alone (0600); the
  backup leaves it out (it takes settings.json, where the keys are now empty).

    get(name, folder)          -> the value, "" when there's none (or the store can't be read)
    put(name, value, folder)   -> True once kept; value "" removes it

folder: the data folder (for the file used where there's no credential store). Settings (store.py) uses these for
SECRETS: a key typed in Settings goes here; the window gets a mask, never the value back.

Provenance: tobi-engine 0.72.0, tobi_engine/keystore.py lines 1–178, written by V; published under this repo's GPL-3.0 on 2026-12-19 (F33 "publish")
Adapted: one app's names (DATA_ID, appname.py) in place of the shared "Tobiume/<app>"; the
file fallback in the settings' folder; this app's log; the engine's SecretsApi routes (lines 181–195) not taken:
Settings keeps its own keys and masks them.
A key kept by 0.5.0 or 0.5.1 (under OLD_DATA_ID) is moved to today's name the first time it's read.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

from appname import DATA_ID, OLD_DATA_ID
from infra import fs, log

MAX = 1200  # characters (Windows keeps 2560 bytes at most, 2 a character)


def _system():
    """"win32", "darwin" or "" (the file): the tests (KM_TESTS) never touch the computer's real credential store."""
    return "" if os.environ.get("KM_TESTS") else sys.platform if sys.platform in ("win32", "darwin") else ""


def _check(name):
    name = str(name or "").strip()
    if not name or len(name) > 80 or "/" in name:
        raise ValueError("a secret's name: 1-80 characters, no /")
    return name


# ---------------------------------------------------------------- Windows
def _win():
    import ctypes
    from ctypes import wintypes

    class CREDENTIAL(ctypes.Structure):
        _fields_ = [("Flags", wintypes.DWORD), ("Type", wintypes.DWORD), ("TargetName", wintypes.LPWSTR),
                    ("Comment", wintypes.LPWSTR), ("LastWritten", wintypes.FILETIME), ("CredentialBlobSize", wintypes.DWORD),
                    ("CredentialBlob", ctypes.POINTER(ctypes.c_ubyte)), ("Persist", wintypes.DWORD),
                    ("AttributeCount", wintypes.DWORD), ("Attributes", ctypes.c_void_p), ("TargetAlias", wintypes.LPWSTR),
                    ("UserName", wintypes.LPWSTR)]
    adv = ctypes.WinDLL("advapi32", use_last_error=True)
    adv.CredReadW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(ctypes.POINTER(CREDENTIAL))]
    adv.CredWriteW.argtypes = [ctypes.POINTER(CREDENTIAL), wintypes.DWORD]
    adv.CredDeleteW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD]
    adv.CredFree.argtypes = [ctypes.c_void_p]
    return ctypes, CREDENTIAL, adv


GENERIC, LOCAL_MACHINE = 1, 2


def _win_get(target):
    ctypes, CREDENTIAL, adv = _win()
    p = ctypes.POINTER(CREDENTIAL)()
    if not adv.CredReadW(target, GENERIC, 0, ctypes.byref(p)):
        return ""
    try:
        c = p.contents
        return ctypes.string_at(c.CredentialBlob, c.CredentialBlobSize).decode("utf-16-le")
    finally:
        adv.CredFree(p)


def _win_put(target, value):
    ctypes, CREDENTIAL, adv = _win()
    if not value:
        adv.CredDeleteW(target, GENERIC, 0)  # (none there: fine)
        return True
    blob = value.encode("utf-16-le")
    buf = (ctypes.c_ubyte * len(blob)).from_buffer_copy(blob)
    c = CREDENTIAL(Type=GENERIC, TargetName=target, CredentialBlobSize=len(blob),
                   CredentialBlob=ctypes.cast(buf, ctypes.POINTER(ctypes.c_ubyte)), Persist=LOCAL_MACHINE, UserName=DATA_ID)
    if not adv.CredWriteW(ctypes.byref(c), 0):
        log.say("secrets", f"Credential Manager refused ({ctypes.get_last_error()})")
        return False
    return True


# ---------------------------------------------------------------- a Mac
def _mac(*args):
    try:
        r = subprocess.run(["security", *args], capture_output=True, text=True, timeout=20)
        return r.returncode, r.stdout
    except (OSError, subprocess.SubprocessError):
        log.error("secrets", "the keychain")
        return 1, ""


def _mac_get(service, name):
    code, out = _mac("find-generic-password", "-s", service, "-a", name, "-w")
    return out.rstrip("\n") if code == 0 else ""


def _mac_put(service, name, value):
    if not value:
        _mac("delete-generic-password", "-s", service, "-a", name)
        return True
    # (-U: replace one already there; the value is on the command line for a moment: `security` reads it no other way
    #  without a terminal)
    return _mac("add-generic-password", "-U", "-s", service, "-a", name, "-w", value)[0] == 0


# ---------------------------------------------------------------- elsewhere: a file only the user can read
def _file(folder):
    return Path(folder) / "secrets.json"


def _file_all(folder):
    try:
        d = json.loads(_file(folder).read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _file_put(folder, key, value):
    d = _file_all(folder)
    if value:
        d[key] = value
    else:
        d.pop(key, None)
    f = _file(folder)
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = fs.partial(f)
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as out:
        json.dump(d, out)
    fs.move(tmp, f)
    try:
        os.chmod(f, 0o600)
    except OSError:
        pass
    return True


# ---------------------------------------------------------------- the calls
def _read(owner, name):
    return _win_get(f"{owner}/{name}") if _system() == "win32" else _mac_get(owner, name)


def _write(owner, name, value):
    return _win_put(f"{owner}/{name}", value) if _system() == "win32" else _mac_put(owner, name, value)


def _from_old(name):
    """0.5.1's key, moved to today's name. The old one goes only once the new one reads back the same."""
    value = _read(OLD_DATA_ID, name)
    if value and _write(DATA_ID, name, value) and _read(DATA_ID, name) == value:
        _write(OLD_DATA_ID, name, "")
        log.say("secrets", f"{name} moved to the app's present name in the computer's credential store")
    return value


def get(name, folder):
    name = _check(name)
    try:
        if _system():
            return _read(DATA_ID, name) or _from_old(name)
        return str(_file_all(folder).get(name) or "")
    except Exception:
        log.error("secrets", "couldn't read", name)
        return ""


def put(name, value, folder):
    name, value = _check(name), str(value or "").strip()
    if len(value) > MAX:
        raise ValueError(f"That's too long for a key ({MAX} characters at most).")
    try:
        if _system():
            ok = _write(DATA_ID, name, value)
            if ok and _read(OLD_DATA_ID, name):  # a key replaced or removed: the old one must not come back
                _write(OLD_DATA_ID, name, "")
            return ok
        return _file_put(folder, name, value)
    except Exception:
        log.error("secrets", "couldn't keep", name)
        return False
