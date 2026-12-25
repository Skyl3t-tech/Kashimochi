"""DeepL translations of whole lines, with the lines around them as context.
Free keys end in ':fx' and use api-free.deepl.com; paid keys use api.deepl.com."""
import json
import urllib.error
import urllib.request

from appname import USER_AGENT

TARGETS = {"EN-US": "English", "EN-GB": "English (UK)", "FR": "French", "ES": "Spanish", "JA": "Japanese", "KO": "Korean",
           "ZH-HANS": "Chinese (Simplified)", "ZH-HANT": "Chinese (Traditional)"}
SOURCE = {"ko": "KO", "ja": "JA", "zh": "ZH", "en": "EN"}


class DeepLError(Exception):
    pass


class DeepL:
    def __init__(self, key):
        self.key = (key or "").strip()
        host = "api-free.deepl.com" if self.key.endswith(":fx") else "api.deepl.com"
        self.base = f"https://{host}/v2"

    def _req(self, path, body=None):
        if not self.key:
            raise DeepLError("Add your DeepL API key in Settings first.")
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, method="POST" if data else "GET",
                                     headers={"Authorization": f"DeepL-Auth-Key {self.key}", "Content-Type": "application/json",
                                              "User-Agent": f"{USER_AGENT}/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            if e.code == 403:
                raise DeepLError("DeepL turned down the API key. Check it in Settings.")
            if e.code == 456:
                raise DeepLError("This month's DeepL allowance is used up. It resets at the start of your next billing period.")
            if e.code == 429:
                raise DeepLError("DeepL is busy right now. Try again in a minute.")
            raise DeepLError(f"DeepL answered with an error ({e.code}).")
        except OSError:
            raise DeepLError("Couldn't reach DeepL. Check your internet connection.")

    def usage(self):
        u = self._req("/usage")
        return {"used": u.get("character_count", 0), "limit": u.get("character_limit", 0)}

    def translate(self, lines, source, target, context=""):
        """Translations of the lines, in order. Sent 50 at a time; the whole text goes along as context."""
        out = []
        for i in range(0, len(lines), 50):
            body = {"text": lines[i:i + 50], "target_lang": target, "preserve_formatting": True}
            if SOURCE.get(source):
                body["source_lang"] = SOURCE[source]
            if context:
                body["context"] = context[:4000]
            res = self._req("/translate", body)
            out += [t.get("text", "") for t in res.get("translations", [])]
        return out
