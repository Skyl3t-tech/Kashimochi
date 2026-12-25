"""Computer → phone (see __init__.py): the phone's side. It pairs with the computer (the code shown there), reads the
manifest, then pulls each file into a staging folder, resuming a cut file with HTTP Range, and checks each one's size
and SHA-256 before keeping it. The person chose to add the computer's songs to the phone's or to replace them (V, 23 Dec).

Added: the songs that aren't here come with their files, and merge.py adds the library. Replaced: when every file is
there, the songs' files go to their folders and the library waits in the restore folder; it takes the place of the phone's library at once (server.put_in_place), or, while a song is being
worked on, as soon as that is done. An app closed before that does it at its next start (server.apply_restore). The
phone's own settings stay.

Runs in Python on the phone (plain sockets: Android's cleartext rule covers the WebView and Java, not Python). Only a
private address of the home network (or this device) is ever contacted, and only the names a manifest may hold are
written (a folder of features/transfer/api.folders() and a plain file name)."""
import hashlib
import http.client
import ipaddress
import json
import re
import secrets
import shutil
import threading
import time
import urllib.parse
from pathlib import Path

from infra import fs, log
from infra.errors import UserError
from paths import AUDIO, DATA, RESTORE

from .merge import KeptApi, add_library, kept_file

STAGE = "transfer-in"  # next to the songs' sound (the same drive): <sha256>.part while it comes, <sha256> when checked
MAX_FILE = 64 << 30
_HEX = re.compile(r"[0-9a-f]{64}")
TRIES, PAUSE = 6, 3  # a cut (the Wi-Fi, a drive of the computer): tried again by itself this often, seconds apart
WAIT = 2  # seconds between two looks at whether the songs being worked on are done
CONNECT = 10  # seconds to reach the computer
# a plain file name, as the computer's own files are named ("<id>.k+1.m4a": a song in another key): no folder, not
# hidden, nothing Android's storage refuses
_NAME = re.compile(r"""[^\\/:*?"<>|\x00-\x1f\x7f.][^\\/:*?"<>|\x00-\x1f\x7f]{0,199}""")


def stage_dir():
    return AUDIO.parent / STAGE


def targets():
    """Where each manifest folder's files go on this device."""
    from .api import folders
    return folders()


def parse_address(text, code=""):
    """What the person typed or pasted: "192.168.1.20:47280", or the QR code's link
    "http://192.168.1.20:47280/?pair=ABCD-EFGH". -> (host, port, code). Only a home-network address (or this device)."""
    t = str(text or "").strip()
    if not t:
        raise UserError("Type the computer's address shown in its Settings › Your phone.")
    if "//" not in t:
        t = "http://" + t
    u = urllib.parse.urlsplit(t)
    if u.scheme != "http":
        raise UserError("That isn't the computer's address: it starts with http:// and a number like 192.168.1.20.")
    host = u.hostname or ""
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        raise UserError("That isn't the computer's address: it is a number like 192.168.1.20.")
    if not (ip.version == 4 and (ip.is_private or ip.is_loopback)) or ip.is_link_local:
        raise UserError("That address isn't on your home network. Use the one shown on the computer.")
    try:
        port = u.port or 47280
    except ValueError:
        raise UserError("The port after the address isn't a number.")
    code = (code or urllib.parse.parse_qs(u.query).get("pair", [""])[0]).strip()
    return host, port, code


def checked_files(man):
    """The manifest's files, each name checked: "library.db" once, else "<folder>/<file name>" for a known folder.
    Raises UserError for anything else (nothing is written)."""
    known = targets()
    files = man.get("files") if isinstance(man, dict) else None
    if not isinstance(files, list) or not files:
        raise UserError("The computer sent an empty list.")
    out, names = [], set()
    for f in files:
        name, size, sha = (f or {}).get("name"), (f or {}).get("size"), (f or {}).get("sha256")
        ok = isinstance(name, str) and isinstance(size, int) and 0 <= size <= MAX_FILE and isinstance(sha, str) \
            and _HEX.fullmatch(sha) and name not in names
        if ok and name != "library.db":
            folder, _, base = name.partition("/")
            ok = folder in known and bool(_NAME.fullmatch(base)) and base not in (".", "..")
        if not ok:
            raise UserError(f"The computer's list has a file this app won't take ({str(name)[:60]}). Nothing was changed.")
        names.add(name)
        out.append({"n": f.get("n"), "name": name, "size": size, "sha256": sha})
    if "library.db" not in names:
        raise UserError("The computer's list has no library in it.")
    return out


