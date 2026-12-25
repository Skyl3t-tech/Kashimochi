"""The app's two web servers (moved out of server.py): the window's (Handler, on 127.0.0.1) and the phones' on the
home network (LanHandler). Who may call what: infra/routes.py and docs/security.md.
  POST /api/<name>   JSON in, JSON out: only the calls the features list (infra/routes.py), for the caller's class
  POST /upload       a file, written in pieces into data/incoming/; returns a token (infra/uploads.py)
  GET  /events       server-sent events: job progress and changes
  GET  /media/...    audio, clips and covers (with seeking)
  GET  /...          the window itself (web/: the app's own open code, the only thing served without the token)
Every call, upload, event stream and media file needs the window's token (or a paired phone's key on the phones'
server): in the X-Token header, ?t= in the address, or the cookie set when the window opens.
"""
import hmac
import json
import mimetypes
import queue
import re
import sys
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import features
import video as vid
from features.party.lan import PartyLan
from infra import log
from infra import routes as rt
from infra.errors import UserError
from infra.plain import plain, plain_code
from infra.uploads import TooBig
from paths import AUDIO, CLIPS, COVERS, FONTS_DIR, KARAOKE_DIR, TAKES_DIR, WEB


# ====================================================================== HTTP
# the server's own calls (the rest are the features'): the window only
SERVER_FEATURE = dict(name="window", routes=["open_url", "pick_folder", "show_in_folder", "window_fullscreen"])
ROUTES = rt.Routes(features.MANIFESTS + [SERVER_FEATURE])
MAX_BODY = 64 << 20  # a call's JSON (a Studio project is the biggest); files go through /upload
WINDOW_COOKIE = "km_t"


# the window's pages run only the app's own scripts (no inline scripts, no eval): one text that missed esc() can't run
# code (review, 20 Dec). Inline styles stay allowed (style="" is used throughout); pictures may come from the web
# (music video thumbnails); sound, video and fonts from the app's server or made in the window (blob:).
CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob: https:; "
       "media-src 'self' blob: data:; font-src 'self' data: blob:; connect-src 'self'; worker-src 'self' blob:; "
       "object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")

# A player (<audio>, <video>) that asks for "the rest of the file" gets this much at a time. Given the whole file, it
# reads what it needs and leaves the answer half read, which keeps one of the window's six connections busy: a song with
# its video, music and voice and the one before it used them all, and every page waited (V, 24 Dec: "stuck on a song page").
# Only for Chromium's players (Windows, Android), which this was tried with; a Mac's and an iPhone's name their own parts.
PLAYER_PART = 2 << 20


