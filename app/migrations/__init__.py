"""The library's format and its numbered migrations (spec §4). Written for 2.0; no engine code.

- `PRAGMA user_version` holds the format. 0 = a library 1.10.2 made (it never set it) or a new empty file; 1 = 1.10.2's
  tables after store.migrate() (what R1/R2 builds wrote). Each later format is one file here, `NNNN_what.py`, with
  `up(db, ctx)`; FORMAT is the highest number.
- Each migration runs in one transaction together with its new user_version: a library is at one format or the next,
  never half-way.
- Before the first migration, a copy of library.db is made with SQLite's backup call (safe while WAL is on) into
  data/backups/, checked (integrity and row counts), and only the last KEEP copies are kept.
- A library newer than this app is refused and never changed (LibraryTooNew, a plain message for the person).
"""
import importlib
import sqlite3
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
KEEP = 3  # copies made before migrations, kept in data/backups/
BACKUP_PREFIX = "library-before-format"


# Every step, by name. Written out rather than read from this folder (V, 22 Dec): inside the Android app the folder
# can't be listed (its files are packed, and kept as .pyc), so the phone's library never got past format 1.
# tests/test_migrations.py checks this list against the files here.
STEPS = ("0002_jobs", "0003_relative_names", "0004_own_files", "0005_lang_unsure", "0006_readings", "0007_same_song",
         "0008_note_uid")


def steps():
    """[(number, module name)] in order."""
    return sorted((int(name[:4]), name) for name in STEPS)


FORMAT = max([1] + [n for n, _ in steps()])


class LibraryTooNew(Exception):
    """A library made by a newer version of the app. str() is the plain message shown to the person."""


class MigrationFailed(Exception):
    """A migration (or the copy made before it) didn't work; the library was left at its format. Plain message."""


def too_new_message(v):
    return (f"This library was made by a newer version of the app (format {v}; this one reads up to {FORMAT}). "
            "Install the newest version to open it. Nothing was changed.")


def version(db):
    return db.execute("PRAGMA user_version").fetchone()[0]


def has_tables(db):
    return db.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'songs'").fetchone() is not None


def counts(db):
    """{table: rows} for every table: what a copy must hold too."""
    names = [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'")]
    return {n: db.execute(f'SELECT COUNT(*) FROM "{n}"').fetchone()[0] for n in sorted(names)}


def copy_db(src_path, dst_path):
    """A consistent copy of a library with SQLite's backup call, checked: integrity_check ok and the same rows per
    table. -> the counts. Raises MigrationFailed (and removes the copy) when the copy doesn't match."""
    from infra import fs
    dst_path = Path(dst_path)
    dst_path.parent.mkdir(parents=True, exist_ok=True)
    part = fs.partial(dst_path)
    fs.delete(part, queue=False)
    src = sqlite3.connect(str(src_path))
    try:
        dst = sqlite3.connect(str(part))
        try:
            src.backup(dst)
            want = counts(src)
            got = counts(dst)
            ok = dst.execute("PRAGMA integrity_check").fetchone()[0]
        finally:
            dst.close()
    finally:
        src.close()
    if ok != "ok" or got != want:
        fs.delete(part, queue=False)
        why = "its integrity check failed" if ok != "ok" else "the rows differ"
        raise MigrationFailed(f"The copy of the library couldn't be checked ({why}). Nothing was changed.")
    fs.finish(part, dst_path)
    return got


def backup_before(db_path, backups, v):
    """The copy made before migrating from format v: data/backups/library-before-format<FORMAT>-<time>.db. Older
    copies beyond KEEP are removed. -> the copy's path."""
    from infra import fs
    backups = Path(backups)
    dest = backups / f"{BACKUP_PREFIX}{FORMAT}-from{v}-{time.strftime('%Y%m%d-%H%M%S')}.db"
    copy_db(db_path, dest)
    old = sorted(backups.glob(BACKUP_PREFIX + "*.db"), key=lambda p: (p.stat().st_mtime, p.name))
    for p in old[:-KEEP]:
        fs.delete(p)
    return dest


def upgrade(db, start, ctx=None):
    """Runs every migration after format `start`, each in its own transaction with its user_version. -> the
    numbers run. A failing one is rolled back and raises MigrationFailed; the ones before it stay done."""
    done = []
    for n, name in steps():
        if n <= start:
            continue
        mod = importlib.import_module(f"migrations.{name}")
        try:
            if db.in_transaction:
                db.commit()
            db.execute("BEGIN")
            mod.up(db, ctx or {})
            db.execute(f"PRAGMA user_version = {int(n)}")
            db.commit()
        except Exception as e:
            db.rollback()
            raise MigrationFailed(f"The library couldn't be brought up to date (step {n}: {e}). "
                                  f"It was left as it was, at format {max([start] + done)}.") from e
        done.append(n)
    return done