class Stopped(Exception):
    pass


class PullApi(KeptApi):
    _pull = None  # {state, step, progress, done, total, error, songs}
    _pull_lock = threading.Lock()

    # ------------------------------------------------------------------ the window's calls
    def pull_start(self, address="", code="", how=""):
        """Gets the songs from a computer: pairs (when this phone has no key for it yet), then pulls the files.
        how: "add" them to this phone's songs, or "replace" those; it must be said once the phone has songs or words.
        Pressed again after a cut, it carries on from where it stopped."""
        if how not in ("add", "replace"):
            if self._has_own():
                raise UserError("Choose first: add the computer's songs to this phone's, or replace them.")
            how = "replace"  # nothing here to lose
        saved = self.settings.get("pull_from") or {}
        if not address and saved.get("host"):
            host, port = saved["host"], int(saved.get("port") or 47280)
        else:
            host, port, code = parse_address(address, code)
        with self._pull_lock:
            if self._pull and self._pull.get("state") == "working":
                return self.pull_status()
            self._pull = {"state": "working", "step": "Connecting to the computer…", "progress": 0.0, "done": 0,
                          "total": 0, "error": "", "stop": False, "host": host, "how": how,
                          "before": (self._pull or {}).get("thread")}  # a stopped run may still be letting go
            p = self._pull
            p["thread"] = threading.Thread(target=self._pull_run, args=(p, host, port, code), daemon=True, name="pull")
            p["thread"].start()
        return self.pull_status()

    def _has_own(self):
        return bool(self.store.one("SELECT (SELECT COUNT(*) FROM songs) + (SELECT COUNT(*) FROM notes) AS n")["n"])

    def pull_pair(self, address, code):
        """Pairs with the computer without getting its songs yet (its QR code, scanned: android.js androidPair)."""
        host, port, code = parse_address(address, code)
        if not code:
            raise UserError("Type the code shown on the computer.")
        try:
            self._pull_key(host, port, code)
        except (OSError, http.client.HTTPException) as e:
            log.say("transfer", f"pairing: {type(e).__name__}: {e}")
            raise UserError("Couldn't reach the computer. Check that both are on the same Wi-Fi (VPNs off, or allowing "
                            "the local network), then scan a new code.")
        return self.pull_status()

    def pull_status(self):
        p = self._pull
        saved = self.settings.get("pull_from") or {}
        out = {"state": "idle", "from": f"{saved['host']}:{saved.get('port') or 47280}" if saved.get("host") else "",
               "paired": bool(saved.get("key")), "own": self.store.one("SELECT COUNT(*) AS n FROM songs")["n"],
               "has_own": self._has_own()}
        if p:
            out.update({k: p[k] for k in ("state", "step", "progress", "done", "total", "error", "how") if k in p})
            if p.get("songs") is not None:
                out["songs"] = p["songs"]
        out["waiting"] = (RESTORE / "library.db").exists()
        out["placed"] = bool(p and p.get("placed"))
        if out["state"] == "done" and not out["waiting"] and not out["placed"]:  # cancelled: ready to start again
            out["state"] = "idle"
            out.pop("songs", None)
        return out

    def pull_stop(self):
        p = self._pull
        if p and p.get("state") == "working":
            p["stop"] = True  # the work lets go at its next step; the window doesn't wait for it
            self._pull_say(p, state="stopped", step="")
        return self.pull_status()

    # ------------------------------------------------------------------ the work
    def _pull_say(self, p, **kw):
        if p["stop"] and kw.get("state") not in ("stopped", "done"):
            return  # stopped: what the work still says on its way out isn't shown
        p.update(kw)
        if p is not self._pull:
            return  # a run before this one
        self.events.emit("pull", **{k: v for k, v in p.items() if k in ("state", "step", "progress", "done", "total",
                                                                           "error", "songs", "placed", "how")})

    def _pull_run(self, p, host, port, code):
        try:
            before = p.pop("before", None)
            if before:
                before.join(90)  # never two runs writing the same files
            if p["stop"]:
                raise Stopped
            log.say("transfer", f"getting the songs from {host}:{port}")
            key = self._pull_key(host, port, code)
            man = self._pull_manifest(p, host, port, key)
            self.settings.update({"pull_from": {"host": host, "port": port, "key": key}})  # (its address may be new)
            files = checked_files(man)
            if p["how"] == "add":
                return self._pull_add(p, host, port, key, man["id"], files)
            self._pull_files(p, host, port, key, man["id"], files)
            songs = self._pull_install(files)
            log.say("transfer", f"got {len(files)} files ({songs} songs) from {host}")
            self._pull_place(p, songs)
        except Stopped:
            self._pull_say(p, state="stopped", step="")
        except UserError as e:
            log.say("transfer", f"not done: {e}")
            self._pull_say(p, state="error", error=str(e))
        except (OSError, http.client.HTTPException) as e:
            log.say("transfer", f"connection: {type(e).__name__}: {e}")
            self._pull_say(p, state="error", error="The connection to the computer was lost. Check that both are on the "
                           "same Wi-Fi and the app is open on the computer, then press Continue: it carries on from "
                           "where it stopped.")
        except Exception as e:
            log.error("transfer", "pull failed")
            self._pull_say(p, state="error", error=f"Getting the songs failed: {e}")

    def _pull_add(self, p, host, port, key, xid, files):
        """The computer's songs added to this phone's: its library first, then only the files this phone doesn't have
        (none of a song that is here already: that song stays as it is)."""
        from features.backup.api import _library_ok
        stage = stage_dir()
        lib = next(f for f in files if f["name"] == "library.db")
        self._pull_files(p, host, port, key, xid, [lib])
        _library_ok(stage / lib["sha256"])
        here = {r["id"] for r in self.store.q("SELECT id FROM songs")}
        known = targets()
        new = []
        for f in files:
            folder, _, base = f["name"].partition("/")
            if base and not kept_file(base, here) and not (known[folder] / base).exists():
                new.append(f)
        self._pull_files(p, host, port, key, xid, [lib] + new)
        if p["stop"]:
            raise Stopped
        self._put_files(new)
        work = stage / "library.db"
        fs.move(stage / lib["sha256"], work)
        got = add_library(self.store, work)
        fs.delete(stage)
        self._library_grew()
        log.say("transfer", f"got {len(new)} files from {host}")
        p["stop"] = False
        self._pull_say(p, state="done", step="", progress=1.0, songs=got["songs"], placed=True)

    @staticmethod
    def _put_files(files):
        """The songs' files, each from the staging folder to its own (a file listed twice came once: copied)."""
        stage, known = stage_dir(), targets()
        uses = {}
        for f in files:
            uses[f["sha256"]] = uses.get(f["sha256"], 0) + 1
        for f in files:
            src = stage / f["sha256"]
            folder, _, base = f["name"].partition("/")
            dest = known[folder] / base
            dest.parent.mkdir(parents=True, exist_ok=True)
            uses[f["sha256"]] -= 1
            if uses[f["sha256"]]:
                shutil.copyfile(src, dest)
            else:
                fs.move(src, dest)

    def _pull_place(self, p, songs):
        """The library that came takes the place of this one, without closing the app (V, 22 Dec). While a song is being
        worked on it waits ("done", with "waiting" in pull_status); Cancel ends the wait."""
        from features.backup.api import RESTORING
        from server import put_in_place
        said = False
        while p is self._pull:
            with RESTORING:
                if not (RESTORE / "library.db").exists():
                    return  # cancelled
                try:
                    placed = put_in_place(self)
                except Exception as e:
                    log.error("transfer", "the library that came couldn't be put in place")
                    fs.delete(RESTORE)
                    raise UserError(f"The songs came, but this phone couldn't open their library ({e}). Its own library "
                                    "is still here.")
            if placed:
                p["placed"] = True
                log.say("transfer", "the library is in place")
                p["stop"] = False
                return self._pull_say(p, state="done", step="", progress=1.0, songs=songs, placed=True)
            if not said:
                said = True
                log.say("transfer", "a song is being worked on: the library waits for it")
                self._pull_say(p, state="done", step="", progress=1.0, songs=songs)
            time.sleep(WAIT)

    @staticmethod
    def _http(host, port, method, path, body=None, headers=None, timeout=30):
        c = http.client.HTTPConnection(host, port, timeout=CONNECT)
        c.connect()
        c.sock.settimeout(timeout)
        h = {"Host": f"{host}:{port}", **(headers or {})}
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            h["Content-Type"] = "application/json"
        c.request(method, path, body=data, headers=h)
        return c, c.getresponse()

    def _pull_key(self, host, port, code):
        """This phone's key for that computer: paired once, it's kept (V, 22 Dec). Without a code it's used at the
        address given too: the same computer, whose address changed. With a code: a new pairing."""
        saved = self.settings.get("pull_from") or {}
        if saved.get("key") and not code:
            return saved["key"]
        if not code:
            raise UserError("Type the code shown on the computer.")
        app = self.settings.get("app_id")
        if not app:  # which phone this is, for the computer's list (random, told only when pairing)
            app = secrets.token_hex(16)
            self.settings.update({"app_id": app})
        c, r = self._http(host, port, "POST", "/pair", {"code": code, "name": "Android app", "app": app})
        try:
            j = json.loads(r.read() or b"{}")
        finally:
            c.close()
        if not j.get("token"):
            raise UserError(j.get("error") or "The computer didn't accept this code. Show a new one there.")
        self.settings.update({"pull_from": {"host": host, "port": port, "key": j["token"]}})
        return j["token"]

    def _pull_manifest(self, p, host, port, key):
        deadline = time.time() + 30 * 60
        while time.time() < deadline:
            if p["stop"]:
                raise Stopped
            c, r = self._http(host, port, "POST", "/api/transfer_manifest", {}, {"X-Token": key})
            try:
                status, raw = r.status, r.read()
            finally:
                c.close()
            if status == 403:
                saved = self.settings.get("pull_from") or {}
                if saved.get("host") == host:  # (another address may be another computer: the pairing stays)
                    self.settings.update({"pull_from": {"host": host, "port": port}})
                raise UserError("The computer doesn't know this phone any more. Show a new code on the computer and type it here.")
            j = json.loads(raw or b"{}")
            if not j.get("ok"):
                raise UserError(j.get("error") or "The computer refused.")
            m = j["result"]
            if m.get("state") == "ready":
                return m
            if m.get("state") == "error":
                raise UserError(m.get("error") or "The computer couldn't get the songs ready.")
            self._pull_say(p, step="The computer is getting the songs ready…", progress=float(m.get("progress") or 0))
            time.sleep(1)
        raise UserError("The computer took too long to get the songs ready.")

    def _pull_files(self, p, host, port, key, xid, files):
        stage = stage_dir()
        stage.mkdir(parents=True, exist_ok=True)
        need = {f["sha256"]: f for f in files}  # (the same file twice comes once)
        total = sum(f["size"] for f in need.values())
        have = sum(f["size"] for s, f in need.items() if _done(stage, s, f["size"]))
        left = total - have - sum(_part_size(stage, s) for s in need if not _done(stage, s, need[s]["size"]))
        free = _free(stage)
        if free is not None and free < left + (200 << 20):
            raise UserError(f"Not enough room on this phone: the songs need {left / 1e9:.1f} GB more, and "
                            f"{free / 1e9:.1f} GB is free. Free some space, then press Continue.")
        done = have
        self._pull_say(p, step="Getting the songs…", total=total, done=done, progress=done / (total or 1))
        for sha, f in need.items():
            if _done(stage, sha, f["size"]):
                continue
            bad = cuts = 0
            while True:
                try:
                    self._pull_one(p, host, port, key, xid, f, stage, done, total)
                    break
                except _BadFile:
                    fs.delete(stage / (sha + ".part"))
                    bad += 1
                    if bad == 2:
                        raise UserError(f"{f['name']} arrived damaged twice. Nothing was changed; try again later.")
                except (_Cut, OSError, http.client.HTTPException) as e:
                    cuts += 1
                    log.say("transfer", f"{f['name']}: cut ({type(e).__name__}: {e}), try {cuts} of {TRIES}")
                    if cuts == TRIES:
                        if isinstance(e, _Cut):
                            raise UserError("The computer can't read one of its files right now. If your songs are on "
                                            "another drive, check that it's connected, then press Continue: it carries "
                                            "on from where it stopped.")
                        raise
                    self._pull_say(p, step="The connection was cut. Trying again…")
                    for _ in range(PAUSE * 5):
                        if p["stop"]:
                            raise Stopped
                        time.sleep(0.2)
                    self._pull_say(p, step="Getting the songs…")
            done += f["size"]

    def _pull_one(self, p, host, port, key, xid, f, stage, done, total):
        sha, size = f["sha256"], f["size"]
        part = stage / (sha + ".part")
        h = hashlib.sha256()
        start = 0
        if part.exists():  # a cut file: what's there is read once for the hash, the rest is asked for
            with open(part, "rb") as old:
                for chunk in iter(lambda: old.read(1 << 20), b""):
                    h.update(chunk)
                    start += len(chunk)
            if start > size:
                raise _BadFile
        if start < size:
            hdr = {"X-Token": key, **({"Range": f"bytes={start}-"} if start else {})}
            c, r = self._http(host, port, "GET", f"/xfer/{xid}/{int(f['n'])}", headers=hdr, timeout=60)
            try:
                if r.status in (403, 404):
                    raise UserError("The computer stopped sending (its 30 minutes ran out, or it was closed). Open it "
                                    "again there, then press Continue here: it carries on from where it stopped.")
                if r.status == 503:
                    raise _Cut("it can't be read there now")
                if r.status == 200 and start:  # the range wasn't honoured: from the start
                    start, h = 0, hashlib.sha256()
                    mode = "wb"
                elif r.status in (200, 206):
                    mode = "ab" if start else "wb"
                else:
                    raise UserError(f"The computer answered {r.status}.")
                got, last = start, 0.0
                with open(part, mode) as out:
                    while True:
                        if p["stop"]:
                            raise Stopped
                        chunk = r.read(1 << 18)
                        if not chunk:
                            break
                        got += len(chunk)
                        if got > size:
                            raise _BadFile
                        out.write(chunk)
                        h.update(chunk)
                        if time.time() - last > 0.5:
                            last = time.time()
                            now = done + got
                            self._pull_say(p, done=now, progress=now / (total or 1))
            finally:
                c.close()
            start = got
            if start < size:
                raise _Cut(f"{start} of {size} bytes came")  # what came is kept: the next try asks for the rest
        if start != size or h.hexdigest() != sha:
            raise _BadFile
        fs.move(part, stage / sha)

    def _pull_install(self, files):
        """Every file is here and checked: the songs' files go to their folders now (names new to this phone), the
        library to the restore folder with this phone's settings; the next start puts it in place."""
        from features.backup.api import VERIFIED, _library_ok
        stage = stage_dir()
        _library_ok(stage / _sha_of(files, "library.db"))
        fs.delete(RESTORE)
        RESTORE.mkdir(parents=True)
        self._put_files([f for f in files if f["name"] != "library.db"])
        fs.move(stage / _sha_of(files, "library.db"), RESTORE / "library.db")
        if (DATA / "settings.json").exists():  # this phone's settings stay (the computer's never come)
            shutil.copyfile(DATA / "settings.json", RESTORE / "settings.json")
        import sqlite3
        db = sqlite3.connect(str(RESTORE / "library.db"))
        try:
            songs = db.execute("SELECT COUNT(*) FROM songs").fetchone()[0]
        finally:
            db.close()
        fs.atomic_write_json(RESTORE / VERIFIED, {"checked": time.time(), "sha256": True, "from": "transfer"})
        fs.delete(stage)
        return songs


class _BadFile(Exception):
    pass


class _Cut(Exception):
    """The computer stopped in the middle of a file, or can't read it now."""


def _sha_of(files, name):
    return next(f["sha256"] for f in files if f["name"] == name)


def _done(stage, sha, size):
    f = stage / sha
    try:
        return f.stat().st_size == size
    except OSError:
        return False


def _part_size(stage, sha):
    try:
        return (stage / (sha + ".part")).stat().st_size
    except OSError:
        return 0


def _free(path):
    p = Path(path)
    while not p.exists() and p != p.parent:
        p = p.parent
    try:
        return shutil.disk_usage(p).free
    except OSError:
        return None
