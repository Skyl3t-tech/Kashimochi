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


# one-character words read differently by what they are in the sentence, where pypinyin gives the other reading
AS_KIND = {("弹", "v"): "tán", ("彈", "v"): "tán", ("数", "v"): "shǔ", ("數", "v"): "shǔ", ("种", "v"): "zhòng", ("種", "v"): "zhòng",
           ("长", "a"): "cháng", ("長", "a"): "cháng"}
TONES = str.maketrans("āáǎàēéěèīíǐìōóǒòūúǔùǖǘǚǜ", "aaaaeeeeiiiioooouuuuüüüü")


def last_neutral(reading):
    """The last syllable has no tone (gào su, péng you)."""
    last = (reading or "").split(" ")[-1]
    return " " in (reading or "") and last == last.translate(TONES)


class Chinese(Language):
    code = "zh"
    name = "Chinese"
    native = "中文"
    script = re.compile(r"[一-鿿㐀-䶿]")
    reading_name = "Pinyin"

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

    def same_reading(self, a, b):
        """The same but for a last syllable said without its tone: gào sù, gào su."""
        a, b = a or "", b or ""
        if a != b and (last_neutral(a) or last_neutral(b)):
            (x, _, p), (y, _, q) = a.rpartition(" "), b.rpartition(" ")
            return x == y and p.translate(TONES) == q.translate(TONES)
        return a == b

    def lookup(self, word, limit=4, reading=None):
        """Of two words written alike, the one said with a light last syllable is the everyday one: 告诉 gào su, to tell
        (gào sù: to press charges), 东西 dōng xi, thing (dōng xī: east and west)."""
        found = super().lookup(word, max(limit, 8), reading)
        if len(found) > 1:
            first = found[0].get("reading")
            found.sort(key=lambda e: 0 if last_neutral(e.get("reading")) and self.same_reading(e["reading"], first) else 1)
        return found[:limit]

    def said(self, word, flag=""):
        """A word's pinyin, one per character: the dictionary's light last syllable where it has one (péng you)."""
        py = self.pinyin(word)
        if (word, flag[:1]) in AS_KIND:
            return [AS_KIND[(word, flag[:1])]]
        if len(word) > 1 and len(py) == len(word) and self.db() is not None:
            for e in self.lookup(word, 1):
                if last_neutral(e["reading"]) and self.same_reading(e["reading"], " ".join(py)):
                    py[-1] = e["reading"].split(" ")[-1]
        return py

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
                py = self.said(word, flag)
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
                    seg["w"] = [{"k": word, "p": kind, **({"r": py[0]} if (word, flag[:1]) in AS_KIND else {}),
                                 **({"n": True} if kind == "name" else {})}]
            segs.append(seg)
        return segs

    def romanize(self, text):
        return " ".join(self.pinyin(text))

    def word_reading(self, lemma, entry=None, hint=None):
        if entry and entry.get("reading"):
            return entry["reading"]
        return " ".join(self.pinyin(lemma))

    def facts(self, lemmas):
        with self._lock:
            self._check_stamp()
            new = {w for w in lemmas if w not in self._facts}
            self._simple = self._ask(self.dict_path, "SELECT group_concat(form || char(31) || head, char(30)) FROM (SELECT "
                                     "f.form form, e.head head, MIN(e.rank) FROM forms f JOIN entries e ON e.id = f.id "
                                     "WHERE f.form IN ({}) GROUP BY f.form)", new)
            return super().facts(lemmas)

    def freq_keys(self, lemma):
        return (self._simple.get(lemma, lemma),)  # the frequency list is in simplified characters

    def word_forms(self, text):
        out = super().word_forms(text)
        for k, (form, pos, how, parts) in list(out.items()):
            if form in SHORT:
                out[k] = (form, pos, how, f"{SHORT[form]} = {form}")
        return out
