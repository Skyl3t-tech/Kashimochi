"""KM remote's guests on the phones' server (mixed into server.LanHandler): a guest's key, sent by the remote's page or
as its cookie, reaches only the remote's own calls (/party/join, /party/api/<call>) and the songs' covers, and ends
with the party. Everything a guest asks goes through PartyApi.party_call, with the name tag the computer knows."""
import json
import traceback

from infra.errors import UserError


class PartyLan:
    PARTY_COOKIE = "km_party"

    def _party_key(self):
        from http.cookies import SimpleCookie
        k = self.headers.get("X-Party") or ""
        if not k:
            try:
                c = SimpleCookie(self.headers.get("Cookie") or "")
                k = c[self.PARTY_COOKIE].value if self.PARTY_COOKIE in c else ""
            except Exception:
                k = ""
        return k

    def _party(self, path):
        length = int(self.headers.get("Content-Length") or 0)
        if length > 65536:  # a guest's call is a few words
            self._drain()
            return self._send(413, json.dumps({"ok": False, "error": "too big"}))
        try:
            body = json.loads(self.rfile.read(length) if length else b"{}")
        except ValueError:
            body = {}
        if path == "/party/join":
            key = self.api._party_join(body.get("code"), body.get("name"))
            if not key:
                return self._send(403, json.dumps({"ok": False, "error": "This party has ended, or the code isn't right."}))
            return self._send(200, json.dumps({"ok": True, "key": key}), extra={
                "Set-Cookie": f"{self.PARTY_COOKIE}={key}; Path=/; SameSite=Strict; HttpOnly"})  # (until the browser closes)
        try:
            result = self.api.party_call(self._party_key(), path[len("/party/api/"):], body)
            return self._send(200, json.dumps({"ok": True, "result": result}, ensure_ascii=False, default=str))
        except UserError as e:
            return self._send(200, json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False))
        except Exception:
            traceback.print_exc()
            return self._send(200, json.dumps({"ok": False, "error": "Something went wrong on the computer."}))

