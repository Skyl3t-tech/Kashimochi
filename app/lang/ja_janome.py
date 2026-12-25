"""Japanese words on a phone: a stand-in for fugashi's Tagger made from Janome (pure Python, Apache-2.0, with IPADIC).

fugashi (MeCab + UniDic) has no Android wheel (report B row 16); until one is built, lang/ja.py uses this where
fugashi can't be imported. It gives what ja.py reads from a token, in UniDic's terms: surface, feature.pos1–pos3, kana,
pron, lemma, orthBase, lForm. IPADIC's parts of speech are mapped to UniDic's names (名詞,代名詞 -> 代名詞, 名詞,接尾 ->
接尾辞, 名詞,形容動詞語幹 -> 形状詞, 記号 -> 補助記号…). Readings come from IPADIC: mostly the same as UniDic's, and
ja.py's own fixes (COMMON, 何, 君, particles said わ/え/お) apply on top. MeCab's n-best has no Janome equivalent: one
analysis only (reading_options then offers the song readings list).
Written for 2.0 (R4: Android fallback); no engine code.
"""
import functools
import threading

_LOCK = threading.Lock()
_TOK = []


def _tokenizer():
    with _LOCK:
        if not _TOK:
            from janome.tokenizer import Tokenizer
            _TOK.append(Tokenizer())
        return _TOK[0]


def _pos(ipadic):
    p = (ipadic.split(",") + ["*"] * 4)[:4]
    p1, p2, p3 = p[0], p[1], p[2]
    if p1 == "名詞":
        if p2 == "代名詞":
            return "代名詞", "*", "*"
        if p2 == "形容動詞語幹":
            return "形状詞", "一般", "*"
        if p2 == "接尾":
            return "接尾辞", "名詞的", p3
        if p2 == "数":
            return "名詞", "数詞", "*"
        if p2 == "非自立":
            return "名詞", "非自立可能", "*"
        if p2 == "固有名詞":
            return "名詞", "固有名詞", p3
        return "名詞", "普通名詞", p3
    if p1 in ("動詞", "形容詞"):
        if p2 == "非自立":
            return p1, "非自立可能", "*"
        if p2 == "接尾":
            return "接尾辞", "動詞的" if p1 == "動詞" else "形容詞的", "*"
        return p1, "一般", "*"
    if p1 == "接頭詞":
        return "接頭辞", "*", "*"
    if p1 == "記号":
        return "補助記号", "*", "*"
    if p1 == "フィラー":
        return "感動詞", "フィラー", "*"
    return p1, p2, p3  # 助詞 (格助詞, 接続助詞…), 助動詞, 副詞, 連体詞, 接続詞, 感動詞: the same names


@functools.lru_cache(maxsize=4096)
def _reading(text):
    toks = list(_tokenizer().tokenize(text))
    if not toks or any(t.reading in ("*", "") for t in toks):
        return "*"
    return "".join(t.reading for t in toks)


class Feature:
    __slots__ = ("pos1", "pos2", "pos3", "kana", "pron", "lemma", "orthBase", "lForm")

    def __init__(self, tok):
        self.pos1, self.pos2, self.pos3 = _pos(tok.part_of_speech)
        surface = tok.surface
        self.kana = tok.reading if tok.reading not in ("", None) else "*"
        self.pron = tok.phonetic if tok.phonetic not in ("", None) else self.kana
        base = tok.base_form if tok.base_form not in ("*", "", None) else surface
        self.lemma = self.orthBase = base
        self.lForm = self.kana if base == surface else _reading(base)


class Word:
    __slots__ = ("surface", "feature")

    def __init__(self, tok):
        self.surface = tok.surface
        self.feature = Feature(tok)


class Tagger:
    """tagger(text) -> [Word]; nbestToNodeList(text, n) -> [[Word]] (one analysis)."""
    def __call__(self, text):
        return [Word(t) for t in _tokenizer().tokenize(text or "")]

    def nbestToNodeList(self, text, n=1):
        return [self(text)]
