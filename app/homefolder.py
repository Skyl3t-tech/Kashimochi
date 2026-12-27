"""Where the library's folder is. Apart from plat/, which settles every folder for good the moment it's imported: the
start of the app (homemove.bring_home) has to ask before that, and may rename the folder."""
import os
import sys
from pathlib import Path

from appname import DATA_ID, MAC_DATA_FOLDER, OLD_DATA_ID


def home_folder(environ=None, platform=None):
    """2.0's own folder for the library and models (spec §4), outside the install folder:
    Windows %LOCALAPPDATA%\\<DATA_ID>, Mac ~/Library/Application Support/<MAC_DATA_FOLDER> (<OLD_DATA_ID> there is
    1.10's library, only read: libmove.py), Linux $XDG_DATA_HOME/<DATA_ID>. While 0.5.1's library is still in its folder
    (<OLD_DATA_ID>, homemove.py), that folder."""
    e = os.environ if environ is None else environ
    platform = platform or sys.platform
    if platform == "win32":
        base = Path(e.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    elif platform == "darwin":
        return Path.home() / "Library" / "Application Support" / MAC_DATA_FOLDER
    else:
        base = Path(e.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    old, new = base / OLD_DATA_ID, base / DATA_ID
    waiting = (old / "data" / "library.db").exists() and not (new / "data" / "library.db").exists()
    return old if waiting else new


def old_home_folder(environ=None, platform=None):
    """(the folder of 0.5.0 and 0.5.1, today's), for homemove.carry_over; None on a Mac, where the name was right."""
    if (platform or sys.platform) == "darwin":
        return None
    base = home_folder(environ, platform).parent
    return base / OLD_DATA_ID, base / DATA_ID


def old_layout(environ, root):
    """True when the folders are 1.10's: named by the environment (the Mac launcher, the tests, the [dev] copy), or a
    data folder beside the app."""
    return bool(environ.get("LYRICARDS_ROOT") or environ.get("LYRICARDS_DATA")) or (Path(root) / "data").is_dir()
