"""Settings, and what the window needs to start (boot)."""
FEATURE = dict(
    name="settings",
    routes=["boot", "settings_update"],
    data=["settings.json"],
    emits=[],
    tier="core",
)
