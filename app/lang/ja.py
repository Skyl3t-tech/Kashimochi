"""Japanese: MeCab (fugashi + UniDic) for words and readings, JMdict for meanings."""
import re

from .base import Language
from .kana import furigana, is_kanji, romaji, to_hiragana

POS = {"名詞": "noun", "動詞": "verb", "形容詞": "adjective", "形状詞": "na-adjective", "副詞": "adverb",
       "代名詞": "pronoun", "連体詞": "determiner"}


class Japanese(Language):
    code = "ja"
    name = "Japanese"
    native = "日本語"
    script = re.compile(r"[぀-ヿ一-鿿㐀-䶿々]")
    reading_name = "Furigana"

    def __init__(self, dict_dir, extra_dir=None):
        super().__init__(dict_dir, extra_dir)
        import fugashi
        self.tagger = fugashi.Tagger()

    def lemma_of(self, word):
        f = word.feature
        base = getattr(f, "orthBase", None) or ""
        if not base or base == "*":
            base = (f.lemma or word.surface).split("-")[0]
        return base

    def analyze(self, text):
        segs, pos = [], 0
        words = self.tagger(text)
        prev = None
        for w in words:
            surface = w.surface
            start = text.find(surface, pos)
            if start > pos:
                segs.append({"t": text[pos:start]})  # spaces the tagger skipped
            pos = (start if start >= 0 else pos) + len(surface)
            f = w.feature
            seg = {"t": surface}
            kana = f.kana if f.kana and f.kana != "*" else ""
            if kana and any(is_kanji(c) for c in surface):
                seg["rb"] = [list(p) for p in furigana(surface, kana)]
            if kana:
                seg["ro"] = romaji(kana)
            p1, p2 = f.pos1, f.pos2
            kind = POS.get(p1)
            auxiliary = p2 == "非自立可能" and prev is not None and prev.feature.pos1 in ("助詞", "動詞") and \
                prev.surface in ("て", "で", "ちゃ", "じゃ")
            if kind and p2 not in ("数詞",) and not auxiliary and self.in_script(surface):
                lemma = self.lemma_of(w)
                lform = to_hiragana(f.lForm) if getattr(f, "lForm", None) and f.lForm != "*" else ""
                seg["w"] = [{"k": lemma, "p": kind, **({"r": lform} if lform and lform != lemma else {}),
                             **({"n": True} if p2 == "固有名詞" else {})}]
            segs.append(seg)
            prev = w
        if pos < len(text):
            segs.append({"t": text[pos:]})
        return segs

    def romanize(self, text):
        return " ".join(romaji(w.feature.kana) if w.feature.kana and w.feature.kana != "*" else w.surface
                        for w in self.tagger(text))

    def same_reading(self, a, b):
        return to_hiragana(a or "") == to_hiragana(b or "")

    def word_reading(self, lemma, entry=None, hint=None):
        reading = entry["reading"] if entry and entry.get("reading") else (hint or "")
        if not reading:
            ws = list(self.tagger(lemma))
            reading = to_hiragana("".join((w.feature.kana if w.feature.kana and w.feature.kana != "*" else w.surface)
                                          for w in ws))
        return reading if reading != lemma else ""
