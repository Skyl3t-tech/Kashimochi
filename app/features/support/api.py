"""Help with problems: the report to paste in a bug report, the log, the licences, quitting. The window's API methods (/api/<name>), mixed into server.Api."""
import json
import threading
from pathlib import Path

from paths import APP, DATA
from version import VERSION


class SupportApi:
    def quit_now(self):
        q = self.hooks.get("quit")
        if q:
            threading.Timer(0.5, q).start()
            return True
        return False

    def problem_report(self):
        """Text to paste into a bug report: versions and the end of the log, without keys or personal paths."""
        import platform
        lines = []
        for name in ("log.txt",):
            f = DATA / name
            if f.exists():
                lines = f.read_text(encoding="utf-8", errors="replace").splitlines()[-150:]
        home = str(Path.home())
        safe = {k: v for k, v in self.settings.data.items() if k in (
            "model", "gpu", "parallel", "video_quality", "song_video", "prefer_subs", "tr_default", "ui_lang", "level")}
        body = "\n".join([f"Kashimochi {VERSION}", f"System: {platform.platform()}", f"Python: {platform.python_version()}",
                          f"yt-dlp: {self.ytdlp_version()['version']}", f"Graphics card: {self.gpu_status()}",
                          f"Models: {[m['id'] for m in self.models_on_disk()]}", f"Settings: {json.dumps(safe)}",
                          "", "--- end of the log ---", *lines])
        body = body.replace(home, "~")
        for k in ("deepl_key", "ms_key"):
            if self.settings.get(k):
                body = body.replace(self.settings.get(k), "[key]")
        return {"text": body}

    def notices(self):
        from paths import ROOT
        for f in (ROOT / "THIRD_PARTY_NOTICES.md", APP.parent / "THIRD_PARTY_NOTICES.md"):
            if f.exists():
                return {"text": f.read_text(encoding="utf-8")}
        return {"text": ""}

    def open_logs(self):
        return self.show_in_folder(DATA / "log.txt")
