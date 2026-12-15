"""Which calls exist and who may make them (spec-rebuild §5; F42, F44). No knowledge of features: the server gives it
the manifests.

Caller classes:
  window  the app's own window (the per-launch token)
  phone   a paired phone on the Wi-Fi (its own key)
  guest   a party guest (KM remote; only the party's own calls, through /party/api/<call>)

Each manifest (app/features/<name>/__init__.py, FEATURE = dict(...)) lists its calls:
  routes  every /api/<name> the window may call (the default: window only)
  phone   the ones a paired phone may call too (a subset of routes)
  guest   the party's guest calls (party only; handled by PartyApi.party_call)
A name in no list does not exist for any caller: the server never calls a method only because it has that name.

Arguments are checked before the call: an argument that names a song, deck, card, take or source must be an id
(letters, digits, "-", "_", or a number; a language code too), so no caller can slip a folder or "../" into a file name built from it.
"""
import re
import threading

CLASSES = ("window", "phone", "guest")
_local = threading.local()

# arguments that are ids: a number, or a short name without separators or dots
ID_ARGS = {"id", "sid", "song_id", "source_id", "deck_id", "card_id", "target_deck_id", "song", "pl", "lang"}
ID_LIST_ARGS = {"ids", "songs", "note_ids", "langs"}
# take names: letters, digits, "-", "_" and dots (never first)
TAKE_ARGS = {"take"}
_ID = re.compile(r"[\w\-]{0,120}")
_TAKE = re.compile(r"[\w\-][\w.\-]{0,159}")


class Routes:
    def __init__(self, manifests):
        self.table = {}  # name -> set of caller classes
        self.guest = set()
        self.owner = {}
        for m in manifests:
            routes = list(m.get("routes") or [])
            for r in routes:
                if r in self.table:
                    raise ValueError(f"route {r} listed by both {self.owner[r]} and {m.get('name')}")
                self.table[r] = {"window"}
                self.owner[r] = m.get("name")
            for r in m.get("phone") or []:
                if r not in routes:
                    raise ValueError(f"{m.get('name')}: phone route {r} is not one of its routes")
                self.table[r].add("phone")
            self.guest |= set(m.get("guest") or [])

    def allowed(self, name, caller):
        return caller in self.table.get(name, ())

    def for_class(self, caller):
        return sorted(n for n, c in self.table.items() if caller in c)


def check_args(args):
    """Raises ValueError for an argument that should be an id but could name a file elsewhere."""
    if not isinstance(args, dict):
        raise ValueError("arguments must be an object")
    for k, v in args.items():
        if k in ID_ARGS:
            _id(k, v)
        elif k in ID_LIST_ARGS and v is not None:
            if not isinstance(v, list):
                raise ValueError(f"{k} must be a list")
            for x in v:
                _id(k, x)
        elif k in TAKE_ARGS and v is not None and not (isinstance(v, str) and _TAKE.fullmatch(v)):
            raise ValueError(f"{k} is not a take name")


def _id(k, v):
    if v is None or isinstance(v, bool):
        return
    if isinstance(v, int):
        return
    if not (isinstance(v, str) and _ID.fullmatch(v)):
        raise ValueError(f"{k} is not an id")


# the caller of the request being handled on this thread (set by the server around each call)
def set_caller(kind, who=""):
    _local.caller = (kind, who)


def caller():
    """-> (class, who): ("window", ""), ("phone", device id), ("guest", key), or ("none", "") outside a request."""
    return getattr(_local, "caller", ("none", ""))


def clear_caller():
    _local.caller = ("none", "")
