"""English (and the alphabet): words split on letters and apostrophes, each word taken back to its dictionary form
with WordNet's rules (dreams -> dream, ran -> run, loving -> love), sung contractions explained (gonna = going to,
don't = do + not). Dictionary: Open English WordNet plus the small words it leaves out (dicts/en.db)."""
import re

from .base import Language

WORD = re.compile(r"[A-Za-z]+(?:['’][A-Za-z]+)*|['’][A-Za-z]+")
# WordNet's detachment rules, tried in order for each part of speech
RULES = {
    "noun": [("ies", "y"), ("ses", "s"), ("xes", "x"), ("zes", "z"), ("ches", "ch"), ("shes", "sh"), ("men", "man"), ("s", "")],
    "verb": [("ies", "y"), ("es", "e"), ("es", ""), ("ed", "e"), ("ed", ""), ("ing", "e"), ("ing", ""), ("s", ""),
             ("in'", ""), ("in'", "e"), ("in", ""), ("in", "e")],  # sung: lovin' -> love, runnin -> run
    "adjective": [("er", ""), ("est", ""), ("er", "e"), ("est", "e"), ("ier", "y"), ("iest", "y")],
}
# contracted endings: 'll = will, 're = are…
TAILS = {"'ll": "will", "'re": "are", "'ve": "have", "'m": "am", "'d": "would", "n't": "not", "'s": "is"}
WHOLE = {"can't": ("can", "not"), "won't": ("will", "not"), "shan't": ("shall", "not"), "ain't": ("am", "not")}
SUNG = {"gonna": "going to", "wanna": "want to", "gotta": "got to", "gimme": "give me", "lemme": "let me",
        "kinda": "kind of", "sorta": "sort of", "outta": "out of", "lotta": "lot of", "dunno": "do not know",
        "y'all": "you all", "'cause": "because", "cuz": "because", "'til": "until", "tryna": "trying to",
        "gotcha": "got you", "ya": "you", "'em": "them", "o'": "of"}
# not worth a card, and never a stand-out word
STOP = set("""a an the and or but so if as of to in on at by for from with into onto up down out off over under
about than then that this these those there here i me my mine myself you your yours yourself he him his himself
she her hers herself it its itself we us our ours ourselves they them their theirs themselves who whom whose
what which be am is are was were been being have has had having do does did doing done will would shall should
can could may might must not no yes oh ooh ah uh yeah hey la na da woah whoa mm hmm ha just""".split())
VOWELS = re.compile(r"[aeiouy]+", re.I)


def syllables(word):
    """Rough count of a word's sung syllables (vowel groups, a silent final e dropped), at least 1."""
    w = word.lower()
    n = len(VOWELS.findall(w))
    if w.endswith("e") and not w.endswith(("le", "ee", "ye")) and n > 1:
        n -= 1
    return max(1, n)


