"""What the app keeps on disk, and freeing space."""
FEATURE = dict(
    name="storage",
    routes=["storage", "cleanup"],
    phone=["storage", "cleanup"],
    emits=["songs"],
    tier="core",
)
