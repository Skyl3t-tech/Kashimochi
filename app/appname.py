"""The app's name, its icon and its permanent ids: the ONE place for them (spec-rebuild §8).

    >>> V's name and icon go here, and only here: NAME, NAME_NATIVE and SLUG below, and the three ICON_* files. <<<

Everything else reads this file: the window title and the About row (app/web reads them from boot), the problem report,
the backup file names, the update feed and its file names, the Windows installer and launcher (build/names.py writes
build/stage/names.nsh from here), the Mac bundle (Info.plist, launcher.c and make_mac.sh get the values from
build/names.py) and the CI workflows (build/names.py --github). build/checks/name.py fails when a build file spells a name.

V decided (19 Dec 2026): the free app KEEPS the name Kashimochi / かしもち (the paid app gets a new name instead), so
NAME, NAME_NATIVE and SLUG below are final. Because they equal a 1.x name (SAME_AS_1X), what gets installed is told apart:
- what people see is "<NAME> Beta" (V, 22 Dec: the beta is 0.5), on Windows and Mac, beside a 1.10 install (whose
  uninstaller also removes its shortcuts by name). It may change at 1.0: setup.nsi must then remove the old shortcuts.
- the folder, program and uninstall entry (INSTALL_SLUG) stay the same for good, so updates land in one place.
- on a Mac the library has a folder of its own too (MAC_DATA_FOLDER).
Both offer to copy 1.10's library when they first open (libmove.py, parts/old-library.js). APP_ID, ENV_PREFIX and the Anki names never change
(they are in users' files, folders and Anki collections). DATA_ID changed once, in 0.5.2 (V, 26 Dec 2026): homemove.py
renames the folder of 0.5.0 and 0.5.1, keystore.py moves the saved keys.
"""
# ---- chosen by V: Kashimochi (19 Dec) ---------------------------------------------------------------------------------
NAME = "Kashimochi"  # display name in Latin letters (installer, shortcuts, Apps & features, Mac app, update notes)
NAME_NATIVE = "かしもち"  # the name as the app shows it in its own texts (window title, About, messages)
SLUG = "Kashimochi"  # file-name form: installer, executable, disk image, backup file names (letters, digits, -)
ICON_WIN = "icon.ico"  # Windows icon (installer, launcher, shortcuts), path from the repository root
ICON_MAC = "build/mac/icon.icns"  # Mac app icon, path from the repository root
ICON_WEB = "app/web/logo.svg"  # the logo in the window (top bar, About, phone pages)

# ---- permanent: never renamed -------------------------------------------------------------------------------------
APP_ID = "io.github.skyl3t-tech.lyricards"  # Mac bundle id (Info.plist); Android: decision D1
DATA_ID = "Kashimochi"  # the data folder: Windows %LOCALAPPDATA%\\<DATA_ID>; the keys' name in the system's key store
OLD_DATA_ID = "Lyricards"  # the same in 0.5.0 and 0.5.1: only looked for, to bring over what's there
MAC_DATA_FOLDER = "Kashimochi"  # Mac: ~/Library/Application Support/<this> (<OLD_DATA_ID> there is 1.10's own library)
ENV_PREFIX = "LYRICARDS_"  # environment names read by paths.py (LYRICARDS_DATA, LYRICARDS_ROOT…)
ANKI_DECK_ROOT = "Kashimochi"  # never renamed: decks already in users' Anki
ANKI_ID_FIELD = "LyricardsId"  # never renamed: the note field that ties a card to the app
OLD_NAMES = ("Kashimochi", "Lyricards")  # 1.x names: finding old installs and data; the update copies 1.x looks for
PUBLISHER = "Skyl3t-tech"
REPO = "Skyl3t-tech/Kashimochi"  # GitHub repo of releases and the update feed (changes only with decision D4)
TEMP_PREFIX = "kashimochi-"  # temporary files and folders

# ---- derived: don't edit ------------------------------------------------------------------------------------------
SAME_AS_1X = NAME in OLD_NAMES or SLUG in OLD_NAMES  # the installed names then differ
# what Windows and macOS see installed: its own folder, launcher, uninstall entry, shortcut, lock and Mac bundle
INSTALL_SLUG = f"{SLUG}-App" if SAME_AS_1X else SLUG  # folder %LOCALAPPDATA%\Programs\<INSTALL_SLUG>, <INSTALL_SLUG>.exe
INSTALL_NAME = f"{NAME} Beta" if SAME_AS_1X else NAME  # shortcut, Apps & features; Mac: mac_app_name()
USER_AGENT = SLUG  # sent to GitHub, LRCLIB and the other services the app asks
HOMEPAGE = f"https://github.com/{REPO}"
# the update feed (spec §8-9): a file of every release from 2.0 on, in the same repo as 1.x (decision D4)
FEED_URL = f"https://github.com/{REPO}/releases/latest/download/update.json"
RELEASES_API = f"https://api.github.com/repos/{REPO}/releases/latest"  # what 1.x asks, kept as the fallback


def mac_app_name(version):
    """The Mac app's name ("<this>.app"): beside 1.x, whatever the version."""
    return INSTALL_NAME


def asset_names(version):
    """The release's files for one version, by platform key (spec §9 "Names"). Keys are what the update feed uses."""
    v = version
    return {
        "windows": f"{SLUG}-{v}-windows-setup.exe",
        "mac-arm64": f"{SLUG}-{v}-mac-arm64.dmg",
        "mac-arm64-legacy": f"{SLUG}-{v}-mac-arm64-legacy.dmg",
        "mac-intel": f"{SLUG}-{v}-mac-intel.dmg",
    }


# More names for the same file in a release, by platform key. Empty since 0.5: 1.x's updater looked for fixed names
# (Kashimochi-Setup.exe…), but a 0.x release is never offered there, so copies would only be big and confusing.
OLD_UPDATE_COPIES = {}
