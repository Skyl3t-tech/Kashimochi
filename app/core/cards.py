"""Small helpers about cards shared by decks, review and Anki."""


def surface_tag(surface):
    return f"surface:{surface}" if surface else ""


def tag_surface(tags):
    for t in (tags or "").split():
        if t.startswith("surface:"):
            return t[8:]
    return ""


def song_label(n):
    return " — ".join(x for x in (n.get("song_title"), n.get("song_artist")) if x)
