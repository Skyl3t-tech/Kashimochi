"""DW-15: a sentence over several lyric lines gets one part of its translation per line, for DeepL, Microsoft and the
local AI (all mocked). Run by build/checks/run.sh."""
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app"))
import features.translation.api as tapi  # noqa: E402
from features.translation import split  # noqa: E402


def check_split():
    g = split.sentence_groups(["When the night falls,", "I will sing for you", "Goodbye."], "en")
    assert g == [(0, 1), (2, 2)], g
    # English: no full stop, next line in lower case → one sentence
    assert split.sentence_groups(["you are the reason", "that i keep singing", "Stay"], "en") == [(0, 1), (2, 2)]
    # Korean/Japanese/Chinese without punctuation: each line alone; with a comma or 、: grouped
    assert split.sentence_groups(["나는 너를", "사랑해"], "ko") == [(0, 0), (1, 1)]
    assert split.sentence_groups(["君の声が、", "聞こえる"], "ja") == [(0, 1)]
    # split into parts in order, every part non-empty, nothing lost
    parts = split.split_text("When the night falls, I will sing for you", [20, 19], "en")
    assert parts == ["When the night falls,", "I will sing for you"], parts
    parts = split.split_text("夜が来たら、あなたのために歌う", [5, 7], "ja")
    assert len(parts) == 2 and all(parts) and "".join(parts) == "夜が来たら、あなたのために歌う", parts
    assert parts[0].endswith("、"), parts  # cut after the punctuation mark
    parts = split.split_text("我会一直为你唱歌直到天亮", [4, 4, 4], "zh-Hans")
    assert len(parts) == 3 and all(parts) and "".join(parts) == "我会一直为你唱歌直到天亮", parts
    parts = split.split_text("Je chanterai pour toi jusqu’au matin", [3, 3, 3], "FR")
    assert len(parts) == 3 and all(parts) and " ".join(parts) == "Je chanterai pour toi jusqu’au matin", parts
    # the symptom: the whole sentence repeated under each of its lines → re-split
    src = ["나는 너를", "영원히", "사랑해"]
    out = ["I will love you forever"] * 3
    new, changed = split.fix_repeats(src, out, "en")
    assert " ".join(new) == "I will love you forever" and len(set(new)) == 3 and changed == {0, 1, 2}, new
    # one line's translation containing its neighbour's: also one sentence
    new, _ = split.fix_repeats(["a b", "c d"], ["I love you forever", "love you forever"], "en")
    assert " ".join(new) == "I love you forever", new
    # a line sung twice in a row keeps its (identical) translation; different short lines are left alone
    new, ch = split.fix_repeats(["사랑해", "사랑해"], ["I love you", "I love you"], "en")
    assert new == ["I love you", "I love you"] and not ch
    new, ch = split.fix_repeats(["예", "응"], ["Yes", "Yes"], "en")
    assert not ch


class Store:
    def __init__(self, lines):
        self.db = sqlite3.connect(":memory:")
        self.db.row_factory = sqlite3.Row
        self.db.execute("CREATE TABLE mt (target TEXT, src TEXT, text TEXT, PRIMARY KEY (target, src))")
        self._lines = [{"text": t} for t in lines]

    def lines(self, sid):
        return self._lines

    def q(self, sql, args=()):
        return self.db.execute(sql, args).fetchall()

    def many(self, sql, rows):
        self.db.executemany(sql, rows)


class Events:
    def emit(self, *a, **k):
        pass


class Host(tapi.TranslationApi):
    def __init__(self, lines, llm=None):
        self.store, self.events, self.settings = Store(lines), Events(), {"deepl_key": "k", "ms_key": "k"}
        self._llm_obj = llm

    def _mt_key(self, choice):
        return choice

    def _llm(self, start=True):
        return self._llm_obj

    def saved(self, choice):
        return {r["src"]: r["text"] for r in self.store.q("SELECT src, text FROM mt WHERE target = ?", (choice,))}


