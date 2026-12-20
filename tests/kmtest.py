"""Shared helpers for the tests: the real app server on a free port, and a paired phone. Imported after run.py set
the data folder (or by a test file run alone, which then sets it itself)."""
import http.client
import json
import os
import secrets
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("KM_TESTS", "1")  # (never the computer's real credential store: app/keystore.py)
if "LYRICARDS_DATA" not in os.environ:  # a test file run on its own: python tests/test_x.py
    _tmp = Path(tempfile.mkdtemp(prefix="km-tests-"))
    os.environ["LYRICARDS_DATA"] = str(_tmp / "data")
    os.environ["LYRICARDS_MODELS"] = str(_tmp / "models")
for _p in (str(ROOT / "app"), str(Path(__file__).resolve().parent)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

_APP = {}


def app():
    """One app server for the whole run (the Api starts worker threads, so it's made once): (server, api, token)."""
    if not _APP:
        import server
        srv, api, token = server.start(port=0, token="window-" + secrets.token_hex(8))
        _APP.update(srv=srv, api=api, token=token, port=srv.server_address[1])
    return _APP["srv"], _APP["api"], _APP["token"]


def phone_server():
    """The phones' server (Wi-Fi) for the same Api, and a paired phone's key."""
    if "lan" not in _APP:
        import server
        from features.phone.api import key_hash
        _, api, _ = app()
        lan = server.lan_server(api, 47900 + secrets.randbelow(80))
        key = secrets.token_urlsafe(24)
        devs = list(api.settings.get("phone_devices") or [])
        devs.append({"id": "testphone", "name": "Test phone", "key": key_hash(key), "added": time.time(), "seen": time.time()})
        api.settings.update({"phone_devices": devs})
        _APP.update(lan=lan, lan_port=lan.server_address[1], phone_key=key)
    return _APP["lan_port"], _APP["phone_key"]


def request(port, method, path, body=None, headers=None, raw=False):
    """-> (status, parsed JSON or bytes, headers)."""
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
    data = body if isinstance(body, (bytes, type(None))) else json.dumps(body).encode()
    h = {"Host": f"127.0.0.1:{port}", **(headers or {})}
    if data is not None:
        h.setdefault("Content-Type", "application/json")
    c.request(method, path, body=data, headers=h)
    r = c.getresponse()
    out = r.read()
    c.close()
    if not raw:
        try:
            out = json.loads(out)
        except ValueError:
            pass
    return r.status, out, dict(r.getheaders())


def window_call(name, args=None, token=None):
    srv, api, tok = app()
    return request(_APP["port"], "POST", f"/api/{name}", args or {}, {"X-Token": tok if token is None else token})


def phone_call(name, args=None):
    port, key = phone_server()
    return request(port, "POST", f"/api/{name}", args or {}, {"X-Token": key})


def window_port():
    app()
    return _APP["port"]


def japanese_tokenizer():
    """True when a Japanese tokenizer can be loaded here (fugashi with its dictionary, else Janome); tests that analyse
    Japanese are skipped without one, rather than erroring (review, 20 Dec)."""
    for mods in (("fugashi", "unidic_lite"), ("janome.tokenizer",)):
        try:
            for m in mods:
                __import__(m)
            return True
        except ImportError:
            continue
    return False