class English(Language):
    code = "en"
    name = "English"
    native = "English"
    script = re.compile(r"[A-Za-z]")
    reading_name = "Pronunciation"
    romanization_name = ""

    def _has(self, form):
        db = self.db()
        if db is None:
            return False
        return db.execute("SELECT 1 FROM forms WHERE form = ? LIMIT 1", (form,)).fetchone() is not None

    def _pos_of(self, form):
        db = self.db()
        if db is None:
            return ""
        r = db.execute("SELECT e.pos FROM forms f JOIN entries e ON e.id = f.id WHERE f.form = ? ORDER BY e.rank LIMIT 1",
                       (form,)).fetchone()
        return r[0] if r else ""

    def lemma(self, word):
        """(dictionary form, part of speech) of a word as sung."""
        w = word.lower().replace("’", "'").strip("'")
        if w == "i":
            return "I", "pronoun"
        if w in SUNG:
            return w, "contraction"
        if self._has(w):
            return self._head(w)
        for pos, rules in RULES.items():
            for tail, put in rules:
                if w.endswith(tail) and len(w) > len(tail) + 1:
                    base = w[:-len(tail)] + put
                    if self._has(base):
                        return self._head(base, "" if tail == "s" else pos)  # loves: its main part of speech
                    if tail in ("ed", "ing", "in'", "in", "er", "est") and len(base) > 2 and base[-1] == base[-2]:
                        if self._has(base[:-1]):  # stopped -> stop, running -> run
                            return self._head(base[:-1], pos)
        return w, ""

    def _head(self, form, pos=""):
        db = self.db()
        rows = db.execute("SELECT e.head, e.pos FROM forms f JOIN entries e ON e.id = f.id WHERE f.form = ? ORDER BY e.rank",
                          (form,)).fetchall()
        if pos:
            same = [r for r in rows if r[1] == pos]
            rows = same or rows
        if not rows:
            return form, pos
        head = rows[0][0]
        return (head if head.lower() == head else head), rows[0][1]

    def split(self, word):
        """A contracted word -> its parts' dictionary words: don't -> [do, not], I'll -> [I, will]."""
        w = word.lower().replace("’", "'")
        if w in WHOLE:
            return list(WHOLE[w])
        for tail, full in TAILS.items():
            if w.endswith(tail) and len(w) > len(tail):
                head = w[:-len(tail)]
                if tail == "'s" and head not in ("it", "he", "she", "that", "what", "there", "here", "who", "where", "how", "let"):
                    return [head]  # possessive: love's -> love
                if head == "let" and tail == "'s":
                    return ["let", "us"]
                return [head, full]
        return [w]

    def analyze(self, text):
        segs, at = [], 0
        for m in WORD.finditer(text):
            if m.start() > at:
                segs.append({"t": text[at:m.start()]})
            word = m.group()
            ws = []
            for i, part in enumerate(self.split(word)):
                lem, pos = self.lemma(part)
                if not lem or not re.search(r"[a-z]", lem, re.I):
                    continue
                name = (word[:1].isupper() and m.start() > 0 and text[:m.start()].strip()[-1:] not in ".!?"
                        and not self._has(word.lower()) and lem == word.lower())
                ws.append({"k": lem if not name else word, "p": "name" if name else pos, **({"n": True} if name else {})})
            seg = {"t": word}
            if ws:
                seg["w"] = ws
            segs.append(seg)
            at = m.end()
        if at < len(text):
            segs.append({"t": text[at:]})
        return segs

    def word_forms(self, text):
        """lemma -> (as written in the line, part of speech, how, contraction): dreams -> dream "plural",
        don't -> do "do + not = don't", gonna -> "going to = gonna"."""
        out = {}
        for m in WORD.finditer(text):
            word = m.group()
            low = word.lower().replace("’", "'")
            parts = self.split(word)
            for part in parts:
                lem, pos = self.lemma(part)
                if lem in out:
                    continue
                how, explain = "", ""
                if low in SUNG:
                    explain = f"{SUNG[low]} = {word}"
                elif len(parts) > 1 and low not in (p.lower() for p in parts):
                    explain = f"{' + '.join(parts)} = {word}"
                elif part.lower() != lem.lower():
                    p = part.lower()
                    if pos == "noun" and p.endswith("s"):
                        how = "plural"
                    elif pos == "verb" and p.endswith(("ing", "in'", "in")):
                        how = "-ing form"
                    elif pos == "verb" and (p.endswith("ed") or self._irregular(p)):
                        how = "past"
                    elif pos == "verb" and p.endswith("s"):
                        how = "he/she/it form"
                    elif pos == "adjective" and p.endswith(("er", "ier")):
                        how = "comparative"
                    elif pos == "adjective" and p.endswith("est"):
                        how = "superlative"
                out[lem] = (part if len(parts) > 1 else word, pos, how, explain)
        return out

    def _irregular(self, form):
        lem, _ = self.lemma(form)
        return lem != form and not form.endswith(("s", "ing"))

    def romanize(self, text):
        return ""

    def word_reading(self, lemma, entry=None, hint=None):
        return ""

    def freq_key(self, lemma):
        return lemma.lower()

    def is_noise(self, lemma):
        """Not a stand-out word: the small words of every line (pronouns, prepositions, auxiliaries…) and sung fillers."""
        low = (lemma or "").lower()
        if not re.search(r"[a-z]{2}", low) or low in STOP or low in SUNG:
            return True
        db = self.db()
        r = db.execute("SELECT MIN(e.rank) FROM forms f JOIN entries e ON e.id = f.id WHERE f.form = ?", (low,)).fetchone() if db else None
        return bool(r and r[0] == -1)

    def lookup(self, word, limit=4, reading=None):
        return super().lookup(word, limit, reading) or (super().lookup(word.lower(), limit, reading) if word != word.lower() else [])

    def share_in_script(self, text):
        chars = [c for c in text if c.isalpha()]
        return sum(1 for c in chars if c.isascii()) / len(chars) if chars else 0.0
