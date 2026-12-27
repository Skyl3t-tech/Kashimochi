"""Help with problems: the report to paste in a bug report, the log, the licences, quitting. The window's API methods (/api/<name>), mixed into server.Api."""
import re
import threading

import app_basics
from app_basics import report
from appname import NAME, NAME_NATIVE
from paths import APP, DATA
from version import VERSION

# the settings a problem report may show
REPORTED = ("model", "gpu", "parallel", "video_quality", "song_video", "prefer_subs", "tr_default", "ui_lang", "level")


class SupportApi:
    def quit_now(self, restart=False):
        """Closes the app; restart: opens it again (V, 22 Dec: after choosing a backup), where this computer can.
        -> True when it will close."""
        q = (restart and self.hooks.get("restart")) or self.hooks.get("quit")
        if q:
            threading.Timer(0.5, q).start()
            return True
        return False

    def problem_report(self):
        """The report a person copies or sends by email (App basics): versions and the end of the log, without keys or
        personal paths. -> {"text", "url": the email link, "whole", "to"}."""
        about = app_basics.App(name=NAME, word=NAME_NATIVE, version=VERSION, data=DATA, secrets=("deepl_key", "ms_key"), report_settings=REPORTED)
        settings = {**self.settings.data, **{k: self.settings.get(k) for k in about.secrets}}
        text = report.report_text([f"yt-dlp: {self.ytdlp_version(wait=2)['version'] or 'did not answer'}",
                                   f"Graphics card: {self.gpu_status()}", f"Models: {[m['id'] for m in self.models_on_disk()]}"],
                                  settings, about)
        return {"text": text, **report.mail_link(text, a=about)}

    def page_error(self, text):
        """A script error of the window's page: in the log, so the problem report has it (V, 25 Dec)."""
        print("page error: " + re.sub(r"\s+", " ", str(text))[:400], flush=True)
        return True

    def notices(self):
        from paths import ROOT
        for f in (ROOT / "THIRD_PARTY_NOTICES.md", APP.parent / "THIRD_PARTY_NOTICES.md", APP / "THIRD_PARTY_NOTICES.md"):  # (Android: beside the app's code)
            if f.exists():
                return {"text": f.read_text(encoding="utf-8")}
        return {"text": ""}

    def open_logs(self):
        return self.show_in_folder(DATA / "log.txt")

    # ------------------------------------------------------------ the window's crashes
    # WebView2 (the window's engine) writes a crash report when it fails. Some programs inject themselves into every
    # window that draws with the graphics card; RivaTuner Statistics Server (MSI Afterburner's overlay) has crashed it
    # on V's PC more than once: the window turns black. Those crashes are told apart by the program's module named in
    # the report, so the person can be shown how to exclude the window from it.
    CRASH_HOOKS = {"RTSSHooks64.dll": "RivaTuner Statistics Server (MSI Afterburner)"}

    def window_crash(self):
        """The newest window crash since the person last saw one: {"by": the program to blame} or None."""
        reports = DATA / "webview" / "EBWebView" / "Crashpad" / "reports"
        seen = float(self.settings.get("crash_seen") or 0)
        try:
            new = sorted((f for f in reports.glob("*.dmp") if f.stat().st_mtime > seen), key=lambda f: f.stat().st_mtime)
        except OSError:
            return None
        for f in reversed(new[-3:]):
            try:
                data = f.read_bytes()
            except OSError:
                continue
            for mod, name in self.CRASH_HOOKS.items():
                if mod.encode("utf-16-le") in data or mod.encode() in data:
                    return {"by": name, "when": f.stat().st_mtime}
        return None

    def window_crash_seen(self):
        import time
        self.settings.update({"crash_seen": time.time()})
        return True
