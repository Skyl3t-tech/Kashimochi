"""Translations and the local AI: which services are set up, translating a song, the shown translations, and installing local AI models. The window's API methods (/api/<name>), mixed into server.Api."""
import json
import threading
import traceback

import bases
import builtin_mt as mt
import lang as languages
import ollama_engine as oe
import video as vid
from deepl import DeepL, DeepLError, TARGETS as DEEPL_TARGETS
from infra.errors import UserError
from paths import BUILD_FLAVOUR
from translators import LocalLLM, Microsoft, TranslateError

from . import split
from .builtin import BuiltinMTApi


class TranslationApi(BuiltinMTApi):
    def _mt_key(self, choice):
        """How a translation is filed in the saved translations (the local AI's model is part of it)."""
        if choice.startswith("deepl:"):
            return choice[6:]
        if choice.startswith("llm:"):
            return f"{choice}:{self.settings.get('llm_model') or 'qwen3:8b'}"
        return choice

    def _choice_label(self, choice):
        if choice.startswith("deepl:"):
            return f"DeepL → {DEEPL_TARGETS.get(choice[6:], choice[6:])}"
        p, _, t = choice.partition(":")
        name = bases.BASES.get(t, t)
        if p == "llm":
            return f"Local AI → {name}"
        if p == "builtin":
            return f"Built-in → {name}"
        return f"{self.PROVIDERS.get(p, p)} → {name}"

    def _default_target(self):
        prov, base = self.settings.get("tr_default") or "deepl", bases.base_of(self.settings)
        if prov == "deepl":
            uk = base == "en" and self.settings.get("deepl_target") == "EN-GB"
            return f"deepl:{'EN-GB' if uk else bases.DEEPL[base]}"
        return f"{prov}:{base}"

    def _default_choice(self, s):
        if self.store.one("SELECT 1 FROM translations WHERE song_id = ?", (s["id"],)):
            return "subs"
        texts = [l["text"] for l in self.store.lines(s["id"])]
        if texts:
            row = self.store.one("SELECT target FROM mt WHERE src = ? LIMIT 1", (texts[0],))
            if row:  # translated earlier with some service: show that
                t = row["target"]
                return f"deepl:{t}" if t in DEEPL_TARGETS else (t.rsplit(":", 2)[0] if t.startswith("llm:") and t.count(":") >= 2 else t)
        return "off"

    def _into_own(self, s, choice):
        """A translation into the song's own language (English subtitles of an English song, English → English):
        never made, shown or offered (songs translated that way before this check are left alone in the database)."""
        lang = s.get("lang")
        if choice == "subs":
            row = self.store.one("SELECT label FROM translations WHERE song_id = ?", (s["id"],))
            return lang == "en" and bool(row) and (row["label"] or "").startswith("English subtitles")
        return bool(lang) and bases.SAME.get(bases.target_code(choice)) == lang

    def _shown(self, s):
        """The translations shown for a song (one or two choices), from tr_shown, or the older single tr_choice."""
        try:
            got = [c for c in json.loads(s.get("tr_shown") or "[]") if c and c != "off" and not self._into_own(s, c)][:2]
        except ValueError:
            got = []
        if got:
            return got
        c = s.get("tr_choice") or self._default_choice(s)
        return [] if c == "off" or self._into_own(s, c) else [c]

    def _shown_after(self, s, done):
        """The translations shown once these new ones are made: the new ones first, then the ones shown before
        that are into OTHER languages. A new translation into a language replaces the old one into it, so the
        same language never shows twice (V, 19 Dec: the built-in one showed beside the earlier one)."""
        langs = {bases.target_code(c) for c in done}
        old = [c for c in self._shown(s) if c not in done and not (bases.target_code(c) and bases.target_code(c) in langs)]
        return (list(done) + old)[:2]

    def _tr_providers(self):
        """The translation services set up here (the others aren't offered); the default one first. The built-in
        translator is always offered where it runs: it downloads itself the first time."""
        st, out = self.settings, []
        if mt.supported():
            out.append({"id": "builtin", "label": "Built-in"})
        if oe.installed() or st.get("llm_url") or self._ai_available():
            out.append({"id": "llm", "label": "Local AI"})
        if st.get("deepl_key"):
            out.append({"id": "deepl", "label": "DeepL"})
        if st.get("ms_key"):
            out.append({"id": "ms", "label": "Microsoft"})
        first = st.get("tr_default")
        return sorted(out, key=lambda p: p["id"] != first)

    def _choice_for(self, prov, lang):
        if prov == "deepl":
            uk = lang == "en" and self.settings.get("deepl_target") == "EN-GB"
            return f"deepl:{'EN-GB' if uk else bases.DEEPL[lang]}"
        return f"{prov}:{lang}"

    def _tr_available(self, s, lines):
        """The translations this song has in full: [{id, label, lang}] (its subtitles' too)."""
        out = []
        tr = self.store.one("SELECT label FROM translations WHERE song_id = ?", (s["id"],))
        if tr and not self._into_own(s, "subs"):
            out.append({"id": "subs", "label": tr["label"], "lang": ""})
        texts = list(dict.fromkeys(l["text"] for l in lines if l["text"].strip()))
        if not texts:
            return out
        rows = self.store.q(f"SELECT target, COUNT(DISTINCT src) AS n FROM mt WHERE src IN ({','.join('?' * len(texts))}) "
                            "GROUP BY target", tuple(texts))
        model = self.settings.get("llm_model") or "qwen3:8b"
        for r in rows:
            if r["n"] < len(texts) * 0.9:
                continue
            t = r["target"]
            if t in DEEPL_TARGETS:
                choice = f"deepl:{t}"
            elif t.startswith("llm:"):
                if not t.endswith(":" + model):
                    continue
                choice = ":".join(t.split(":")[:2])
            else:
                choice = t
            if not self._into_own(s, choice):
                out.append({"id": choice, "label": self._choice_label(choice), "lang": bases.target_code(choice)})
        return out

    def translate_song(self, id, langs, provider=None):
        """Translates the song into each of these languages (the base ones) with one service, then shows the first
        one or two of them."""
        s = self.store.song(id)
        if not s:
            raise UserError("This song isn't in the library anymore.")
        provs = [p["id"] for p in self._tr_providers()]
        prov = provider if provider in provs else (provs[0] if provs else None)
        if not prov:
            raise UserError("Set up a translation service first (Settings › Translations).")
        langs = [l for l in langs if l in bases.BASES and bases.SAME.get(l) != s.get("lang")]  # never into its own language
        if not langs:
            raise UserError("Pick a language to translate into (other than the song's own).")
        if prov == "builtin":  # in the background, on the job runner: the song page updates when it's done
            self._mt_submit(id, langs)
            return {**self.song(id), "mt_queued": True}
        done = []
        try:  # its progress shown like any other work (V, 19 Dec): the "mt" events the built-in translator sends too
            for i, lang in enumerate(langs):
                self.events.emit("mt", id=id, progress=i / len(langs), step=f"Translating into {bases.BASES[lang]}…")
                choice = self._choice_for(prov, lang)
                self._fill(s, choice)
                done.append(choice)
        except Exception:
            self.events.emit("mt", id=id, done=True)  # (the error itself is the call's answer: shown once)
            raise
        self.events.emit("mt", id=id, done=True, progress=1.0, step="Translated.")
        shown = self._shown_after(s, done)
        self.store.save_song(id, tr_shown=json.dumps(shown), tr_choice=shown[0])
        return self.song(id)

    def set_shown(self, id, choices):
        """The translations shown under the lyrics: none, one or two of those the song has."""
        s = self.store.song(id)
        if not s:
            raise UserError("This song isn't in the library anymore.")
        have = {x["id"] for x in self._tr_available(s, self.store.lines(id))}
        shown = [c for c in choices if c in have][:2]
        self.store.save_song(id, tr_shown=json.dumps(shown), tr_choice=shown[0] if shown else "off")
        return self.song(id)

    def _line_translations(self, s, lines):
        """(choice, label, one translation per line) for the song's chosen translation."""
        choice = s.get("tr_choice") or self._default_choice(s)
        if choice == "subs":
            tr = self.store.one("SELECT cues, label FROM translations WHERE song_id = ?", (s["id"],))
            if tr:
                return choice, tr["label"], vid.translations_for(lines, json.loads(tr["cues"]))
            choice = "off"
        if choice != "off":
            key = self._mt_key(choice)
            got = {r["src"]: r["text"] for r in self.store.q(
                f"SELECT src, text FROM mt WHERE target = ? AND src IN ({','.join('?' * len(lines))})",
                (key, *[l["text"] for l in lines]))} if lines else {}
            return choice, self._choice_label(choice), [got.get(l["text"], "") for l in lines]
        return "off", "", ["" for _ in lines]

    def _fill(self, s, choice):
        """Translations for the song's lines that don't have one yet, saved in mt (keyed by the line's text).
        Sentences that run over several lines are translated whole and split across their lines, and a sentence
        repeated under each of its lines is re-split (split.py, DW-15)."""
        lines = [l["text"] for l in self.store.lines(s["id"])]
        key = self._mt_key(choice)
        have = {r["src"]: r["text"] for r in self.store.q(
            f"SELECT src, text FROM mt WHERE target = ? AND src IN ({','.join('?' * len(lines))})",
            (key, *lines))} if lines else {}
        todo = list(dict.fromkeys(t for t in lines if t not in have))
        if not todo:
            return 0
        prov, _, target = choice.partition(":")
        lang, st = s.get("lang"), self.settings
        sent = 0
        try:
            if prov in ("deepl", "ms", "builtin"):
                # whole sentences (only the groups with a line still to do), then one part per line
                groups = split.sentence_groups(lines, lang)
                texts = [split.joiner(lang).join(lines[a:b + 1]) for a, b in groups]
                need = [k for k, (a, b) in enumerate(groups) if any(lines[i] not in have for i in range(a, b + 1))]
                ask = list(dict.fromkeys(texts[k] for k in need))
                if prov == "builtin":
                    got = self._mt_translate(ask, lang, target)
                elif prov == "deepl":
                    got = DeepL(st.get("deepl_key")).translate(ask, lang, target, context="\n".join(lines))
                else:
                    got = Microsoft(st.get("ms_key"), st.get("ms_region")).translate(ask, lang, target)
                sent = sum(len(t) for t in ask)
                done = dict(zip(ask, got))
                per_group = [done.get(t, "") for t in texts]
                fresh = split.split_groups(lines, lang, per_group, target)
            elif prov == "llm":
                self.events.emit("song", id=s["id"], status="translating", step="The local AI is translating...")
                # every line in order (not only the new ones): sentences run over lines, and the AI needs them whole
                fresh = self._llm().translate(
                    lines, lang, target, context="\n".join(lines), kind="video" if s.get("kind") == "video" else "song")
                sent = sum(len(t) for t in todo)
            else:
                raise UserError("Unknown translation service.")
        except (DeepLError, TranslateError) as e:
            raise UserError(str(e))
        # what each line shows: kept translations stay, new ones fill the rest; then the repeated-sentence check
        full = [have[t] if t in have else (fresh[i] if i < len(fresh) else "") for i, t in enumerate(lines)]
        full, changed = split.fix_repeats(lines, full, target)
        first = {}
        for i, t in enumerate(lines):  # a line that comes back (a chorus) keeps its first place's part
            if t not in first and (t not in have or i in changed):
                first[t] = full[i]
        self.store.many("INSERT OR REPLACE INTO mt VALUES(?,?,?)", [(key, a, b) for a, b in first.items() if b])
        return sent

    def deepl_usage(self):
        try:
            return {"ok": True, **DeepL(self.settings.get("deepl_key")).usage()}
        except DeepLError as e:
            return {"ok": False, "error": str(e)}

    def ms_test(self):
        try:
            text = Microsoft(self.settings.get("ms_key"), self.settings.get("ms_region")).test()
            return {"ok": True, "sample": text}
        except TranslateError as e:
            return {"ok": False, "error": str(e)}

    def _llm(self, start=True):
        """The local AI to translate with: the built-in one (started if needed) when it's installed, otherwise an
        Ollama installed on this computer (or the address set in the settings)."""
        url = self.settings.get("llm_url") or "http://127.0.0.1:11434"
        if oe.installed() and url == "http://127.0.0.1:11434":
            if start:
                try:
                    url = self.engine.start()
                except oe.EngineError as e:
                    raise TranslateError(str(e))
            else:
                url = oe.URL
        return LocalLLM(url, self.settings.get("llm_model"))

    def llm_status(self):
        try:
            st = self._llm().status()
        except TranslateError as e:
            st = {"running": False, "error": str(e), "models": []}
        st["busy"] = getattr(self, "_llm_busy", False)
        st["builtin"] = oe.installed()
        st["can_builtin"] = self._builtin_ok()
        return st

    @staticmethod
    def _builtin_ok():
        """Windows, and the main Mac build (Ollama's Mac engine needs a recent macOS: older Macs install it themselves)."""
        return oe.supported() and BUILD_FLAVOUR not in ("mac-intel", "mac-legacy")

    def llm_install(self):
        """Sets up the built-in local AI in the background: the engine (about 1.7 GB on Windows), then the model."""
        if getattr(self, "_llm_busy", False):
            return True
        if not self._builtin_ok():
            raise UserError("The built-in local AI isn't available on this computer: install Ollama from ollama.com instead.")
        self._llm_busy = True

        def work():
            emit = lambda f, text, eta=-1: self.events.emit("llm", progress=f, step=text, eta=eta)  # noqa: E731
            try:
                if not oe.installed():
                    self.engine.install(lambda f, text, eta: emit(0.5 * f, text, eta))
                emit(0.5, "Starting the local AI…")
                url = self.engine.start()
                llm = LocalLLM(url, self.settings.get("llm_model"))
                if not llm.status().get("has_model"):
                    llm.pull(lambda f, text, eta: emit(0.5 + 0.5 * f, text, eta))
                self.events.emit("llm", done=True, step="The local AI is ready: translations work offline now.")
            except (oe.EngineError, TranslateError) as e:
                self.events.emit("llm", error=True, step=str(e))
            except Exception as e:
                traceback.print_exc()
                self.events.emit("llm", error=True, step=f"Couldn't set up the local AI: {e}")
            finally:
                self._llm_busy = False
        threading.Thread(target=work, daemon=True).start()
        return True

    def llm_remove(self):
        """Removes the built-in local AI and its models (an Ollama installed separately stays)."""
        if getattr(self, "_llm_busy", False):
            raise UserError("Wait until the download is done.")
        self.engine.remove()
        return True

    def llm_pull(self):
        if getattr(self, "_llm_busy", False):
            return True
        self._llm_busy = True

        def work():
            try:
                self._llm().pull(
                    lambda f, text, eta: self.events.emit("llm", progress=f, step=text, eta=eta))
                self.events.emit("llm", done=True, step="The model is ready.")
            except TranslateError as e:
                self.events.emit("llm", error=True, step=str(e))
            except Exception as e:
                self.events.emit("llm", error=True, step=f"Couldn't download the model: {e}")
            finally:
                self._llm_busy = False
        threading.Thread(target=work, daemon=True).start()
        return True

    def _auto_translate(self, sid):
        """New songs and clips get translated right away when that's turned on."""
        st = self.settings
        prov = st.get("tr_default") or "deepl"
        if not st.get("deepl_auto") or (prov == "deepl" and not st.get("deepl_key")) or (prov == "ms" and not st.get("ms_key")):
            return
        s = self.store.song(sid)
        if not s or self.store.one("SELECT 1 FROM translations WHERE song_id = ?", (sid,)):
            return
        if s.get("lang") not in languages.LANGUAGES or bases.SAME.get(bases.base_of(st)) == s.get("lang"):
            return  # its language isn't known, or it's already in the language learnt from
        choice = self._default_target()
        if prov == "builtin":
            if mt.supported():
                self._mt_submit(sid, [choice.partition(":")[2]])
            return
        try:
            self._fill(s, choice)
            self.store.save_song(sid, tr_choice=choice)
            self.events.emit("song", id=sid, status="translated")
        except UserError:
            traceback.print_exc()
