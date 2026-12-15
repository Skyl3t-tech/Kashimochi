"""Format 3: file names kept relative to the data folder (spec §4), so a library can move between folders, computers
and phones. 1.10 wrote bare names ("abc.m4a") almost everywhere; a few rows hold a full path into its own data folder.
Such a path becomes the bare name when the file is in the matching folder of this library's data folder. A path
anywhere else (a song's own file, D:\\Music\\x.mp3) is left exactly as it is."""
import ntpath
import posixpath
from pathlib import Path

# (table, column, the data subfolder the code joins the name to)
COLUMNS = (("songs", "audio", "audio"), ("songs", "video", "videos"), ("songs", "thumb", "covers"),
           ("notes", "audio", "clips"), ("notes", "image", "frames"))


def split(value):
    """A full path written on any system -> (its folder's name, its file name), or None for a bare name."""
    v = value.strip()
    windows = ntpath.isabs(v) and ("\\" in v or (len(v) > 1 and v[1] == ":"))
    if windows:
        return ntpath.basename(ntpath.dirname(v)), ntpath.basename(v)
    if posixpath.isabs(v):
        return posixpath.basename(posixpath.dirname(v)), posixpath.basename(v)
    return None


def up(db, ctx):
    data = Path(ctx["data"]) if ctx.get("data") else None
    for table, col, sub in COLUMNS:
        have = {r[1] for r in db.execute(f"PRAGMA table_info({table})")}
        if col not in have:
            continue
        for rowid, value in db.execute(f"SELECT rowid, {col} FROM {table} WHERE COALESCE({col}, '') <> ''").fetchall():
            parts = split(str(value))
            if not parts or parts[0].lower() != sub or not parts[1]:
                continue
            if data is None or not (data / sub / parts[1]).is_file():
                continue  # not in this library's folder: kept as it is (still found where it was)
            db.execute(f"UPDATE {table} SET {col} = ? WHERE rowid = ?", (parts[1], rowid))
