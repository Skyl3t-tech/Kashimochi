"""Microsoft Translator (Azure, 2 million free characters a month) and a local AI model through
Ollama (free, runs on this PC). Both turn whole lines into English or French."""
import json
import re
import time
import urllib.error
import urllib.request

LANG_NAMES = {"ko": "Korean", "ja": "Japanese", "zh": "Chinese", "en": "English", "fr": "French", "es": "Spanish",
              "zh-Hans": "Simplified Chinese", "zh-Hant": "Traditional Chinese"}
MS_SOURCE = {"ko": "ko", "ja": "ja", "zh": "zh-Hans", "en": "en"}


class TranslateError(Exception):
    pass


def _post(url, body, headers, timeout=120):
    req = urllib.request.Request(url, json.dumps(body).encode("utf-8"), {"Content-Type": "application/json; charset=UTF-8", **headers})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read() or b"null")


class Microsoft:
    URL = "https://api.cognitive.microsofttranslator.com/translate?api-version=3.0"

    def __init__(self, key, region=""):
        self.key, self.region = (key or "").strip(), (region or "").strip()

    def translate(self, lines, source, target):
        if not self.key:
            raise TranslateError("Add your Microsoft Translator key in Settings first.")
        url = self.URL + f"&to={target}" + (f"&from={MS_SOURCE[source]}" if source in MS_SOURCE else "")
        headers = {"Ocp-Apim-Subscription-Key": self.key}
        if self.region and self.region.lower() != "global":
            headers["Ocp-Apim-Subscription-Region"] = self.region
        out, batch, size = [], [], 0
        for line in lines + [None]:  # batches of up to 100 lines / 10,000 characters
            if line is None or len(batch) >= 100 or size + len(line) > 10000:
                if batch:
                    out += self._call(url, batch, headers)
                batch, size = [], 0
            if line is not None:
                batch.append(line)
                size += len(line)
        return out

    def _call(self, url, batch, headers):
        try:
            res = _post(url, [{"Text": t} for t in batch], headers)
        except urllib.error.HTTPError as e:
            if e.code == 401:
                raise TranslateError("Microsoft turned down the key. Check the key and its region in Settings.")
            if e.code == 403:
                raise TranslateError("This month's free Microsoft Translator characters are used up.")
            if e.code == 429:
                raise TranslateError("Microsoft Translator is busy. Try again in a minute.")
            raise TranslateError(f"Microsoft Translator answered with an error ({e.code}).")
        except OSError:
            raise TranslateError("Couldn't reach Microsoft Translator. Check your internet connection.")
        return [(r.get("translations") or [{}])[0].get("text", "") for r in res]

    def test(self):
        return self.translate(["안녕하세요"], "ko", "en")[0]


NOT_RUNNING = "The local AI isn't running. Set it up in Settings › Translations › Local AI (or open Ollama if you installed it yourself)."


