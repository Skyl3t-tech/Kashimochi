"""Chinese: jieba for words, pypinyin for readings, CC-CEDICT for meanings.
Works with simplified and traditional characters."""
import logging
import re

from .base import Language

POS = {"n": "noun", "v": "verb", "a": "adjective", "d": "adverb", "i": "idiom", "l": "expression", "t": "time word",
       "s": "place word", "r": "pronoun", "f": "direction", "vn": "verb", "an": "adjective", "ad": "adverb",
       "z": "descriptive", "b": "attribute", "j": "abbreviation"}
NAMES = {"nr", "ns", "nt", "nz", "nrt", "nrfg"}
NUMERALS = set("零一二三四五六七八九十百千万亿两〇幾几")
SKIP = {"u", "uj", "ul", "uz", "ud", "uv", "ug", "y", "e", "o", "x", "w", "p", "c", "m", "mq", "q", "eng", "k", "h"}


# spoken short forms, each standing for a longer word: 俩 = 两个
SHORT = {"俩": "两个", "仨": "三个", "甭": "不用", "啥": "什么", "咋": "怎么", "倆": "兩個", "這兒": "這裡", "这儿": "这里", "那儿": "那里", "那兒": "那裡"}


class Chinese(Language):
    code = "zh"
    name = "Chinese"
    native = "中文"
    script = re.compile(r"[一-鿿㐀-䶿]")
    reading_name = "Pinyin"
    romanization_name = "Pinyin"

    def __init__(self, dict_dir, extra_dir=None):
        super().__init__(dict_dir, extra_dir)
        import jieba
        import jieba.posseg
        jieba.setLogLevel(logging.WARNING)
        self.posseg = jieba.posseg
        from pypinyin import Style, pinyin
        self._pinyin, self._style = pinyin, Style.TONE

    def pinyin(self, text):
        return [p[0] for p in self._pinyin(text, style=self._style, heteronym=False, errors=lambda x: [c for c in x])]

    def known(self, word):
        db = self.db()
        return db is not None and db.execute("SELECT 1 FROM forms WHERE form = ? LIMIT 1", (word,)).fetchone() is not None

    def split(self, word):
        """jieba sometimes joins words it doesn't know (我爱你, 月亮代表): cut those into dictionary words."""
        if len(word) < 3 or self.known(word):
            return [word]
        parts, i = [], 0
        while i < len(word):
            for j in range(min(len(word), i + 6), i, -1):
                if j - i == 1 or self.known(word[i:j]):
                    parts.append(word[i:j])
                    i = j
                    break
        return parts

    def cut(self, text):
        for pair in self.posseg.cut(text):
            parts = self.split(pair.word) if self.in_script(pair.word) else [pair.word]
            if len(parts) == 1:
                yield pair.word, pair.flag
            else:
                for p in parts:
                    flags = [x.flag for x in self.posseg.cut(p)]
                    yield p, flags[0] if len(flags) == 1 else "?"

    def analyze(self, text):
        segs = []
        for word, flag in self.cut(text):
            seg = {"t": word}
            if self.in_script(word):
                py = self.pinyin(word)
                if len(py) == len(word):
                    seg["rb"] = [[c, p if self.script.match(c) else ""] for c, p in zip(word, py)]
                seg["ro"] = " ".join(py)
                kind = POS.get(flag) or POS.get(flag[:1])
                if flag in NAMES and not self.known(word):
                    kind = "name"
                elif flag in NAMES:
                    flag, kind = "n", "noun"
                elif not kind and (flag not in SKIP or flag == "m" and not set(word) <= NUMERALS) and self.known(word):
                    kind = "word"
                if kind:
                    seg["w"] = [{"k": word, "p": kind, **({"n": True} if kind == "name" else {})}]
            segs.append(seg)
        return segs

    def romanize(self, text):
        return " ".join(self.pinyin(text))

    def word_reading(self, lemma, entry=None, hint=None):
        if entry and entry.get("reading"):
            return entry["reading"]
        return " ".join(self.pinyin(lemma))

    def freq_key(self, lemma):
        return self.simplified(lemma)

    def simplified(self, word):
        db = self.db()
        if db is None:
            return word
        row = db.execute("SELECT e.head FROM forms f JOIN entries e ON e.id = f.id WHERE f.form = ? ORDER BY e.rank LIMIT 1",
                         (word,)).fetchone()
        return row[0] if row else word

    def word_forms(self, text):
        out = super().word_forms(text)
        for k, (form, pos, how, parts) in list(out.items()):
            if form in SHORT:
                out[k] = (form, pos, how, f"{SHORT[form]} = {form}")
        return out
