"""Singing: the app's microphone, recording takes, and how well a take follows the melody."""
FEATURE = dict(
    name="sing",
    routes=["export_take", "mic_devices", "mic_start", "mic_set", "mic_stop", "mic_record_start", "mic_record_stop",
            "save_take", "takes", "delete_take", "take_lock", "take_rename", "pitch", "notes_of", "notes_save", "take_pitch", "mic_latency", "mic_sync"],
    phone=["export_take", "save_take", "takes", "delete_take", "pitch", "notes_of"],
    data=["takes/"],
    emits=[],
    tier="core",
)
