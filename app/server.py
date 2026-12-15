"""The app's engine room: a small local web server the window talks to.
  POST /api/<name>   JSON in, JSON out: only the calls the features list (infra/routes.py), for the caller's class
  POST /upload       a file from the window, written in pieces into data/incoming/; returns a token (infra/uploads.py)
  GET  /events       server-sent events: job progress and changes
  GET  /media/...    audio, clips and covers (with seeking)
  GET  /...          the window itself (web/: the app's own open code, the only thing served without the token)
Every call, upload, event stream and media file needs the window's token (or a paired phone's key on the phones'
server): in the X-Token header, ?t= in the address, or the cookie set when the window opens.
"""
import hmac
import json
import mimetypes
import os
import queue
import re
import secrets
import subprocess
import sys
import threading
import time
import traceback
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import features
import lang as languages
import ollama_engine as oe
import video as vid
from infra import fs, ops
from infra import routes as rt
from infra.plain import plain
from infra.errors import UserError
from infra.events import Events
from infra.uploads import TooBig, Uploads
from paths import (AUDIO, CLIPS, COVERS, DATA, DICTS, EXTRA_DICTS, FONTS_DIR, INCOMING, KARAOKE_DIR, NO_WINDOW, RESTORE,
                   ROOT, TAKES_DIR, WEB)
from store import Settings, Store
from appname import NAME, OLD_NAMES, PUBLISHER, SLUG
from version import GITHUB_REPO, VERSION

languages.EXTRA_DIR = EXTRA_DICTS


def mac_ui_lang():
    """The app language matching the Mac's first preferred language, English otherwise."""
    try:
        out = subprocess.run(["defaults", "read", "-g", "AppleLanguages"], capture_output=True, text=True, timeout=5).stdout
        first = re.findall(r'"?([A-Za-z]{2,3}(?:-[A-Za-z]{2,4})?(?:-[A-Za-z]{2})?)"?', out.replace("(", " "))[0]
    except Exception:
        return "en"
    if first.startswith("zh"):
        return "zh-Hant" if any(x in first for x in ("Hant", "TW", "HK", "MO")) else "zh-Hans"
    return first[:2] if first[:2] in ("fr", "ja", "ko", "es") else "en"


# kinds of words, for focused review sessions (parts of speech as the analyzers name them)


# Clean vocals: HT-Demucs v4 fine-tuned vocals model (Meta, MIT), ONNX export by StemSplit (fp16 weights)


