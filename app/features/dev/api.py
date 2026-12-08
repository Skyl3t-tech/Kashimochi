"""Developer tools (see __init__.py). Every method refuses unless the developer switch is on."""
import os
import platform
import sys

from infra.errors import UserError
from paths import DATA
from version import VERSION


def dev_on():
    return (DATA / "dev.txt").exists() or os.environ.get("KASHIMOCHI_DEV") == "1"


class DevApi:
    def _dev(self):
        if not dev_on():
            raise UserError("Developer tools are off.")

    def dev_info(self):
        self._dev()
        eng = getattr(self, "_eng", None)
        audio = {"running": bool(eng and eng.running), "info": getattr(eng, "info", None),
                 "report": eng.latency_report() if eng and eng.running else None}
        try:
            audio["devices"] = self.mic_devices()
        except Exception as e:
            audio["devices"] = {"error": str(e)}
        return {"version": VERSION, "python": sys.version.split()[0], "os": platform.platform(), "data": str(DATA),
                "asio_env": "SD_ENABLE_ASIO" in os.environ, "audio": audio}

    def dev_log(self, lines=400, grep=""):
        """The end of the log, optionally only the lines containing grep (case ignored)."""
        self._dev()
        p = DATA / "log.txt"
        if not p.exists():
            return {"text": ""}
        with open(p, "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - 2_000_000))
            rows = f.read().decode("utf-8", "replace").splitlines()
        if grep:
            g = grep.lower()
            rows = [r for r in rows if g in r.lower()]
        return {"text": "\n".join(rows[-int(lines):])}

    def dev_setting(self, key, value):
        """Set any setting as it is stored (value: JSON already parsed by the window)."""
        self._dev()
        self.settings.update({key: value})
        return {key: self.settings.get(key)}

    def dev_mic_compare(self):
        self._dev()
        return self._mic_compare()
