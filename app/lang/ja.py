"""Japanese: MeCab (fugashi + UniDic) for words and readings, JMdict for meanings.

SONG_READINGS, reading_of(), Japanese.reading_options(): Provenance: tobi-engine 0.72.0, tobi_engine/lang/ja.py lines 41–53 and 129–168, written by V; published under this repo's GPL-3.0 on 2026-12-19 (F16 "publish")
(only those lines were read; the rest of this file is 1.10.2's, with its fixes: 正義 せいぎ, 一途 いちず, 君 after ねえ).
"""
import re
from pathlib import Path

from .base import Language
from .kana import furigana, is_kanji, romaji, to_hiragana

POS = {"名詞": "noun", "動詞": "verb", "形容詞": "adjective", "形状詞": "na-adjective", "副詞": "adverb",
       "代名詞": "pronoun", "連体詞": "determiner"}


# Readings as they're usually said and sung, where the dictionary (UniDic) picks a formal or rarer one,
# e.g. 私 is わたくし in UniDic, but almost always わたし in songs.
COMMON = {"私": ("ワタシ", "わたし"), "私達": ("ワタシタチ", "わたしたち"), "明日": ("アシタ", "あした"), "僕等": ("ボクラ", "ぼくら"),
          "貴女": ("アナタ", "あなた"), "明後日": ("アサッテ", "あさって"), "一昨日": ("オトトイ", "おととい"),
          "一途": ("イチズ", "いちず")}  # 一途 いっと only in rare set phrases; いちず in songs
# 何 is なに before these (何を, 何が, 何も, 何か…), なん before others (何で, 何だ, 何と…)
NANI_BEFORE = ("を", "が", "も", "か", "に", "へ", "より", "一", "ひと")
# after の, 側 is usually そば (君の側に) and 間 あいだ (二人の間)
AFTER_NO = {"側": ("ソバ", "そば"), "間": ("アイダ", "あいだ")}


# Readings songs often give these words, besides the dictionary's (gikun: 運命 sung さだめ, 宇宙 そら). They're only
# offered: the lyric timing keeps one when the singer's voice fits it clearly better (aligner.choose_readings, F16).
SONG_READINGS = {"運命": ("さだめ",), "宇宙": ("そら",), "地球": ("ほし",), "未来": ("あした",), "永遠": ("とわ",),
                 "瞬間": ("とき",), "時間": ("とき",), "理由": ("わけ",), "現在": ("いま",), "本気": ("まじ",),
                 "強敵": ("とも",), "故郷": ("ふるさと", "こきょう"), "本当": ("ほんと", "ほんとう"), "明日": ("あした", "あす")}


def reading_of(seg):
    """A word's whole reading in hiragana, from its furigana ("" without any)."""
    rb = seg.get("rb") or []
    return "".join(r or to_hiragana(t) for t, r in rb) if any(r for _, r in rb) else ""


_TAGGER = []


def new_tagger():
    """MeCab with UniDic (fugashi); on a phone without it, Janome in UniDic's terms (lang/ja_janome.py)."""
    try:
        import fugashi
    except ImportError:
        from .ja_janome import Tagger
        return Tagger()
    return fugashi.Tagger()


_AS_WORD = {}


def name_as_word(w):
    """UniDic sometimes reads a common word as a first name when it stands alone (正義 マサヨシ, not セイギ). For a
    token tagged as a person's name: the reading it gets as a common word (tagged again with は after it), or None
    when it's a real name (健太, 美咲 stay names)."""
    f = w.feature
    if getattr(f, "pos2", "") != "固有名詞" or getattr(f, "pos3", "") != "人名" or len(w.surface) < 2 or \
            not any(is_kanji(c) for c in w.surface):  # (one kanji alone is too often both: 翔, 光)
        return None
    if w.surface not in _AS_WORD:
        if not _TAGGER:
            _TAGGER.append(new_tagger())
        again = list(_TAGGER[0](w.surface + "は"))
        g = again[0].feature if again and again[0].surface == w.surface else None
        _AS_WORD[w.surface] = (g.kana, g.lemma) if g is not None and g.pos2 != "固有名詞" and g.kana not in (None, "*") \
            else None
    return _AS_WORD[w.surface]