class Api(*features.MIXINS):
    def __init__(self, window_hooks=None):
        DATA.mkdir(parents=True, exist_ok=True)
        self.store = Store(DATA / "library.db")
        self.settings = Settings(DATA / "settings.json")
        self.events = Events()
        self.hooks = window_hooks or {}
        self.jobs = queue.Queue()
        self.uploads = Uploads(INCOMING)
        self.active = {}
        self.live = {}
        self.local_files, self.local_tokens = {}, {}
        self.stopped = set()
        self.vdl = {}  # songs whose video is being downloaded: progress, time left
        self.kara = {}  # songs whose karaoke version is being made: progress, time left
        self.key_q, self.key_worker, self.key_want, self.key_lock = {}, {}, {}, threading.Lock()  # karaoke keys being made
        self.closing = False
        self._meaning_busy = set()  # songs whose meaning the local AI is working out
        # operations a stop interrupted (infra/ops.py) are finished before the queues start again
        ops.register("library.delete_song", self._delete_song_op)
        ops.register("library.reset_song", self._reset_song_op)
        ops.register("decks.delete", self.delete_deck)
        ops.resume()
        if not self.settings.get("sync_reset"):  # 1.7.1: the karaoke sync is never set automatically anymore
            self.store.x("UPDATE songs SET sync = 0 WHERE sync IS NOT NULL AND sync != 0")
            self.settings.update({"sync_reset": True})
        self.engine = oe.Engine()  # the built-in local AI (Ollama), started when translations need it
        self._first_run()
        # two lines of work: downloads (light, one after another) and transcriptions (heavy;
        # how many run together is the "parallel" setting, 1 by default)
        self.tq, self.tcond, self.running = [], threading.Condition(), set()
        self.sep_lock = threading.Lock()
        threading.Thread(target=self._worker, daemon=True).start()
        for _ in range(3):
            threading.Thread(target=self._transcriber, daemon=True).start()
        # songs that were mid-way when the app closed go back in the queue
        for s in self.store.q("SELECT id, audio FROM songs WHERE status IN ('working', 'queued') ORDER BY created"):
            if s["audio"]:
                self._queue_transcription(s["id"], None)
            else:
                self.store.save_song(s["id"], status="queued", step="Waiting to download...")
                self.jobs.put(("song", s["id"], {}))
        # karaoke versions that were being made (or waiting for their song) when the app closed
        def resume_karaoke():
            time.sleep(4)
            for r in self.store.q("SELECT id FROM songs WHERE auto_kara = 1 AND status = 'ready' ORDER BY created"):
                self._auto_karaoke(r["id"])
        threading.Thread(target=resume_karaoke, daemon=True).start()

    # ------------------------------------------------------------------ helpers
    def lang(self, code):
        if code not in languages.LANGUAGES:
            raise UserError("Pick the song's language first.")
        return languages.get(code, DICTS)


    # ------------------------------------------------------------------ batches, playlists, tags

    REANALYZE = ("lyrics", "timing", "words", "translation", "melody", "karaoke")


    # ------------------------------------------------------------------ studio: grid, sections, outro, lyric timing

    def shutdown(self):
        self.closing = True
        self.engine.stop()
        if getattr(self, "_eng", None):
            self._eng.close()  # the microphone's own process ends with the app
        for p in list(self.active.values()):
            try:
                p.kill()
            except Exception:
                pass


    # ------------------------------------------------------------------ translations
    # choices: "subs" (the clip's own English subtitles), "deepl:EN-US|EN-GB|FR", "ms:en|fr", "llm:en|fr", "off"
    PROVIDERS = {"deepl": "DeepL", "ms": "Microsoft", "llm": "Local AI"}


    # ------------------------------------------------------------------ first run, updates, problem reports
    def _first_run(self):
        """Choices made in the installer (app language, speech model) arrive in data/install.json."""
        f = DATA / "install.json"
        if f.exists():
            try:
                got = json.loads(f.read_text(encoding="utf-8"))
                self.settings.update({k: v for k, v in got.items() if k in ("ui_lang", "model") and v})
            except Exception:
                traceback.print_exc()
            fs.delete(f)
        if sys.platform == "darwin" and not self.settings.get("setup_done") and not self.settings.get("ui_lang_set"):
            self.settings.update({"ui_lang": mac_ui_lang(), "ui_lang_set": True})  # there's no installer to ask on a Mac
        def fill_parts():  # cards already in the new format: note contractions (날 = 나 + 를, 忘れちゃう = 忘れてしまう) once
            for n in self.store.q("SELECT id, lang, lemma, example FROM notes WHERE fmt >= 2 AND lang IN ('ko', 'ja', 'zh') AND form_parts IS NULL AND COALESCE(example, '') != ''"):
                try:
                    got = self.lang(n["lang"]).word_forms(n["example"]).get(n["lemma"])
                    self.store.x("UPDATE notes SET form_parts = ? WHERE id = ?", (got[3] if got else "", n["id"]))
                except Exception:
                    traceback.print_exc()
        threading.Thread(target=fill_parts, daemon=True).start()
        if not self.settings.get("ja_readings_v2"):  # Japanese readings were improved (私 → わたし…): redo them once
            def redo():
                for row in self.store.q("SELECT id FROM songs WHERE lang = 'ja' AND status = 'ready'"):
                    try:
                        self.analyze(row["id"])
                    except Exception:
                        traceback.print_exc()
                self.settings.update({"ja_readings_v2": True})
            threading.Thread(target=redo, daemon=True).start()
        if not self.settings.get("setup_done") and self.store.one("SELECT COUNT(*) n FROM songs")["n"]:
            self.settings.update({"setup_done": True})  # someone updating from an older version

    def window_fullscreen(self, on):
        f = self.hooks.get("fullscreen")
        if f:
            f(bool(on))
        return True

    # ------------------------------------------------------------------ misc

    def show_in_folder(self, path):
        """Shows a file the app made (in its data folder or the export folder) in the computer's file manager. Window
        only; any other path is refused (F39)."""
        path = Path(str(path or ""))
        roots = [DATA, Path(self.settings.get("export_folder") or Path.home() / "Downloads"), Path.home() / "Downloads"]
        try:
            real = path.resolve()
            ok = path.is_absolute() and real.exists() and any(r.resolve() == real or r.resolve() in real.parents for r in roots)
        except (OSError, ValueError):
            ok = False
        if not ok:
            raise UserError("That file isn't one the app made.")
        if os.name == "nt":
            subprocess.Popen(["explorer.exe", "/select,", str(Path(path))])
        elif sys.platform == "darwin":
            subprocess.Popen(["open", "-R", str(Path(path))])
        else:
            subprocess.Popen(["xdg-open", str(Path(path).parent)])
        return True

    def open_url(self, url):
        if re.match(r"^https?://", url or ""):
            import webbrowser
            webbrowser.open(url)
        return True

    def pick_folder(self):
        f = self.hooks.get("pick_folder")
        return f() if f else ""


