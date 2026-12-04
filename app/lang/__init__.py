"""Language modules. To add a language, write a module with a Language subclass and list it here."""
import threading

from .ja import Japanese
from .ko import Korean
from .zh import Chinese

LANGUAGES = {"ko": Korean, "ja": Japanese, "zh": Chinese}
_cache, _lock = {}, threading.Lock()


EXTRA_DIR = None


def get(code, dict_dir):
    with _lock:
        if code not in _cache:
            _cache[code] = LANGUAGES[code](dict_dir, EXTRA_DIR)
        return _cache[code]


def detect(text):
    """Best guess of the lyrics' language from the characters used."""
    ko = sum(1 for c in text if "가" <= c <= "힣")
    kana = sum(1 for c in text if "぀" <= c <= "ヿ")
    han = sum(1 for c in text if "一" <= c <= "鿿")
    if not (ko or kana or han):
        return ""
    if ko >= max(kana, han):
        return "ko"
    if kana and kana * 4 >= han * 0.5:
        return "ja"
    return "zh"


def choices():
    return [{"code": c, "name": L.name, "native": L.native} for c, L in LANGUAGES.items()]