def sung_kana(words, i):
    """The reading of words[i] as it's usually said, looking at its neighbours when it depends on them."""
    w = words[i]
    f = w.feature
    kana = f.kana if f.kana and f.kana != "*" else ""
    if w.surface in COMMON:
        return COMMON[w.surface][0]
    as_word = name_as_word(w)
    if as_word:
        return as_word[0]
    nxt = words[i + 1].surface if i + 1 < len(words) else ""
    prv = words[i - 1].surface if i > 0 else ""
    if w.surface == "何" and nxt.startswith(NANI_BEFORE):
        return "ナニ"
    if w.surface in AFTER_NO and prv == "の":
        return AFTER_NO[w.surface][0]
    if w.surface == "君" and f.pos1 == "接尾辞" and not (i and words[i - 1].feature.pos1 == "名詞" and
                                                       re.search(r"[一-鿿々ァ-ヿ]", prv)):
        return "キミ"  # くん after a name (田中君, 新八君: a noun in kanji or katakana); ねえ君 is きみ
    if w.surface == "等" and prv in ("僕", "君", "俺", "お前", "彼", "私"):
        return "ラ"  # 僕等 = ぼくら
    if f.pos1 == "助詞" and getattr(f, "pron", None) and f.pron != "*":
        return f.pron  # the particles は, へ, を said わ, え, お
    return kana


# spoken words written short in lyrics: the full word they stand for
COLLOQUIAL = {"やっぱ": "やっぱり", "あたし": "わたし", "すげー": "すごい", "すげえ": "すごい", "なんか": "なにか"}


def romaji_before(kana, following):
    """romaji() of a word whose last っ doubles the next word's first consonant: いっ before た -> it."""
    if not kana.endswith(("ッ", "っ")):
        return romaji(kana)
    after = romaji(following)
    both = romaji(kana + following)
    return both[:len(both) - len(after)] if after[:1].isascii() and after[:1].isalpha() else romaji(kana[:-1])


def unsqueezed(tok):
    """A contracted ending as it's written in full: ちゃう -> てしまう, てる -> ている, なきゃ -> なければ. None if it isn't one."""
    t, f = tok.surface, tok.feature
    base = getattr(f, "orthBase", "") or ""
    if base in ("ちゃう", "じゃう") and len(t) >= 2:
        return ("て" if t[0] == "ち" else "で") + "しま" + t[2:]
    if f.pos1 == "助詞" and f.pos2 == "接続助詞" and t in ("ちゃ", "じゃ"):
        return "ては" if t == "ちゃ" else "では"
    if base in ("てく", "でく") or (f.lemma == "てく"):
        return t[0] + "い" + t[1:]
    if base in ("とく", "どく"):
        return ("て" if t[0] == "と" else "で") + "お" + t[1:]
    if f.lemma == "てる" and t[:1] in ("て", "で"):
        return t[0] + "い" + t[1:]
    if t in ("なきゃ", "なけりゃ"):
        return "なければ"
    return None