# ====================================================================== HTTP
# the server's own calls (the rest are the features'): the window only
SERVER_FEATURE = dict(name="window", routes=["open_url", "pick_folder", "show_in_folder", "window_fullscreen"])
ROUTES = rt.Routes(features.MANIFESTS + [SERVER_FEATURE])
MAX_BODY = 64 << 20  # a call's JSON (a Studio project is the biggest); files go through /upload
WINDOW_COOKIE = "km_t"


class Handler(BaseHTTPRequestHandler):
    api: Api = None
    token = ""
    protocol_version = "HTTP/1.1"
    timeout = 120  # an idle connection is closed (the event stream sends a ping every 15 s)

    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json; charset=utf-8", extra=None):
        data = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    # who is asking
    def _cookie(self, name):
        from http.cookies import SimpleCookie
        try:
            c = SimpleCookie(self.headers.get("Cookie") or "")
            return c[name].value if name in c else ""
        except Exception:
            return ""

    def _given(self):
        """The key the request carries: X-Token, else ?t= (media and the event stream), else the window's cookie."""
        return self.headers.get("X-Token") or urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("t", [""])[0] \
            or self._cookie(WINDOW_COOKIE)

    def _authorized(self):
        got = self._given()
        return bool(got and self.token) and hmac.compare_digest(got.encode(), self.token.encode())

    def _who(self):
        """-> (caller class, who) for infra/routes.py."""
        return ("window", "")

    def _host_ok(self):
        """The window's server answers only to its own address (a web page can't rename itself 127.0.0.1)."""
        port = self.server.server_address[1]
        return (self.headers.get("Host") or "") in (f"127.0.0.1:{port}", f"localhost:{port}")

    def _origin_ok(self):
        o = self.headers.get("Origin")
        return not o or o == f"http://{self.headers.get('Host') or ''}"

    def _drain(self):
        """Reads a refused request's body (on a kept-alive connection it would otherwise be read as the start of the
        next request); a big one closes the connection instead."""
        n = int(self.headers.get("Content-Length") or 0)
        if n > MAX_BODY:
            self.close_connection = True
        elif n:
            self.rfile.read(n)

    def _refuse(self, code=403, msg="forbidden"):
        self._drain()
        return self._send(code, json.dumps({"error": msg}))

    def do_POST(self):
        path = urllib.parse.urlsplit(self.path).path
        if not (self._host_ok() and self._origin_ok() and self._authorized()):
            return self._refuse()
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return self._refuse(400, "bad length")
        who = self._who()
        if path == "/upload":
            name = urllib.parse.unquote(self.headers.get("X-Name") or "upload.apkg")
            try:
                tok = self.api.uploads.receive(self.rfile, length, name, who)
            except TooBig as e:
                self.close_connection = True
                return self._send(413, json.dumps({"error": f"too big: {e}"}))
            except ValueError as e:
                self.close_connection = True
                return self._send(400, json.dumps({"error": str(e)}))
            return self._send(200, json.dumps({"token": tok}))
        if length > MAX_BODY:
            return self._refuse(413, "too big")
        raw = self.rfile.read(length) if length else b""
        if not path.startswith("/api/"):
            return self._send(404, '{"error":"not found"}')
        name = path[5:]
        if not ROUTES.allowed(name, who[0]):  # only listed calls, for the classes they list
            return self._send(404 if name not in ROUTES.table else 403, json.dumps({"error": f"no method {name}"}))
        fn = getattr(self.api, name)
        try:
            args = json.loads(raw or b"{}")
            rt.check_args(args)
        except ValueError as e:
            return self._send(400, json.dumps({"ok": False, "error": f"bad arguments: {e}"}))
        rt.set_caller(*who)
        try:
            t0 = time.time()
            result = fn(**args)
            if time.time() - t0 > 0.5:  # in the log, to find what makes a page slow to open
                print(f"slow: {name} {time.time() - t0:.2f}s")
            self._send(200, json.dumps({"ok": True, "result": result}, ensure_ascii=False, default=str))
        except UserError as e:
            self._send(200, json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False))
        except TypeError as e:
            self._send(200, json.dumps({"ok": False, "error": plain(e), "detail": f"TypeError: {e}"}, ensure_ascii=False))
        except Exception as e:
            traceback.print_exc()
            self._send(200, json.dumps({"ok": False, "error": plain(e), "detail": f"{type(e).__name__}: {e}"}, ensure_ascii=False))
        finally:
            rt.clear_caller()

    def _media_ok(self, kind):
        return self._authorized()

    def do_GET(self):
        parts = urllib.parse.urlsplit(self.path)
        path = urllib.parse.unquote(parts.path)
        if not self._host_ok():
            return self._send(403, "forbidden", "text/plain")
        if path == "/events":
            if not self._authorized():
                return self._send(403, "forbidden", "text/plain")
            return self._events()
        if path.startswith("/media/"):
            kind, _, name = path[7:].partition("/")
            if not self._media_ok(kind):
                return self._send(403, "forbidden", "text/plain")
            if kind == "local":
                path = self.api.local_files.get(name.split(".")[0])
                return self._file(Path(path)) if path else self._send(404, "not found", "text/plain")
            if kind in ("mix", "iosv"):  # iPhones: one file with everything in it (features/karaoke/ios.py)
                path = self.api._mix_file(name) if kind == "mix" else self.api._ios_video(name)
                return self._file(path) if path else self._send(404, "not found", "text/plain")
            base = {"audio": AUDIO, "clips": CLIPS, "covers": COVERS, "videos": vid.VIDEOS, "sources": vid.SOURCES, "fonts": FONTS_DIR,
                    "frames": vid.FRAMES, "karaoke": KARAOKE_DIR, "takes": TAKES_DIR}.get(kind)
            target = inside(base, name) if base else None
            return self._file(target) if target else self._send(404, "not found", "text/plain")
        if path in ("", "/"):
            path = "/index.html"
        target = (WEB / path.lstrip("/")).resolve()
        if WEB.resolve() not in target.parents or not target.is_file():
            return self._send(404, "not found", "text/plain")
        if path == "/index.html" and self._authorized() and not self._cookie(WINDOW_COOKIE) and type(self) is Handler:
            self._extra = {"Set-Cookie": f"{WINDOW_COOKIE}={self.token}; Path=/; SameSite=Strict; HttpOnly"}  # for media in tags
        return self._file(target)

    def _file(self, p):
        if not p.is_file():
            return self._send(404, "not found", "text/plain")
        size = p.stat().st_size
        ctype = {".svg": "image/svg+xml", ".flac": "audio/flac"}.get(p.suffix) or mimetypes.guess_type(str(p))[0] or "application/octet-stream"  # Windows may not know .svg
        if p.suffix in (".js", ".css", ".html"):
            ctype += "; charset=utf-8"
        if p.suffix == ".webm":
            ctype = "video/webm" if "/sources/" in self.path or "/local/" in self.path else "audio/webm"
        if p.suffix.lower() in (".mp4", ".m4v"):
            ctype = "video/mp4"
        rng = self.headers.get("Range")
        start, end = 0, size - 1
        if rng:
            m = re.match(r"bytes=(\d*)-(\d*)", rng)
            if m:
                if m.group(1):
                    start = int(m.group(1))
                    end = int(m.group(2)) if m.group(2) else size - 1
                else:
                    start = max(0, size - int(m.group(2) or 0))
                end = min(end, size - 1)
        length = max(0, end - start + 1)
        try:  # opened before the answer starts: once its length is announced, a file that can't be read leaves the reader waiting
            f = open(p, "rb")
        except OSError:
            return self._send(503, "busy", "text/plain")
        self.send_response(206 if rng else 200)
        self.send_header("Content-Type", ctype)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(length))
        if rng:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.send_header("Cache-Control", "no-cache")
        for k, v in (getattr(self, "_extra", None) or {}).items():
            self.send_header(k, v)
        self._extra = None
        self.end_headers()
        try:
            with f:
                f.seek(start)
                left = length
                while left > 0:
                    chunk = f.read(min(1 << 16, left))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    left -= len(chunk)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass

    def _events(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "keep-alive")
        self.end_headers()
        q = self.api.events.subscribe()
        try:
            self.wfile.write(b": hi\n\n")
            self.wfile.flush()
            while True:
                try:
                    msg = q.get(timeout=15)
                    self.wfile.write(f"data: {msg}\n\n".encode("utf-8"))
                except queue.Empty:
                    self.wfile.write(b": ping\n\n")
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass
        finally:
            self.api.events.unsubscribe(q)


