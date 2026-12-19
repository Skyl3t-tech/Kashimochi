"""The app's version: the one place to change it at a release (the installers and the Mac build read it from here)."""
import appname

VERSION = "2.0.0-dev"  # 2.0 in the making; the release workflow refuses a tag that differs from this
GITHUB_REPO = appname.REPO  # the app checks its releases for updates (the repo is named in appname.py)