class Japanese(Language):
    code = "ja"
    name = "Japanese"
    native = "日本語"
    script = re.compile(r"[぀-ヿ一-鿿㐀-䶿々]")
    reading_name = "Furigana"

    def __init__(self, dict_dir, extra_dir=None):
        super().__init__(dict_dir, extra_dir)
        self._usual = {}

    @property
    def tagger(self):
        return self.tool(new_tagger)

    @classmethod
    def tool_files(cls):
        try:
            import unidic_lite
        except ImportError:
            return []
        return [Path(unidic_lite.DICDIR) / f for f in ("sys.dic", "matrix.bin")]

    def usual(self, word):
        """A word by itself -> (its usual spelling, its usual reading in hiragana): いる -> 居る, よい -> 良い, 里 -> さと."""
        if word not in self._usual:
            ws = list(self.tagger(word))
            f = ws[0].feature if len(ws) == 1 else None
            kana = f.kana if f is not None and f.kana and f.kana != "*" else ""
            self._usual[word] = ((f.lemma or "").split("-")[0] if f is not None else "", to_hiragana(kana))
        return self._usual[word]

    def lookup(self, word, limit=4, reading=None):
        """The dictionary ranks words written alike by their number only: the one meant comes first (いる: 居る, not 射る).
        reading: how it's read, or, for a word written in kana, the spelling its line showed it stands for (analyze's
        "h": きく in 声をきく -> 聞く)."""
        spelled = reading if reading and any(is_kanji(c) for c in reading) else ""
        reading = "" if spelled else reading
        found = super().lookup(word, max(limit, 24), reading)
        if len(found) > 1:
            head, kana = (spelled, "") if spelled else self.usual(word)
            want = reading or (kana if any(is_kanji(c) for c in word) else "")
            found.sort(key=lambda e: (bool(want) and not self.same_reading(e.get("reading"), want), e["head"] != head))
        return found[:limit]

    @staticmethod
    def spelled(w, lemma):
        """For a word written in kana: the kanji it stands for in this line, as UniDic reads it ("" when it has none)."""
        full = (w.feature.lemma or "").split("-")[0]
        return full if full != lemma and any(is_kanji(c) for c in full) and not any(is_kanji(c) for c in lemma) else ""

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
                seg["ro"] = romaji_before(kana, sung_kana(words, i + 1) if i + 1 < len(words) else "")
            p1, p2 = f.pos1, f.pos2
            kind = POS.get(p1)
            auxiliary = p2 == "非自立可能" and prev is not None and prev.feature.pos1 in ("助詞", "動詞") and \
                prev.surface in ("て", "で", "ちゃ", "じゃ")
            if kind and p2 not in ("数詞",) and not auxiliary and self.in_script(surface):
                lemma = self.lemma_of(w)
                lform = to_hiragana(f.lForm) if getattr(f, "lForm", None) and f.lForm != "*" else ""
                if surface in COMMON:
                    lform = COMMON[surface][1]
                as_word = name_as_word(w)
                if as_word:  # a common word UniDic took for a name: the word, not the name
                    lform, lemma, p2 = to_hiragana(as_word[0]), as_word[1].split("-")[0], "普通名詞"
                seg["w"] = [{"k": lemma, "p": kind, **({"r": lform} if lform and lform != lemma else {}),
                             **({"h": spelled} if (spelled := self.spelled(w, lemma)) else {}),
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
            # contractions in the form, written out in full: 忘れちゃう = 忘れてしまう, 見りゃ = 見れば
            full, short = w.surface, False
            if w.surface.endswith("りゃ") and kind == "verb":
                full, short = w.surface[:-2] + "れば", True
            for nx in words[i + 1:i + 1 + len(ends)]:
                u = unsqueezed(nx)
                full += u if u is not None else nx.surface
                short = short or u is not None
            parts = f"{full} = {form}" if short and full != form else ""
            if kind == "verb" and any(e in ("なきゃ", "なけりゃ", "なければ") for e in ends) or "なくちゃ" in form or "なくては" in form:
                how = "must"  # 行かなきゃ: have to go
            if not parts and w.surface in COLLOQUIAL:
                parts = f"{COLLOQUIAL[w.surface]} = {w.surface}"
            lemma = self.lemma_of(w)
            if lemma not in out:
                out[lemma] = (form, kind, how, parts)
        return out

    def romanize(self, text):
        words = list(self.tagger(text))
        kana, out = [sung_kana(words, i) for i in range(len(words))], ""
        for i, w in enumerate(words):
            out += romaji_before(kana[i], kana[i + 1] if i + 1 < len(words) else "") if kana[i] else w.surface
            out += "" if kana[i].endswith(("ッ", "っ")) else " "  # いっ|た is one word to read: itta
        return out.strip()

    def same_reading(self, a, b):
        return to_hiragana(a or "") == to_hiragana(b or "")

    def word_reading(self, lemma, entry=None, hint=None):
        reading = entry["reading"] if entry and entry.get("reading") else (hint or "")
        reading = "" if any(is_kanji(c) for c in reading) else reading  # (a spelling, not a reading)
        if not reading:
            ws = list(self.tagger(lemma))
            reading = to_hiragana("".join(sung_kana(ws, i) or w.surface for i, w in enumerate(ws)))
        return reading if reading != lemma else ""

    def reading_options(self, segs, n=8, most=5):
        """For each word with kanji: the readings it could be sung with, the one it has first ({seg index: [hiragana]}),
        from the dictionary's other analyses of the line (MeCab n-best) and SONG_READINGS. Words with one reading
        are left out. A dictionary reading less than half as long as the first one isn't offered."""
        text = "".join(sg.get("t", "") for sg in segs)
        spans, pos = {}, 0
        for k, sg in enumerate(segs):
            w = sg.get("t", "")
            if reading_of(sg):
                spans[(pos, pos + len(w))] = k
            pos += len(w)
        opts = {k: [reading_of(segs[k])] for k in spans.values()}

        def add(k, r):
            if r and r not in opts[k]:
                opts[k].append(r)
        try:
            analyses = self.tagger.nbestToNodeList(text, n) if spans else []
        except (RuntimeError, ValueError):
            analyses = []
        for nodes in analyses:
            p = 0
            for nd in nodes:
                at = text.find(nd.surface, p)
                if at < 0:
                    break
                p = at + len(nd.surface)
                k = spans.get((at, p))
                kana = getattr(nd.feature, "kana", None)
                if k is not None and kana and kana != "*" and nd.feature.pos2 != "固有名詞":  # not as a name
                    r = to_hiragana(kana)
                    # not a reading less than half as long as the word's own: one kanji's reading of another word
                    # (話 わ from 電話, 私 し from 私立) can fit the voice by leaving sung sounds out (V's songs, DW-12)
                    if 2 * len(r) >= len(opts[k][0]):
                        add(k, r)
        for k in opts:
            for r in SONG_READINGS.get(segs[k].get("t", ""), ()):
                add(k, r)
        return {k: v[:most] for k, v in opts.items() if len(v) > 1}