def inside(base, name):
    """base/name if it is a file name inside base (no folders, no way out of it), else None."""
    if not name or "/" in name or "\\" in name or name.startswith(".") or "\0" in name or ":" in name:
        return None
    try:
        p = (base / name).resolve()
        return p if p.parent == base.resolve() else None
    except (OSError, ValueError):
        return None


class LocalServer(ThreadingHTTPServer):
    def server_bind(self):
        # the standard one looks up the computer's network name, which on a Mac can ask to search the local network
        import socketserver
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]


from features.party.lan import PartyLan  # noqa: E402 (needs nothing from here)

# ====================================================================== phones on the same Wi-Fi
# Settings › Your phone (features/phone). A second server on the local network: it answers only local addresses, a
# phone must have been paired (its own key, sent like the window's token), and it reaches only the calls the features
# list for phones (FEATURE phone=[...]; infra/routes.py). Party guests reach only the party's calls and the covers.


class LanHandler(PartyLan, Handler):  # (PartyLan: KM remote's guests, features/party/lan.py)
    def _local(self):
        import ipaddress
        try:
            a = ipaddress.ip_address(self.client_address[0].split("%")[0])
            a = getattr(a, "ipv4_mapped", None) or a
            return a.is_private or a.is_loopback or a.is_link_local
        except ValueError:
            return False

    COOKIE = "km_key"

    def _cookie_key(self):
        return self._cookie(self.COOKIE)

    def _key(self):
        """A phone's key: sent by the page (X-Token, or ?t= for media), else the cookie the phone got when it joined, so
        it stays joined when the browser forgets the page's storage or reloads it differently ("desktop site")."""
        return self.headers.get("X-Token") or urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("t", [""])[0] \
            or self._cookie_key()

    def _send(self, code, body, ctype="application/json; charset=utf-8", extra=None):
        key = getattr(self, "_give_cookie", None)
        if key:  # the key as a cookie too (a year; only this site, and not readable by scripts)
            self._give_cookie = None
            extra = {**(extra or {}), "Set-Cookie": f"{self.COOKIE}={key}; Max-Age=31536000; Path=/; SameSite=Strict; HttpOnly"}
        return super()._send(code, body, ctype, extra)

    def _device(self):
        return self.api._phone_device(self._key())

    def _authorized(self):
        return self._device() is not None

    def _who(self):
        d = self._device()
        return ("phone", str(d.get("id") or "")) if d is not None else ("none", "")

    def _host_ok(self):
        """Phones use the computer's address (an IP address): a name in Host is a web page trying to rebind."""
        import ipaddress
        host = (self.headers.get("Host") or "").rsplit(":", 1)[0].strip("[]")
        try:
            ipaddress.ip_address(host)
            return True
        except ValueError:
            return False

    def _media_ok(self, kind):
        return self._authorized() or (kind == "covers" and bool(self.api._party_guest(self._party_key())))

    def do_GET(self):
        if not self._local():
            return self._send(403, "forbidden", "text/plain")
        return super().do_GET()

    def do_POST(self):
        if not self._local() or not self._host_ok() or not self._origin_ok():
            self._drain()
            return self._send(403, '{"error":"forbidden"}')
        path = urllib.parse.urlsplit(self.path).path
        if path == "/party/join" or path.startswith("/party/api/"):
            return self._party(path)
        if path == "/pair":  # a phone that scanned the QR code: its code for a key of its own
            length = int(self.headers.get("Content-Length") or 0)
            if length > 4096:
                return self._refuse(413, "too big")
            try:
                body = json.loads(self.rfile.read(length) if length else b"{}")
            except ValueError:
                body = {}
            if self._authorized():  # already joined (the QR code's link opened again): keep the key it has
                self._give_cookie = self._key() if not self._cookie_key() else None
                return self._send(200, json.dumps({"token": self._key(), "joined": True}))
            token = self.api._phone_join(body.get("code"), body.get("name"))
            self._give_cookie = token
            return self._send(200 if token else 403, json.dumps({"token": token} if token else {"error": "This code is used or too old. Show a new one on the computer."}))
        if not self._cookie_key() and self._authorized():  # joined before the cookie existed: give it now
            self._give_cookie = self._key()
        return super().do_POST()


