"""Language modules. To add a language, write a module with a Language subclass and list it here."""
import re
import threading

from .en import English
from .ja import Japanese
from .ko import Korean
from .zh import Chinese

LANGUAGES = {"ko": Korean, "ja": Japanese, "zh": Chinese, "en": English}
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
        return "en" if is_english(text) else ""
    if ko >= max(kana, han):
        return "ko"
    if kana and kana * 4 >= han * 0.5:
        return "ja"
    return "zh"


EN_COMMON = set("the you i to and a me my it in is that of on your be love we all for this so no know what with just do can don't i'm like oh baby yeah up now will go when get out are one never at was say not but feel time heart night back see want need".split())


def is_english(text):
    """Lyrics in the alphabet that are mostly common English words (French or Spanish lyrics aren't taken for it)."""
    words = re.findall(r"[a-z']+", text.lower())
    if len(words) < 4:
        return False
    return sum(1 for w in words if w in EN_COMMON) / len(words) >= 0.18


def choices():
    return [{"code": c, "name": L.name, "native": L.native} for c, L in LANGUAGES.items()]
