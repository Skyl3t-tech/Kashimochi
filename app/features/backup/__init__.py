"""Backup of the library to one .zip, and restoring one (put in place at the next start)."""
FEATURE = dict(
    name="backup",
    routes=["export_backup", "restore_backup", "cancel_restore", "restore_result"],
    # a paired phone may make a backup, not restore one onto this computer (review, 20 Dec: a backup's library can name
    # any file of the computer as a song's own file); the Android app's own window restores as any window does
    phone=["export_backup"],
    data=["restore-pending/", "restore-result.json"],
    emits=["backup"],
    tier="core",
)