def lan_server(api, port):
    """The phones' server on every address of this computer, on port (or the next free one of the 10 after it)."""
    LanHandler.api = api
    last = None
    for p in range(port, port + 10):
        try:
            srv = LocalServer(("0.0.0.0", p), LanHandler)
            srv.daemon_threads = True
            threading.Thread(target=srv.serve_forever, daemon=True, name="phones").start()
            print(f"phones: serving on port {p}")
            return srv
        except OSError as e:
            last = e
    raise last


def apply_restore():
    """A backup chosen in Settings is put in place when the app starts, before the library opens. What was there
    is kept aside in data/before-restore-<date>, in case."""
    if not (RESTORE / "library.db").exists():
        return
    aside = DATA / f"before-restore-{time.strftime('%Y%m%d-%H%M%S')}"
    aside.mkdir(parents=True, exist_ok=True)
    for name in ("library.db", "library.db-wal", "library.db-shm", "settings.json"):
        if (DATA / name).exists():
            fs.move(DATA / name, aside / name)
    from features.backup.api import BackupApi
    for src in RESTORE.rglob("*"):
        rel = src.relative_to(RESTORE).as_posix()
        if src.is_file() and rel != "manifest.json" and BackupApi._restore_target(rel):  # only what a backup holds (F35)
            dst = DATA / src.relative_to(RESTORE)
            dst.parent.mkdir(parents=True, exist_ok=True)
            fs.move(src, dst)
    fs.delete(RESTORE)
    print("restored a backup; the previous library is in", aside)


