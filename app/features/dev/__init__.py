"""Developer tools: a page for testing (audio ways, the log, raw settings, Mochi). Off for everyone: it only shows
where data/dev.txt exists (or KASHIMOCHI_DEV=1), so it never appears in a normal install."""
FEATURE = dict(
    name="dev",
    routes=["dev_info", "dev_log", "dev_setting", "dev_mic_compare"],
    phone=[],  # the computer's own
    tier="core",
)