class Handler(BaseHTTPRequestHandler):
    api = None  # server.Api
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
        try:
            self.end_headers()
            self.wfile.write(data)
        except ConnectionError:  # the window closed the connection first (a page left, a reload): nothing to answer
            self.close_connection = True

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

    def _length(self):
        """The request's Content-Length, or -1 when it isn't a whole number of 0 or more (refused before any read:
        review, 20 Dec)."""
        v = (self.headers.get("Content-Length") or "0").strip()
        return int(v) if v.isdigit() else -1

    def _drain(self):
        """Reads a refused request's body (on a kept-alive connection it would otherwise be read as the start of the
        next request); a big one, or one with a length that isn't a number, closes the connection instead."""
        n = self._length()
        if n < 0 or n > MAX_BODY:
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
        length = self._length()
        if length < 0:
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
                log.say("slow", f"{name} {time.time() - t0:.2f}s")
            self._send(200, json.dumps({"ok": True, "result": result}, ensure_ascii=False, default=str))
        except UserError as e:  # the code, when it has one, lets the window explain it (F31, docs/errors.md)
            self._send(200, json.dumps({"ok": False, "error": str(e), **({"code": e.code} if e.code else {})}, ensure_ascii=False))
        except TypeError as e:
            self._send(200, json.dumps({"ok": False, "error": plain(e), "code": plain_code(e), "detail": f"TypeError: {e}"},
                                       ensure_ascii=False))
        except Exception as e:
            log.error("server", f"{name} failed")
            self._send(200, json.dumps({"ok": False, "error": plain(e), "code": plain_code(e),
                                        "detail": f"{type(e).__name__}: {e}"}, ensure_ascii=False))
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
            since = urllib.parse.parse_qs(parts.query).get("since", [""])[0]
            return self._events(int(since) if since.isdigit() else None)
        if path.startswith("/media/"):
            kind, _, name = path[7:].partition("/")
            if not self._media_ok(kind):
                return self._send(403, "forbidden", "text/plain")
            if kind == "own":  # a song's own file left where it is (features/files, F01): only that song's file
                sid, _, which = name.partition("/")
                path = self.api.own_media(sid, which.split(".")[0])
                return self._file(path) if path else self._send(404, "not found", "text/plain")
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
        if p.suffix == ".html":
            self._extra = {**(getattr(self, "_extra", None) or {}), "Content-Security-Policy": CSP}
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
                if m.group(1) and not m.group(2) and self.headers.get("Sec-Fetch-Dest") in ("audio", "video") and "Chrome/" in self.headers.get("User-Agent", ""):
                    end = min(end, start + PLAYER_PART - 1)  # a player asks for the next part when it needs it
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
        left = length
        try:
            with f:
                f.seek(start)
                while left > 0:
                    chunk = f.read(min(1 << 16, left))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    left -= len(chunk)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass
        except OSError as e:  # the file can't be read any more (its drive went away): the answer ends short
            log.say("files", f"{p.name}: reading it stopped: {type(e).__name__}: {e}")
        if left:
            self.close_connection = True

    def _events(self, since=None):
        """Each event with its number (id:), so a window that reconnects asks for what it missed (F30)."""
        from infra.events import MISSED
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "keep-alive")
        self.end_headers()
        q = self.api.events.listen(since)
        try:
            self.wfile.write(b": hi\n\n")
            self.wfile.flush()
            while not q.overflowed:  # (a window that stopped reading is let go: it reconnects with since=)
                try:
                    n, msg = q.get(timeout=15)
                    self.wfile.write(f"id: {n}\ndata: {msg or MISSED}\n\n".encode("utf-8"))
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
    allow_reuse_address = sys.platform != "win32"  # (Windows: it would let two copies listen at the same address)

    def server_bind(self):
        # the standard one looks up the computer's network name, which on a Mac can ask to search the local network
        import socketserver
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]

    def handle_error(self, request, client_address):
        """A window or phone that hangs up mid-request is normal (a page left, a song skipped): it doesn't fill the log."""
        if not isinstance(sys.exc_info()[1], (ConnectionResetError, BrokenPipeError, ConnectionAbortedError)):
            super().handle_error(request, client_address)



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
        path = urllib.parse.urlsplit(self.path).path
        if path.startswith("/xfer/"):  # computer → phone app (features/transfer): a file by its number in the manifest
            if not (self._host_ok() and self._authorized()):
                return self._send(403, "forbidden", "text/plain")
            xid, _, n = path[6:].partition("/")
            f = self.api._transfer_file(xid, n) if n.isdigit() else None
            if not f:
                # 503: in the list, but it can't be read right now (its drive went away): the phone tries again
                return self._send(503 if n.isdigit() and self.api._transfer_listed(xid, n) else 404, "not found", "text/plain")
            self._file(f)
            return self.api._transfer_sent(f.stat().st_size)
        return super().do_GET()

    def do_POST(self):
        if not self._local() or not self._host_ok() or not self._origin_ok():
            self._drain()
            return self._send(403, '{"error":"forbidden"}')
        path = urllib.parse.urlsplit(self.path).path
        if path == "/party/join" or path.startswith("/party/api/"):
            return self._party(path)
        if path == "/pair":  # a phone that scanned the QR code: its code for a key of its own
            length = self._length()
            if length < 0 or length > 4096:
                return self._refuse(413, "too big")
            try:
                body = json.loads(self.rfile.read(length) if length else b"{}")
            except ValueError:
                body = {}
            if self._authorized():  # already joined (the QR code's link opened again): keep the key it has
                self._give_cookie = self._key() if not self._cookie_key() else None
                return self._send(200, json.dumps({"token": self._key(), "joined": True}))
            token = self.api._phone_join(body.get("code"), body.get("name"), body.get("app"))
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
            log.say("phones", f"serving on port {p}")
            return srv
        except OSError as e:
            last = e
    raise last
