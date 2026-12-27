"""An error the user can act on (App basics, app/app_basics/errors.py): its message is shown as it is (Mochi says it), and
the request answers {"ok": false, "error": message, "code": code}. The code is stable (docs/errors.md lists them), so the
window can explain or translate an error by its code rather than its words, and offer the button that fixes it (F31)."""
from app_basics import errors

UserError = errors.UserError
