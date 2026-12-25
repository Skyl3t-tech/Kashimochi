"""Your phone (see __init__.py): the window's API methods (/api/<name>), mixed into server.Api. The computer's own
window only: the phones' server (httpd.LanHandler) refuses these."""
import hashlib
import secrets
import socket
import threading
import time

from infra.errors import UserError

PAIR_SECS = 300
CODE_CHARS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O, 1/I/L: easy to read and type
TRIES = 10  # wrong codes before the code shown stops working (a new one has to be shown)


def new_code():
    c = "".join(secrets.choice(CODE_CHARS) for _ in range(8))
    return f"{c[:4]}-{c[4:]}"


def same_code(typed, code):
    norm = lambda s: "".join(ch for ch in str(s or "").upper() if ch.isalnum())
    return secrets.compare_digest(norm(typed), norm(code))


def key_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def lan_addresses(max_age=20, refresh=False):
    """This computer's addresses on the local network, the most likely home-network one first (net.py: Wi-Fi and
    Ethernet before VPN and virtual adapters, task #64). If the adapters can't be listed: the address with the
    default route first, as before.
    max_age, refresh: net.interfaces()'s, for a caller that asks again and again."""
    from . import net
    ranked = net.rank(net.interfaces(max_age, refresh))
    found = []
    try:  # no packet is sent: this only asks which address would be used
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        found.append(s.getsockname()[0])
        s.close()
    except OSError:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            found.append(info[4][0])
    except OSError:
        pass
    return list(dict.fromkeys(ranked + [a for a in found if net.private(a)]))


_JOIN = threading.Lock()


class PhoneApi:
    _lan = None
    _pair = None
    _lan_lock = threading.Lock()

    def _lan_up(self, on):
        """Start or stop the phones' server (httpd.lan_server). The port stays the same, so a phone's bookmark works."""
        with self._lan_lock:
            if on and not self._lan:
                import server as S  # the module that runs the app
                self._lan = S.lan_server(self, int(self.settings.get("phone_port") or 47280))
            elif not on and self._lan:
                srv, self._lan = self._lan, None
                threading.Thread(target=srv.shutdown, daemon=True).start()
                srv.server_close()

    def phone_status(self):
        if self.settings.get("phone_on") and not self._lan:
            try:
                self._lan_up(True)
            except OSError as e:
                return {"on": True, "error": str(e), "devices": self._devices()}
        port = self._lan.server_address[1] if self._lan else int(self.settings.get("phone_port") or 47280)
        out = {"on": bool(self._lan), "port": port, "urls": [f"http://{a}:{port}/" for a in lan_addresses()], "devices": self._devices()}
        if self._pair and self._pair["until"] > time.time() and self._lan:
            out["pair"] = {"code": self._pair["code"], "left": int(self._pair["until"] - time.time()),
                           "urls": [f"{u}?pair={self._pair['code']}" for u in out["urls"]]}
        return out

    def _devices(self):
        return [{k: d.get(k) for k in ("id", "name", "added", "seen")} for d in self.settings.get("phone_devices") or []]

    def phone_set(self, on):
        self.settings.update({"phone_on": bool(on)})
        try:
            self._lan_up(bool(on) or self._party_on())  # (a karaoke party keeps it: features/party)
        except OSError as e:
            self.settings.update({"phone_on": False})
            raise UserError(f"Couldn't open the connection for phones: {e}")
        return self.phone_status()

    def phone_pair(self):
        """A new pairing code (in the QR code), good for 5 minutes and for one phone."""
        if not self._lan:
            raise UserError("Turn on Use on your phone first.")
        self._pair = {"code": new_code(), "until": time.time() + PAIR_SECS, "wrong": 0}
        return self.phone_status()

    def phone_forget(self, id):
        self.settings.update({"phone_devices": [d for d in self.settings.get("phone_devices") or [] if d.get("id") != id]})
        return self.phone_status()

    # ---- used by httpd.LanHandler ----
    def _phone_join(self, code, name, app=None):
        with _JOIN:  # two phones sending the code at the same instant: only the first gets a key (review, 20 Dec)
            return self._phone_join_one(code, name, app)

    def _phone_join_one(self, code, name, app=None):
        p = self._pair
        if not p or p["until"] < time.time():
            return None
        if not same_code(code, p["code"]):  # typed by hand (or a wrong link): a few tries, then a new code is needed
            p["wrong"] = p.get("wrong", 0) + 1
            if p["wrong"] >= TRIES:
                self._pair = None
            return None
        self._pair = None  # one phone per code
        token = secrets.token_urlsafe(24)
        devs = list(self.settings.get("phone_devices") or [])
        new = {"id": secrets.token_hex(4), "name": str(name or "Phone")[:60], "key": key_hash(token),
               "added": time.time(), "seen": time.time()}
        if isinstance(app, str) and 8 <= len(app) <= 64:  # the phone app says which phone it is: paired again, it takes
            new["app"] = key_hash(app)  # its old place in the list (V, 22 Dec: each try added a phone)
            devs = [d for d in devs if d.get("app") != new["app"]]
        devs.append(new)
        self.settings.update({"phone_devices": devs})
        self.events.emit("phone")
        return token

    def _phone_device(self, token):
        """The paired phone with this key, or None (and notes when it was last seen, at most once a minute)."""
        if not token:
            return None
        h = key_hash(token)
        devs = self.settings.get("phone_devices") or []
        for d in devs:
            if secrets.compare_digest(d.get("key", ""), h):
                if time.time() - (d.get("seen") or 0) > 60:
                    d["seen"] = time.time()
                    self.settings.update({"phone_devices": devs})
                return d
        return None
