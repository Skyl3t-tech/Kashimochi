"""Reviewing cards: what's due, answering, undoing, and the stats and forecast."""
FEATURE = dict(
    name="review",
    routes=["review_groups", "queue_counts", "review_next", "answer", "undo_answer", "card_state", "summary",
            "streak", "stats", "forecast"],
    data=["library.db: cards, reviews"],
    emits=[],
    tier="core",
)
