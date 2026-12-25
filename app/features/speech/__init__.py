"""Hear a word or line spoken by the device's own voices, offline (report C item 1). The window uses its own voices
first; these routes are the computer's way when the window has none for the language."""
FEATURE = dict(
    name="speech",
    routes=["speak", "speak_stop", "speech_voices"],
    phone=[],  # a phone uses its own browser's voices: these would speak on the computer
    tier="core",
)