UNINSTALL_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall"


def fix_install():
    """Windows: the uninstall entry and the shortcuts follow the app's folder and name. After the folder was moved or
    renamed (or the app took its new name), they're pointed at where it is now; shortcuts the person deleted stay deleted."""
    if sys.platform != "win32":
        return
    exe = next((ROOT / f"{n}.exe" for n in (SLUG, *OLD_NAMES) if (ROOT / f"{n}.exe").exists()), None)
    if not exe:
        return  # not an installed copy
    import winreg
    try:
        k = winreg.CreateKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY + "\\" + SLUG)
        try:
            where = winreg.QueryValueEx(k, "InstallLocation")[0]
        except OSError:
            where = ""
        if os.path.normcase(where.rstrip("\\")) != os.path.normcase(str(ROOT)):
            for name, value in (("DisplayName", NAME), ("DisplayVersion", VERSION), ("Publisher", PUBLISHER),
                                ("URLInfoAbout", f"https://github.com/{GITHUB_REPO}"), ("DisplayIcon", str(ROOT / "icon.ico")),
                                ("InstallLocation", str(ROOT)), ("UninstallString", f'"{ROOT / "Uninstall.exe"}"')):
                winreg.SetValueEx(k, name, 0, winreg.REG_SZ, value)
            for name in ("NoModify", "NoRepair"):
                winreg.SetValueEx(k, name, 0, winreg.REG_DWORD, 1)
            print("install: uninstall entry now points at", ROOT)
        winreg.CloseKey(k)
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY + r"\Lyricards")  # the former name's entry
        except OSError:
            pass
    except Exception:
        traceback.print_exc()
    # shortcuts (Desktop and Start menu, wherever Windows keeps them): Lyricards.lnk becomes Kashimochi.lnk, and one
    # pointing at the old place points here
    ps = r"""
$root = $env:K_ROOT; $exe = $env:K_EXE; $sh = New-Object -ComObject WScript.Shell
foreach ($dir in @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs'))) {
  $old = Join-Path $dir 'Lyricards.lnk'; $new = Join-Path $dir 'Kashimochi.lnk'
  if (-not ((Test-Path $old) -or (Test-Path $new))) { continue }
  if ((Test-Path $new) -and -not (Test-Path $old) -and ($sh.CreateShortcut($new).TargetPath -eq $exe)) { continue }
  Remove-Item $old -ErrorAction SilentlyContinue
  $l = $sh.CreateShortcut($new); $l.TargetPath = $exe; $l.WorkingDirectory = $root; $l.IconLocation = "$root\icon.ico,0"; $l.Save()
  Write-Output "shortcut: $new"
}
"""
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps], capture_output=True,
                           text=True, timeout=60, creationflags=NO_WINDOW, stdin=subprocess.DEVNULL,
                           env={**os.environ, "K_ROOT": str(ROOT), "K_EXE": str(exe)})
        if r.stdout.strip():
            print("install:", r.stdout.strip())
    except Exception:
        traceback.print_exc()


