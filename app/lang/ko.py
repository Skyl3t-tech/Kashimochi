"""Korean: Kiwi for morphemes, Kengdic for meanings, Revised Romanization."""
import re
from collections import namedtuple

from .base import Language

CONTENT = {"NNG", "NNP", "NP", "VV", "VA", "VV-I", "VA-I", "VV-R", "VA-R", "MAG", "XR", "MM", "VX"}
POS = {"NNG": "noun", "NNP": "name", "NP": "pronoun", "VV": "verb", "VV-I": "verb", "VV-R": "verb", "VA": "adjective",
       "VA-I": "adjective", "VA-R": "adjective", "MAG": "adverb", "XR": "root", "MM": "determiner", "VX": "auxiliary"}
Token = namedtuple("Token", "form tag start len")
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
        try:
            from kiwipiepy import Kiwi
        except ImportError:
            try:  # a phone: the same Kiwi through its Android library
                from .ko_java import Kiwi
                self.kiwi = Kiwi()
            except Exception as e:  # lines and romanization, no word splitting
                print(f"Korean words: Kiwi isn't available ({type(e).__name__}: {e})")
                self.kiwi = None
        else:
            self.kiwi = Kiwi()

    def tokens(self, text):
        """Kiwi's pieces, with two that Kiwi cuts differently from one version to the next made whole: 지우지 | 못해
        (못하: one helper verb, not the words 못 and 하다) and 주세 | 요 (one ending)."""
        out = []
        for t in self._pieces(text) if self.kiwi is not None else []:
            t = Token(t.form, t.tag, t.start, t.len)
            last, before = out[-1] if out else None, out[-2] if len(out) > 1 else None
            if last and before and last.form == "못" and last.tag == "MAG" and before.tag == "EC" and before.form == "지" \
                    and t.form == "하" and t.start == last.start + last.len:
                out[-1] = Token("못하", "VX", last.start, last.len + t.len)
            elif last and t.form == "요" and t.tag == "JX" and last.tag in ("EC", "EF") and t.start == last.start + last.len:
                out[-1] = Token(last.form + "요", "EF", last.start, last.len + t.len)
            else:
                out.append(t)
        return out

    def _pieces(self, text):
        """Kiwi's analysis; words written apart that it takes for one name (반짝반짝 작은 별, a song's title) are analysed one
        by one, so each can be looked up."""
        for t in self.kiwi.tokenize(text):
            part = text[t.start:t.start + t.len]
            if t.tag == "NNP" and " " in part.strip():
                for m in re.finditer(r"\S+", part):
                    for x in self.kiwi.tokenize(m.group()):
                        yield Token(x.form, x.tag, t.start + m.start() + x.start, x.len)
            else:
                yield t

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
        tokens = self.tokens(text)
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
        떨림을 -> 떨림 (from 떨리다), 끓이면 -> 끓이면 (from 끓이다). The helper verbs after it belong to it, as in
        Japanese (探してる): 지우지 못해 (from 지우다), 울고 있어 (from 울다)."""
        tokens = self.tokens(text)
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
            stop = max(stop, end)
            if pos in ("verb", "adjective"):
                stop = self._with_helpers(tokens, start, stop)
            form = text[start:stop]
            how = self._how([t for t in tokens if start <= t.start < stop]) if pos in ("verb", "adjective") else ""
            parts = self._contraction(text, tokens, start, end, word_end)
            if lemma not in out and self.in_script(form):
                out[lemma] = (form, pos, how, parts)
        return out

    @staticmethod
    def _with_helpers(tokens, start, stop):
        """Where a verb ends with the helper verbs written apart after it (each with its endings): 지우지 | 못해."""
        rest = [t for t in tokens if t.start >= stop]
        while rest and rest[0].tag.startswith("VX"):
            stop = rest[0].start + rest[0].len
            i = 1
            while i < len(rest) and (rest[i].tag.startswith(("E", "VX")) and rest[i].start <= stop):
                stop = max(stop, rest[i].start + rest[i].len)
                i += 1
            rest = rest[i:]
        return stop

    @staticmethod
    def _how(tags):
        """The same names as the Japanese cards': must, negative, ongoing, noun form, describing form, past."""
        pairs = [(a.form, b.form) for a, b in zip(tags, tags[1:]) if b.tag.startswith("VX")]
        if any(a in ("어야", "아야", "여야") and b in ("하", "되") for a, b in pairs):
            return "must"  # 가야 해
        if any(b in ("않", "못하", "말") for _, b in pairs):
            return "negative"  # 지우지 못해, 가지 마
        last = tags[-1].tag if tags else ""
        if any(t.tag == "ETN" for t in tags):
            return "noun form"  # 떨림, 사랑하기
        if any(a == "고" and b == "있" for a, b in pairs):
            return "ongoing"  # 울고 있어
        if last == "ETM":
            return "describing form"  # 향한 맘, 예쁜 입술
        if any(t.tag == "EP" and t.form in ("었", "았", "였", "ㅆ", "었었", "았었") for t in tags):
            return "past"
        return ""

    @staticmethod
    def _contraction(text, tokens, start, end, word_end):
        """A word written together with its particle, e.g. 날 = 나 + 를, 그건 = 그거 + 은, 내 = 나 + 의, 내가 = 나 + 가."""
        word = next((t for t in tokens if t.start == start and not t.tag.startswith(("J", "E", "S"))), None)
        if word is None or word.tag not in ("NP", "NNG", "NNB", "NNP"):
            return ""
        parts = [t for t in tokens if t.tag.startswith("J") and start <= t.start < word_end]
        if not parts:
            return ""
        p = parts[0]
        written = text[start:start + word.len]
        squeezed = p.start < start + word.len  # the particle is inside the word's last syllable (날, 그건, 내)
        if not squeezed and written == word.form:
            return ""  # written in full (너를, 나의): nothing to explain
        last = word.form[-1]
        coda = 0xAC00 <= ord(last) <= 0xD7A3 and (ord(last) - 0xAC00) % 28 != 0
        full = {"ᆯ": "을" if coda else "를", "ᆫ": "은" if coda else "는"}.get(p.form, p.form)
        joined = text[start:p.start + max(p.len, 1)] if squeezed else text[start:p.start + p.len]
        return f"{word.form} + {full} = {joined}"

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
