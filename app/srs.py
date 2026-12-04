"""Reviews with FSRS, the scheduler modern Anki uses."""
import json
from datetime import datetime, timedelta, timezone

from fsrs import Card, Rating, Scheduler, State

KINDS = {
    "recognition": "Word → meaning",
    "production": "Meaning → word",
    "listening": "Listen → word",
    "cloze": "Fill in the lyric",
    "sentence": "Read the line",
    "scene": "Watch → line",
}
WORD_KINDS = ["recognition", "production", "listening", "cloze"]


def now():
    return datetime.now(timezone.utc)


def iso(dt):
    return dt.astimezone(timezone.utc).isoformat()


def scheduler(retention=0.9):
    return Scheduler(desired_retention=float(retention))


def new_card():
    c = Card()
    return json.dumps(c.to_dict()), c.due.isoformat(), int(c.state)


def interval_text(delta):
    s = delta.total_seconds()
    if s < 3600:
        return f"{max(1, round(s / 60))} min"
    if s < 86400:
        return f"{round(s / 3600)} h"
    d = s / 86400
    if d < 30:
        return f"{round(d)} d"
    if d < 365:
        return f"{d / 30:.1f} mo".replace(".0 ", " ")
    return f"{d / 365:.1f} y".replace(".0 ", " ")


def preview(card_json, retention=0.9):
    """What each answer would do: {1: '1 min', 2: '6 min', 3: '10 min', 4: '3 d'}."""
    sch = scheduler(retention)
    t = now()
    out = {}
    for r in Rating:
        c = Card.from_dict(json.loads(card_json))
        c2, _ = sch.review_card(c, r, review_datetime=t)
        out[int(r)] = interval_text(c2.due - t)
    return out


def review(card_json, rating, retention=0.9, ms=None):
    sch = scheduler(retention)
    c = Card.from_dict(json.loads(card_json))
    c2, _ = sch.review_card(c, Rating(int(rating)), review_datetime=now(), review_duration=ms)
    return json.dumps(c2.to_dict()), c2.due.isoformat(), int(c2.state), (c2.stability or 0)


def stability(card_json):
    return Card.from_dict(json.loads(card_json)).stability or 0


def today_start_utc():
    local = datetime.now().astimezone()
    start = local.replace(hour=4, minute=0, second=0, microsecond=0)  # a new day starts at 4 am, like Anki
    if local < start:
        start -= timedelta(days=1)
    return start.astimezone(timezone.utc)


STATE_NAMES = {int(State.Learning): "learning", int(State.Review): "review", int(State.Relearning): "relearning"}
