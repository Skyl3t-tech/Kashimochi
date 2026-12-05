"""Japanese: MeCab (fugashi + UniDic) for words and readings, JMdict for meanings."""
import re

from .base import Language
from .kana import furigana, is_kanji, romaji, to_hiragana

POS = {"名詞": "noun", "動詞": "verb", "形容詞": "adjective", "形状詞": "na-adjective", "副詞": "adverb",
       "代名詞": "pronoun", "連体詞": "determiner"}


# Readings as they're usually said and sung, where the dictionary (UniDic) picks a formal or rarer one,
# e.g. 私 is わたくし in UniDic, but almost always わたし in songs.
COMMON = {"私": ("ワタシ", "わたし"), "私達": ("ワタシタチ", "わたしたち"), "明日": ("アシタ", "あした"), "僕等": ("ボクラ", "ぼくら"),
          "貴女": ("アナタ", "あなた"), "明後日": ("アサッテ", "あさって"), "一昨日": ("オトトイ", "おととい")}
# 何 is なに before these (何を, 何が, 何も, 何か…), なん before others (何で, 何だ, 何と…)
NANI_BEFORE = ("を", "が", "も", "か", "に", "へ", "より", "一", "ひと")
# after の, 側 is usually そば (君の側に) and 間 あいだ (二人の間)
AFTER_NO = {"側": ("ソバ", "そば"), "間": ("アイダ", "あいだ")}


def sung_kana(words, i):
    """The reading of words[i] as it's usually said, looking at its neighbours when it depends on them."""
    w = words[i]
    f = w.feature
    kana = f.kana if f.kana and f.kana != "*" else ""
    if w.surface in COMMON:
        return COMMON[w.surface][0]
    nxt = words[i + 1].surface if i + 1 < len(words) else ""
    prv = words[i - 1].surface if i > 0 else ""
    if w.surface == "何" and nxt.startswith(NANI_BEFORE):
        return "ナニ"
    if w.surface in AFTER_NO and prv == "の":
        return AFTER_NO[w.surface][0]
    if w.surface == "等" and prv in ("僕", "君", "俺", "お前", "彼", "私"):
        return "ラ"  # 僕等 = ぼくら
    if f.pos1 == "助詞" and getattr(f, "pron", None) and f.pron != "*":
        return f.pron  # the particles は, へ, を said わ, え, お
    return kana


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
        words = list(self.tagger(text))
        prev = None
        for i, w in enumerate(words):
            surface = w.surface
            start = text.find(surface, pos)
            if start > pos:
                segs.append({"t": text[pos:start]})  # spaces the tagger skipped
            pos = (start if start >= 0 else pos) + len(surface)
            f = w.feature
            seg = {"t": surface}
            kana = sung_kana(words, i)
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
                if surface in COMMON:
                    lform = COMMON[surface][1]
                seg["w"] = [{"k": lemma, "p": kind, **({"r": lform} if lform and lform != lemma else {}),
                             **({"n": True} if p2 == "固有名詞" else {})}]
            segs.append(seg)
            prev = w
        if pos < len(text):
            segs.append({"t": text[pos:]})
        return segs

    def word_forms(self, text):
        """Each word of the line as it's written there, with its endings: lemma -> (form, part of speech).
        探してる -> 探してる (from 探す), すれ違い -> すれ違い (from すれ違う)."""
        words = list(self.tagger(text))
        out = {}
        for i, w in enumerate(words):
            f = w.feature
            kind = POS.get(f.pos1)
            if not kind or f.pos2 == "数詞" or not self.in_script(w.surface):
                continue
            form, how, ends = w.surface, "", []
            if kind in ("verb", "adjective"):  # the endings that follow it in the line: 探し+て+る, 歌わ+ない, 寂し+さ
                for nx in words[i + 1:]:
                    g = nx.feature
                    if g.pos1 == "接尾辞" and g.pos2 == "名詞的" and nx.surface in ("さ", "み", "げ"):
                        form += nx.surface
                        how = "noun form"
                        break
                    if g.pos1 == "助動詞" or (g.pos1 == "助詞" and g.pos2 == "接続助詞" and nx.surface in ("て", "で", "ちゃ", "じゃ")) \
                            or (g.pos1 in ("動詞", "形容詞") and g.pos2 == "非自立可能"):
                        form += nx.surface
                        ends.append(nx.surface)
                    else:
                        break
                if not how:
                    how = "ongoing" if any(e in ("てる", "でる", "いる", "る") for e in ends) and ends[0] in ("て", "で", "てる", "でる") else \
                        "negative" if any(e.startswith(("な", "ぬ", "ず")) for e in ends) else \
                        "past" if any(e in ("た", "だ") for e in ends) else \
                        "te-form" if ends and ends[0] in ("て", "で") else ""
                    how = "negative" if any(e.startswith(("な", "ぬ", "ず")) for e in ends) else how
            lemma = self.lemma_of(w)
            if lemma not in out:
                out[lemma] = (form, kind, how, "")
        return out

    def romanize(self, text):
        words = list(self.tagger(text))
        return " ".join(romaji(k) if (k := sung_kana(words, i)) else w.surface for i, w in enumerate(words))

    def same_reading(self, a, b):
        return to_hiragana(a or "") == to_hiragana(b or "")

    def word_reading(self, lemma, entry=None, hint=None):
        reading = entry["reading"] if entry and entry.get("reading") else (hint or "")
        if not reading:
            ws = list(self.tagger(lemma))
            reading = to_hiragana("".join(sung_kana(ws, i) or w.surface for i, w in enumerate(ws)))
        return reading if reading != lemma else ""