class LocalLLM:
    """Ollama's API on this PC (http://127.0.0.1:11434)."""

    def __init__(self, url="http://127.0.0.1:11434", model="qwen3:8b"):
        self.url = (url or "http://127.0.0.1:11434").rstrip("/")
        self.model = model or "qwen3:8b"

    def _get(self, path):
        try:
            with urllib.request.urlopen(self.url + path, timeout=10) as r:
                return json.loads(r.read())
        except OSError:
            raise TranslateError(NOT_RUNNING)

    def status(self):
        try:
            tags = self._get("/api/tags")
        except TranslateError as e:
            return {"running": False, "error": str(e), "models": []}
        models = [m["name"] for m in tags.get("models", [])]
        return {"running": True, "models": models, "has_model": any(m == self.model or m.split(":")[0] == self.model and
                                                                       self.model.count(":") == 0 for m in models) or self.model in models}

    def pull(self, progress=None):
        req = urllib.request.Request(self.url + "/api/pull", json.dumps({"model": self.model, "stream": True}).encode(),
                                     {"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=3600) as r:
                t0, last = time.time(), 0
                for raw in r:
                    msg = json.loads(raw or b"{}")
                    if msg.get("error"):
                        raise TranslateError(f"Ollama couldn't download the model: {msg['error']}")
                    total, done = msg.get("total") or 0, msg.get("completed") or 0
                    if progress and total and time.time() - last > 0.5:
                        last = time.time()
                        f = done / total
                        spent = time.time() - t0
                        progress(f, f"Downloading {self.model}: {done / 1e9:.1f} of {total / 1e9:.1f} GB",
                                 spent * (1 - f) / f if f > 0.02 and spent > 3 else -1)
        except OSError:
            raise TranslateError(NOT_RUNNING)

    def translate(self, lines, source, target, context="", kind="song"):
        out = []
        for i in range(0, len(lines), 30):
            out += self._chunk(lines[i:i + 30], source, target, context, kind)
        return out

    def _chunk(self, lines, source, target, context, kind):
        src, dst = LANG_NAMES.get(source, "the original language"), LANG_NAMES.get(target, "English")
        what = "song lyrics" if kind == "song" else "lines of dialogue from a video"
        if kind == "gloss":  # a dictionary's English meanings of a word (the word is in the context)
            system = (f"You translate short English dictionary meanings into {dst}, for a learner's word card. "
                      "Keep each meaning short, like a bilingual dictionary would write it; no explanations or notes. "
                      "Keep the same number of meanings and the same order. "
                      'Answer only with JSON: {"lines": ["...", "..."]}')
        else:
            system = None
        system = system or (f"You translate {what} from {src} into natural, idiomatic {dst} for a language learner. "
                  "Keep the meaning and tone of each line; don't add explanations, romanization or notes. "
                  "Translate every line on its own, keeping the same number of lines and the same order. "
                  'Answer only with JSON: {"lines": ["...", "..."]}')
        user = (f"The whole text, for context:\n{context[:3000]}\n\n" if context else "") + \
            "Translate these lines:\n" + json.dumps({"lines": lines}, ensure_ascii=False)
        for attempt in range(2):
            try:
                res = _post(self.url + "/api/chat", {
                    "model": self.model, "stream": False, "format": "json", "think": False,
                    "options": {"temperature": 0.2, "num_ctx": 8192},
                    "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}, {}, timeout=600)
            except urllib.error.HTTPError as e:
                body = e.read().decode("utf-8", "replace")
                if "not found" in body:
                    raise TranslateError(f"The model {self.model} isn't downloaded yet. Download it in Settings → Translations.")
                if e.code == 400 and "think" in body:  # older Ollama without the think switch
                    return self._chunk_plain(lines, system, user)
                raise TranslateError(f"Ollama answered with an error ({e.code}).")
            except OSError:
                raise TranslateError(NOT_RUNNING)
            got = parse_lines((res.get("message") or {}).get("content", ""))
            if len(got) == len(lines):
                return got
        # the model merged or split lines: translate them one by one
        return [(self._one(l, src, dst, kind)) for l in lines]

    def _chunk_plain(self, lines, system, user):
        res = _post(self.url + "/api/chat", {"model": self.model, "stream": False, "format": "json",
                                             "options": {"temperature": 0.2, "num_ctx": 8192},
                                             "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}, {}, 600)
        got = parse_lines((res.get("message") or {}).get("content", ""))
        return got if len(got) == len(lines) else (got + [""] * len(lines))[:len(lines)]

    def _one(self, line, src, dst, kind):
        res = _post(self.url + "/api/chat", {
            "model": self.model, "stream": False, "think": False, "options": {"temperature": 0.2},
            "messages": [{"role": "system", "content": f"Translate this {src} line into natural {dst}. Answer with the translation only."},
                         {"role": "user", "content": line}]}, {}, 300)
        text = (res.get("message") or {}).get("content", "")
        return re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip().strip('"')


def parse_lines(content):
    content = re.sub(r"<think>.*?</think>", "", content or "", flags=re.S).strip()
    m = re.search(r"\{.*\}", content, re.S)
    try:
        data = json.loads(m.group(0) if m else content)
    except ValueError:
        return []
    lines = data.get("lines") if isinstance(data, dict) else data
    return [str(x).strip() for x in lines] if isinstance(lines, list) else []
