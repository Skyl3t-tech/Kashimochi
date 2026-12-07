"""An error the user can act on: its message is shown as it is (a toast), and the request answers {"ok": false}."""


class UserError(Exception):
    pass
