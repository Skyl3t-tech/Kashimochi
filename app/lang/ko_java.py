"""Kiwi on a phone: kiwipiepy has no Android build, so the same engine is called through Kiwi's own Android library
(KiwiHelp.java), with the same model (the kiwipiepy_model package). Same calls and results as kiwipiepy's
tokenize, for what lang/ko.py uses."""
from collections import namedtuple

Token = namedtuple("Token", "form tag start len")

# Kiwi's tag numbers (kr.pe.bab2min.Kiwi.POSTag, Kiwi 0.25), in order
TAGS = ("UN NNG NNP NNB VV VA MAG NR NP VX MM MAJ IC XPN XSN XSV XSA XSM XR VCP VCN SF SP SS SSO SSC SE SO SW SB SL SH "
        "SN W_URL W_EMAIL W_MENTION W_HASHTAG W_SERIAL W_EMOJI JKS JKC JKG JKO JKB JKV JKQ JX JC EP EF EC ETN ETM "
        "Z_CODA Z_SIOT").split()


def tag_name(n):
    """52 -> "ETM"; an irregular verb's or adjective's number is negative: -124 -> "VV-I"."""
    base = n & 0x7F
    name = TAGS[base] if base < len(TAGS) else "UN"
    return name + "-I" if n < 0 else name


def parse(out, text):
    """KiwiHelp.tokens' answer -> Tokens. Its places count UTF-16 units; Python's count characters (an emoji: 2, 1)."""
    at = None
    if any(ord(c) > 0xFFFF for c in text):
        at = {}
        u = 0
        for i, c in enumerate(text):
            at[u] = i
            u += 2 if ord(c) > 0xFFFF else 1
            at.setdefault(u - 1, i)
        at[u] = len(text)
    got = []
    for row in out.split("\n"):
        if not row:
            continue
        form, tag, start, n = row.rsplit("\t", 3)
        a, b = int(start), int(start) + int(n)
        if at:
            a, b = at.get(a, len(text)), at.get(b, len(text))
        got.append(Token(form, tag_name(int(tag)), a, b - a))
    return got


class Kiwi:
    def __init__(self):
        from java import jclass  # (ImportError anywhere but in the Android app)
        import kiwipiepy_model
        self.help = jclass("tech.skyl3t.songstudy.KiwiHelp")
        self.help.load(str(kiwipiepy_model.get_model_path()))

    def tokenize(self, text):
        return parse(str(self.help.tokens(text)), text)
