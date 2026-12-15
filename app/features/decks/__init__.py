"""Decks and their cards: making, filling, editing and formatting them, and .apkg files in and out."""
FEATURE = dict(
    name="decks",
    routes=["decks", "create_deck", "copy_decks_to_base", "update_deck", "delete_deck", "deck_for", "add_cards",
            "deck_notes", "update_note", "delete_notes", "suspend_cards", "reset_cards", "word_form",
            "format_status", "format_preview", "format_update", "format_keep", "format_revert",
            "export_deck", "import_preview", "import_commit"],
    phone=["decks", "create_deck", "copy_decks_to_base", "update_deck", "delete_deck", "add_cards", "deck_notes",
           "update_note", "delete_notes", "suspend_cards", "reset_cards", "word_form", "format_status",
           "format_preview", "format_update", "format_keep", "format_revert", "export_deck", "import_preview",
           "import_commit"],
    data=["library.db: decks, notes, cards"],
    emits=["deck_copy", "deck_delete", "decks", "vocab"],
    tier="core",
)
