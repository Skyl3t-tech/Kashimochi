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


def _answered(sch, card_json, rating, at, ms=None):
    """The card after an answer. While a word is being learned (or learned again), FSRS lets "Hard" repeat the same step
    without end, so the last card of a session came straight back each time (V, 23 Dec). Here Hard also moves on: to the
    next step after its shorter wait, and from the last step to a first interval in days, never longer than Good's."""
    c = Card.from_dict(json.loads(card_json))
    steps = {State.Learning: sch.learning_steps, State.Relearning: sch.relearning_steps}.get(c.state)
    hard, step = steps and rating == Rating.Hard, c.step or 0
    if hard and step >= len(steps) - 1:
        c.step = len(steps)  # past the last step: any pass ends the learning
    c2, _ = sch.review_card(c, rating, review_datetime=at, review_duration=ms)
    if hard and step < len(steps) - 1:
        c2.step = step + 1
    return c2


def preview(card_json, retention=0.9):
    """What each answer would do: {1: '1 min', 2: '6 min', 3: '10 min', 4: '3 d'}."""
    sch = scheduler(retention)
    t = now()
    out = {}
    for r in Rating:
        out[int(r)] = interval_text(_answered(sch, card_json, r, t).due - t)
    return out


def review(card_json, rating, retention=0.9, ms=None):
    c2 = _answered(scheduler(retention), card_json, Rating(int(rating)), now(), ms)
    return json.dumps(c2.to_dict()), c2.due.isoformat(), int(c2.state), (c2.stability or 0)


def stability(card_json):
    return Card.from_dict(json.loads(card_json)).stability or 0


def today_start_utc():
    local = datetime.now().astimezone()
    start = local.replace(hour=4, minute=0, second=0, microsecond=0)  # a new day starts at 4 am, like Anki
    if local < start:
        start -= timedelta(days=1)
    return start.astimezone(timezone.utc)
