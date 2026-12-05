"""Korean: Kiwi for morphemes, Kengdic for meanings, Revised Romanization."""
import re

from .base import Language

CONTENT = {"NNG", "NNP", "NP", "VV", "VA", "VV-I", "VA-I", "VV-R", "VA-R", "MAG", "XR", "MM", "VX"}
POS = {"NNG": "noun", "NNP": "name", "NP": "pronoun", "VV": "verb", "VV-I": "verb", "VV-R": "verb", "VA": "adjective",
       "VA-I": "adjective", "VA-R": "adjective", "MAG": "adverb", "XR": "root", "MM": "determiner", "VX": "auxiliary"}
DERIVE = {"XSV": "verb", "XSA": "adjective", "XSA-I": "adjective", "XSA-R": "adjective"}

INITIAL = ["g", "kk", "n", "d", "tt", "r", "m", "b", "pp", "s", "ss", "", "j", "jj", "ch", "k", "t", "p", "h"]
MEDIAL = ["a", "ae", "ya", "yae", "eo", "e", "yeo", "ye", "o", "wa", "wae", "oe", "yo", "u", "wo", "we", "wi", "yu",
          "eu", "ui", "i"]
FINAL = ["", "k", "k", "k", "n", "n", "n", "t", "l", "k", "m", "l", "l", "l", "p", "l", "m", "p", "p", "t", "t", "ng",
         "t", "t", "k", "t", "p", "t"]
# the final's sound when the next syllable starts with ㅇ (it moves over): 밤이 -> bami
LIAISON = {1: "g", 2: "kk", 4: "n", 7: "d", 8: "r", 16: "m", 17: "b", 19: "s", 20: "ss", 22: "j", 23: "ch", 24: "k",
           25: "t", 26: "p", 27: "", 3: "ks", 5: "nj", 6: "n", 9: "lg", 10: "lm", 11: "lb", 13: "lt", 15: "r",
           18: "ps"}
NASAL = {"k": "ng", "t": "n", "p": "m"}  # 합니다 -> hamnida


def romanize_hangul(text):
    out, carry = [], None
    for i, c in enumerate(text):
        o = ord(c) - 0xAC00
        if not 0 <= o < 11172:
            out.append(c)
            carry = None
            continue
        ini, med, fin = o // 588, o % 588 // 28, o % 28
        onset = carry if carry is not None and ini == 11 else INITIAL[ini]
        carry = None
        nxt = ord(text[i + 1]) - 0xAC00 if i + 1 < len(text) else -1
        next_silent = 0 <= nxt < 11172 and nxt // 588 == 11
        coda = FINAL[fin]
        if 0 <= nxt < 11172 and nxt // 588 in (2, 6):
            coda = NASAL.get(coda, coda)
        if fin and next_silent and fin in LIAISON:
            carry, coda = LIAISON[fin], ""
        out.append(onset + MEDIAL[med] + coda)
    return "".join(out)


class Korean(Language):
    code = "ko"
    name = "Korean"
    native = "한국어"
    script = re.compile(r"[가-힣ᄀ-ᇿ㄰-㆏]")
    reading_name = "Romanization"

    def __init__(self, dict_dir, extra_dir=None):
        super().__init__(dict_dir, extra_dir)
        from kiwipiepy import Kiwi
        self.kiwi = Kiwi()

    def words_of(self, tokens):
        """Morphemes -> words, joining a noun or root with the 하다/스럽다 that makes it a verb."""
        words, i = [], 0
        while i < len(tokens):
            t = tokens[i]
            tag = t.tag
            if tag in CONTENT:
                nxt = tokens[i + 1] if i + 1 < len(tokens) else None
                if nxt is not None and nxt.tag in DERIVE and tag in ("NNG", "XR") and nxt.start == t.start + t.len:
                    words.append((t.start, nxt.start + nxt.len, t.form + nxt.form + "다", DERIVE[nxt.tag], False))
                    i += 2
                    continue
                if tag == "XR":
                    i += 1
                    continue
                lemma = t.form + "다" if tag.startswith(("VV", "VA", "VX")) else t.form
                if tag == "VX":
                    i += 1
                    continue
                words.append((t.start, t.start + t.len, lemma, POS.get(tag, ""), tag == "NNP"))
            i += 1
        return words

    def analyze(self, text):
        tokens = self.kiwi.tokenize(text)
        words = self.words_of(tokens)
        segs = []
        for m in re.finditer(r"\S+|\s+", text):
            a, b = m.span()
            chunk = m.group()
            if chunk.isspace():
                segs.append({"t": chunk})
                continue
            inside = [{"k": w[2], "p": w[3], **({"n": True} if w[4] else {})}
                      for w in words if a <= w[0] < b and self.in_script(w[2])]
            seg = {"t": chunk}
            if inside:
                seg["w"] = inside
            if self.in_script(chunk):
                seg["ro"] = romanize_hangul(chunk)
            segs.append(seg)
        return segs

    def word_forms(self, text):
        """Each word of the line as it's written there (without the particles after it): lemma -> (form, part of speech).
        떨림을 -> 떨림 (from 떨리다), 끓이면 -> 끓이면 (from 끓이다)."""
        tokens = self.kiwi.tokenize(text)
        words = self.words_of(tokens)
        out = {}
        for n, (start, end, lemma, pos, _) in enumerate(words):
            m = re.search(r"\S+", text[start:])
            word_end = start + (m.end() if m else 0)
            nxt = next((w[0] for w in words[n + 1:] if start < w[0] < word_end), word_end)  # 눈치채: 눈치 stops where 채 starts
            stop = start
            for t in tokens:
                if start <= t.start < nxt and not t.tag.startswith(("J", "S")):
                    stop = max(stop, t.start + t.len)  # the last piece that isn't a particle or punctuation
            form = text[start:max(stop, end)]
            tags = [t for t in tokens if start <= t.start < max(stop, end)]
            how = ""
            if pos in ("verb", "adjective"):
                if any(t.tag == "ETN" for t in tags):
                    how = "noun form"  # 떨림, 사랑하기
                elif any(t.tag == "ETM" for t in tags):
                    how = "describing form"  # 향한 맘, 예쁜 입술
                elif any(t.tag == "EP" and t.form in ("었", "았", "였", "ㅆ") for t in tags):
                    how = "past"
            if lemma not in out and self.in_script(form):
                out[lemma] = (form, pos, how)
        return out

    def romanize(self, text):
        return romanize_hangul(text)

    def word_reading(self, lemma, entry=None, hint=None):
        hanja = entry.get("reading") if entry else ""
        if hanja and not re.search(r"[\u4e00-\u9fff]", hanja):
            hanja = ""
        return romanize_hangul(lemma) + (f"  ·  {hanja}" if hanja else "")

    def zipf(self, lemma):
        z = super().zipf(lemma)
        for tail in ("하다", "스럽다", "롭다"):
            if not z and lemma.endswith(tail) and len(lemma) > len(tail):
                z = super().zipf(lemma[:-len(tail)])  # 사랑하다: as common as 사랑
        return z

    def freq_key(self, lemma):
        # the frequency list holds stems: 가다 -> 가, 사랑하다 -> 사랑하
        return lemma[:-1] if lemma.endswith("다") and len(lemma) > 1 else lemma
