"""The built-in translator (builtin_mt.py) in the app: its status and download for Settings, and the "translate" job.

A song's translation with it runs on the job runner (infra/jobs.py, the "heavy" slot), so the window stays responsive
and Stop reaches it: the first time, the job downloads the translator; then it starts the engine once, translates every
language asked for, and ends it. Its progress goes out as "mt" events ({id, progress, step, eta, done, error})."""
import json
import threading
import traceback

import bases
import builtin_mt as mt
from infra.errors import UserError
from plat import P


class BuiltinMTApi:
    _mt_here = threading.local()  # the engine running for this thread's job (and its progress), if any

    # ------------------------------------------------------------------ Settings
    def mt_status(self):
        st = mt.status()
        st["busy"] = getattr(self, "_mt_busy", False)
        return st

    def mt_install(self):
        """Downloads the built-in translator now (Settings, the tour), in the background; "mt" events tell how far."""
        if getattr(self, "_mt_busy", False):
            return True
        if not mt.supported():
            raise UserError("The built-in translator isn't available on this computer yet.")
        self._mt_busy = True

        def work():
            try:
                mt.install(lambda f, text, eta=-1: self.events.emit("mt", progress=f, step=text, eta=eta))
                self.events.emit("mt", done=True, step="The built-in translator is ready: translations work offline now.")
            except mt.MTError as e:
                self.events.emit("mt", error=True, step=str(e))
            except Exception as e:
                traceback.print_exc()
                self.events.emit("mt", error=True, step=f"Couldn't download the built-in translator: {e}")
            finally:
                self._mt_busy = False
        threading.Thread(target=work, daemon=True, name="mt-install").start()
        return True

    def mt_remove(self):
        if getattr(self, "_mt_busy", False):
            raise UserError("Wait until the download is done.")
        mt.remove()
        return True

    def _mt_resume(self):
        """(V, 22 Dec) a download cut off by closing the app carries on by itself when the app opens again, from where
        it stopped."""
        try:
            if mt.supported() and not mt.installed() and mt.partial() > 0:
                print("translator: carrying on with the download cut off last time")
                self.mt_install()
        except Exception:
            traceback.print_exc()

    def _mt_new_user(self):
        """A new user starts with the built-in translator; someone updating keeps the service they had."""
        # (V, 22 Dec: the tour picked DeepL) settings.json's own keys, not the defaults filled in at the start
        chosen = getattr(self.settings, "from_file", None)
        if chosen is None:
            chosen = set(getattr(self.settings, "data", {}))
        if "tr_default" in chosen or self.settings.get("setup_done"):
            return
        if self.store.one("SELECT COUNT(*) n FROM songs")["n"]:
            self.settings.update({"tr_default": "deepl"})  # the default they had before 2.0
        elif mt.supported():
            self.settings.update({"tr_default": "builtin"})

    # ------------------------------------------------------------------ the job
    def _mt_submit(self, sid, langs):
        self.jobs.submit(sid, "translate", {"langs": list(langs)})
        self.events.emit("mt", id=sid, progress=0.0, step="Waiting to translate…")

    def _job_translate(self, ctx, sid, args):
        s = self.store.song(sid)
        if not s:
            return
        langs = [l for l in args.get("langs") or [] if l in bases.BASES]

        def emit(f, text, eta=-1):
            ctx.progress(f, text, eta)
            if not ctx.stale():
                self.events.emit("mt", id=sid, progress=f, step=text, eta=eta)
        try:
            share = 0.0
            if not mt.installed():
                share = 0.6
                mt.install(lambda f, text, eta=-1: emit(share * f, text, eta), check=ctx.check)
            emit(share, "Starting the built-in translator…")
            rt = mt.Runtime(P.procs.spawn, track=ctx.track)
            try:
                rt.start(check=ctx.check)
                done = []
                for k, lang in enumerate(langs):
                    lo, hi = share + (1 - share) * k / len(langs), share + (1 - share) * (k + 1) / len(langs)
                    name = bases.BASES.get(lang, lang)
                    self._mt_here.rt = rt
                    self._mt_here.check = ctx.check
                    self._mt_here.progress = lambda f, lo=lo, hi=hi, name=name: emit(lo + (hi - lo) * f, f"Translating into {name}…")
                    self._fill(self.store.song(sid), f"builtin:{lang}")
                    done.append(f"builtin:{lang}")
            finally:
                self._mt_here.rt = None
                rt.stop()
        except mt.MTError as e:
            raise UserError(str(e))
        ctx.check()
        s = self.store.song(sid)
        if s and done:
            shown = self._shown_after(s, done)
            self.store.save_song(sid, tr_shown=json.dumps(shown), tr_choice=shown[0])
        self.events.emit("mt", id=sid, done=True, progress=1.0, step="Translated.")
        self.events.emit("song", id=sid, status="translated")

    def _mt_failed(self, sid, message):
        self.events.emit("mt", id=sid, error=True, step=message)

    def _mt_translate(self, texts, source, target):
        """Inside _fill: the job's engine when there is one, else one started for these lines (a re-translation)."""
        rt = getattr(self._mt_here, "rt", None)
        check, progress = getattr(self._mt_here, "check", None), getattr(self._mt_here, "progress", None)
        try:
            if rt is not None:
                return rt.translate(texts, source, target, check=check, progress=progress)
            if not mt.installed():
                raise UserError("The built-in translator isn't downloaded yet: translate the song once with it "
                                "(or download it in Settings › Translations).")
            rt = mt.Runtime(P.procs.spawn)
            try:
                rt.start()
                return rt.translate(texts, source, target)
            finally:
                rt.stop()
        except mt.MTError as e:
            raise UserError(str(e))
