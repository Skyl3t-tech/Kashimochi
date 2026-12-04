"""Numbered pinyin (ni3 hao3) to tone marks (nǐ hǎo)."""
import re

MARKS = {"a": "āáǎà", "e": "ēéěè", "i": "īíǐì", "o": "ōóǒò", "u": "ūúǔù", "ü": "ǖǘǚǜ"}


def syllable(s):
    m = re.fullmatch(r"([A-Za-zü:]+)([1-5])", s)
    if not m:
        return s.replace("u:", "ü").replace("U:", "Ü")
    body, tone = m.group(1).replace("u:", "ü").replace("v", "ü"), int(m.group(2))
    if tone == 5:
        return body
    low = body.lower()
    if "a" in low:
        i = low.index("a")
    elif "e" in low:
        i = low.index("e")
    elif "ou" in low:
        i = low.index("o")
    else:
        i = max(low.rfind(v) for v in "iouü")
        if i < 0:
            return body
    ch = MARKS[low[i]][tone - 1]
    if body[i].isupper():
        ch = ch.upper()
    return body[:i] + ch + body[i + 1:]


def numbered_to_marks(text):
    return " ".join(syllable(p) for p in text.split())
