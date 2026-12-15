"""Backup of the library to one .zip, and restoring one (put in place at the next start)."""
FEATURE = dict(
    name="backup",
    routes=["export_backup", "restore_backup", "cancel_restore"],
    phone=["export_backup", "restore_backup", "cancel_restore"],
    data=["restore-pending/"],
    emits=["backup"],
    tier="core",
)
