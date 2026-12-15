"""The app's name and its permanent ids: the ONE place for them (spec-rebuild §8).

The new name is not chosen yet, so every value here is today's (1.10.2). When V picks the name, NAME, NAME_NATIVE and
SLUG change here; APP_ID, DATA_ID and the Anki names never change (they are in users' files and Anki collections).
Modules read from here where that was a safe mechanical change; the rest of the rename (installers, launcher.c,
make_mac.sh, i18n texts) is batch R6.
"""
NAME = "Kashimochi"  # display name, in Latin letters (window title on some systems, problem report, update notes)
NAME_NATIVE = "かしもち"  # the name as the app shows it in its own texts
SLUG = "Kashimochi"  # file-name form: installer, executable, disk image, backup file names
APP_ID = "io.github.skyl3t-tech.lyricards"  # Mac bundle id (build/mac/Info.plist); never renamed. Android: decision D1
DATA_ID = "Lyricards"  # the data folder's name on a Mac (~/Library/Application Support/<DATA_ID>), set in launcher.c
ENV_PREFIX = "LYRICARDS_"  # environment names read by paths.py (LYRICARDS_DATA, LYRICARDS_ROOT…)
ANKI_DECK_ROOT = "Kashimochi"  # never renamed: decks already in users' Anki
ANKI_ID_FIELD = "LyricardsId"  # never renamed: the note field that ties a card to the app
OLD_NAMES = ("Kashimochi", "Lyricards")  # for finding old installs, shortcuts and data
PUBLISHER = "Skyl3t-tech"
REPO = "Skyl3t-tech/Kashimochi"  # GitHub repo of the update feed (changes only with decision D4)
USER_AGENT = NAME  # sent to GitHub, LRCLIB and the other services the app asks
TEMP_PREFIX = "lyricards-"  # temporary files and folders