SONG = {  # (lines, lang, whole-sentence translations per target)
    "en": (["When the night falls,", "I will sing for you", "Goodbye."], "en",
           {"When the night falls, I will sing for you": "Quand la nuit tombe, je chanterai pour toi", "Goodbye.": "Au revoir."}, "FR"),
    "ja": (["君の声が、", "今も聞こえる", "ありがとう"], "ja",
           {"君の声が、今も聞こえる": "I can still hear your voice", "ありがとう": "Thank you"}, "EN-US"),
    "zh": (["我会一直，", "为你唱歌", "晚安"], "zh",
           {"我会一直， 为你唱歌": "I'll always sing for you", "我会一直，为你唱歌": "I'll always sing for you", "晚安": "Good night"}, "EN-US"),
    "ko": (["나는 너를,", "영원히 사랑해", "안녕"], "ko",
           {"나는 너를, 영원히 사랑해": "I will love you forever", "안녕": "Bye"}, "EN-US"),
}


def fake_service(table, log):
    class Svc:
        def __init__(self, *a, **k):
            pass

        def translate(self, lines, source, target, context=""):
            log.append(list(lines))
            return [table[t] for t in lines]
    return Svc


def check_services():
    for name, (lines, lang, table, target) in SONG.items():
        for prov in ("deepl", "ms"):
            log = []
            setattr(tapi, "DeepL" if prov == "deepl" else "Microsoft", fake_service(table, log))
            h = Host(lines)
            h._fill({"id": 1, "lang": lang}, f"{prov}:{target}")
            got = h.saved(f"{prov}:{target}")
            parts = [got[t] for t in lines[:2]]
            whole = table[split.joiner(lang).join(lines[:2])]
            sep = "" if target.lower()[:2] in ("ja", "zh") else " "
            assert all(parts) and sep.join(parts) == whole, (name, prov, parts)  # the sentence, split in order
            assert got[lines[2]] == table[lines[2]], (name, prov, got)
            assert len(log) == 1 and len(log[0]) == 2, (name, prov, log)  # sent as 2 sentences, not 3 lines
    # the local AI repeating the whole sentence on each of its lines (Korean, no punctuation)

    class Repeating:
        def translate(self, lines, source, target, context="", kind="song"):
            return ["I will love you forever", "I will love you forever", "I will love you forever", "Bye"]
    lines = ["나는 너를", "영원히", "사랑해", "안녕"]
    h = Host(lines, Repeating())
    h._fill({"id": 1, "lang": "ko"}, "llm:en")
    got = h.saved("llm:en")
    parts = [got[t] for t in lines[:3]]
    assert " ".join(parts) == "I will love you forever" and len(set(parts)) == 3 and got["안녕"] == "Bye", got
    # a good AI answer (one part per line) is kept as it is
    class Good:
        def translate(self, lines, source, target, context="", kind="song"):
            return ["I", "will love", "you forever", "Bye"]
    h = Host(lines, Good())
    h._fill({"id": 1, "lang": "ko"}, "llm:en")
    assert [h.saved("llm:en")[t] for t in lines] == ["I", "will love", "you forever", "Bye"]
    # a chorus line (same text twice, in different sentences) keeps the part from its first place
    lines2 = ["너를,", "사랑해", "너를,", "잊을 수 없어"]
    table = {"너를, 사랑해": "I love you", "너를, 잊을 수 없어": "I can't forget you"}
    tapi.DeepL = fake_service(table, [])
    h = Host(lines2)
    h._fill({"id": 1, "lang": "ko"}, "deepl:EN-US")
    got = h.saved("deepl:EN-US")
    assert got["너를,"] + " " + got["사랑해"] == "I love you", got  # its first place's part, kept for both places
    assert got["잊을 수 없어"] and "forget" in got["잊을 수 없어"], got


if __name__ == "__main__":
    check_split()
    check_services()
    print("translation split ok")
