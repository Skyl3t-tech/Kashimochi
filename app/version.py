"""The app's version: the one place to change it at a release (the installers and the Mac build read it from here)."""
import appname

# 0.x until the full release, 1.0 (V, 22 Dec 2026). Lower than the old app's 1.10.2 on purpose: a fresh start, so 1.x copies
# aren't offered it. (Comments that say "2.0" mean this rebuild, as it was called until then.) The release workflow
# refuses a tag that differs from this.
VERSION = "0.5.0-dev"
GITHUB_REPO = appname.REPO  # the app checks its releases for updates (the repo is named in appname.py)


def label(v=VERSION):
    """How people read a version: "Beta 0.5" for 0.5.0, "Beta 0.5.1", "1.0.0"; a test build keeps its full number."""
    main, _, pre = v.partition("-")
    if pre or not main.startswith("0."):
        return v
    return "Beta " + (main[:-2] if main.count(".") == 2 and main.endswith(".0") else main)
