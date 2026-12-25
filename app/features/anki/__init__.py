"""Anki: syncing decks with Anki through AnkiConnect, and importing Anki decks."""
FEATURE = dict(
    name="anki",
    routes=["anki", "anki_status", "anki_sync", "anki_deck_fields", "anki_import"],
    phone=["anki_status", "anki_sync", "anki_deck_fields", "anki_import"],
    emits=["decks", "vocab"],
    tier="core",
)
