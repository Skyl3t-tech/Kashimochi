"""An error the user can act on: its message is shown as it is (Mochi says it), and the request answers
{"ok": false, "error": message, "code": code}. The code is stable (docs/errors.md lists them), so the window can explain
or translate an error by its code rather than its words, and offer the button that fixes it (F31).

Provenance: tobi-engine 0.72.0, tobi_engine/infra/errors.py lines 1–9, written by V; published under this repo's GPL-3.0 on 2026-12-19 (F31 "publish")
"""


class UserError(Exception):
    def __init__(self, message="", code=None):
        super().__init__(message)
        self.code = code
