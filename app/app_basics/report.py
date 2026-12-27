# Copyright (c) 2026 Skyl3t-tech. MIT License, see LICENSE.
"""Problem reports: the text a person sends or pastes into a bug report, and the email that carries it.
The text holds versions, the system, the settings the app names as safe, and the end of the log; never the settings
named as secrets, and the home folder is written as ~. Nothing is sent by itself: the person sees the report and
presses Send (V, 25 Dec 2026). First way: their mail app (mail_link). Later: V's own Worker (not built yet)."""
import json
import platform
from pathlib import Path
from urllib.parse import quote

from . import app as _app

LOG_LINES = 150
MAIL_URL_MAX = 1800  # a mailto: link much longer than 2000 characters fails in some mail apps (Windows): then it's pasted


def report_text(lines=(), settings=None, a=None):
    """lines: the app's own facts ("yt-dlp: 2026.12.1", ...). settings: a Settings (or dict). -> the report's text."""
    a = a or _app()
    data = settings.all() if hasattr(settings, "all") else dict(settings or {})
    log = a.data / a.log_name
    tail = []
    if log.exists():
        tail = log.read_text(encoding="utf-8", errors="replace").splitlines()[-LOG_LINES:]
    safe = {k: data[k] for k in a.report_settings if k in data}
    body = "\n".join([f"{a.name} {a.version}", f"System: {platform.platform()}", f"Python: {platform.python_version()}",
                      *lines, f"Settings: {json.dumps(safe, ensure_ascii=False)}", "", "--- end of the log ---", *tail])
    return redact(body, [data.get(k) for k in a.secrets])


def redact(text, secrets=()):
    """The home folder as ~, and each secret as [key]."""
    home = str(Path.home())
    if len(home) > 3:
        text = text.replace(home, "~").replace(home.replace("\\", "/"), "~")
    for s in secrets:
        if isinstance(s, str) and len(s) >= 6:
            text = text.replace(s, "[key]")
    return text


def mail_link(text, what="", a=None):
    """-> {"url": a mailto: link to the app's report address, "whole": the whole report fits in it}.
    When it doesn't fit, the body asks to paste the report (the window copies it first)."""
    a = a or _app()
    subject = f"{a.name} {a.version}: problem report" + (f" ({what})" if what else "")
    intro = "What happened (in your own words):\n\n\n"
    whole = len(quote(intro + text)) <= MAIL_URL_MAX
    body = intro + (text if whole else "Paste the report here (it's been copied):\n\n")
    url = f"mailto:{a.report_to}?subject={quote(subject)}&body={quote(body)}"
    return {"url": url, "whole": whole, "to": a.report_to, "subject": subject}
