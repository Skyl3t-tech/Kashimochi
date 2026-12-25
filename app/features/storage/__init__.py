"""What the app keeps on disk, and freeing space."""
FEATURE = dict(
    name="storage",
    routes=["storage", "cleanup", "oldlib_find", "oldlib_move"],
    phone=["storage", "cleanup"],  # the 1.10 library move is the computer's own (window only)
    emits=["songs", "oldlib"],
    tier="core",
)
