"""Settings, and what the window needs to start (boot)."""
FEATURE = dict(
    name="settings",
    routes=["boot", "settings_update"],
    phone=["boot", "settings_update"],
    data=["settings.json"],
    # never sent to a phone (F44): keys for paid services, the paired phones' own list and this phone app's key for a computer
    secret=["deepl_key", "ms_key", "phone_devices", "pull_from", "app_id"],
    # a phone may change the other settings; these are the computer's own (its folders, services, microphone, updates)
    phone_no_write=["deepl_key", "ms_key", "phone_devices", "pull_from", "app_id", "phone_on", "phone_port", "export_folder", "anki_url", "anki_profile",
                    "llm_url", "update_check", "gpu", "parallel", "mic_engine", "mic_asio", "mic_device", "mic_dev_app", "mic_chans",
                    "mic_exclusive", "mic_split", "mic_out_name", "mic_dev_key", "mic_roundtrip", "mic_take_offset", "mic_channel",
                    "mic_monitor", "lyric_sites", "job_rates", "yt_browser", "watch_folders"],
    emits=[],
    tier="core",
)