def start(port=0, hooks=None, token=None):
    DATA.mkdir(parents=True, exist_ok=True)
    fs.init(DATA)  # deletes what couldn't be deleted last time (files still in use)
    ops.init(DATA)
    try:
        apply_restore()
    except Exception:
        traceback.print_exc()
    threading.Thread(target=fix_install, daemon=True).start()
    api = Api(hooks)
    Handler.api = api
    Handler.token = token or secrets.token_urlsafe(16)
    server = LocalServer(("127.0.0.1", port), Handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    threading.Thread(target=api._cleanup_voice_tries, daemon=True).start()
    threading.Thread(target=api._repair_missing, daemon=True).start()
    if api.settings.get("phone_on"):  # Settings › Your phone was left on
        threading.Thread(target=api.phone_status, daemon=True).start()
    t = threading.Timer(20, api.meanings_get)  # meaning dictionaries missing for the language learnt from
    t.daemon = True
    t.start()
    return server, api, Handler.token


if __name__ == "__main__":  # development: python server.py [port]
    srv, api, tok = start(int(sys.argv[1]) if len(sys.argv) > 1 else 8790, token="dev")
    print(f"http://127.0.0.1:{srv.server_address[1]}/?t={tok}", flush=True)
    while True:
        time.sleep(3600)
