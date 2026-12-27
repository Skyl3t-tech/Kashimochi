"""Safe file operations (App Framework §3.5): App basics' fs module (app/app_basics, MIT), under the app's own name for it.
The only module that deletes, moves or renames files (checked by build/checks/ratchet.py)."""
import sys

import app_basics.fs

sys.modules[__name__] = app_basics.fs  # the module itself, not a copy: its queue and its folder are one
