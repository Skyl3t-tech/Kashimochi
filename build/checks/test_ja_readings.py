"""Japanese readings as they're sung (lang/ja.py): a common word UniDic takes for a first name (正義 マサヨシ), 一途
いちず, 君 くん only after a name. Run by build/checks/run.sh; skipped where fugashi/UniDic isn't installed (CI)."""
import importlib.util
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app"))
if importlib.util.find_spec("fugashi") is None:
    print("(fugashi not installed: Japanese readings not checked)")
    sys.exit(0)
from lang import ja  # noqa: E402

L = ja.Japanese("/nonexistent")


def reading(line, word):
    for s in L.analyze(line):
        if s["t"] == word:
            return "".join(b for _, b in s.get("rb", [])), (s.get("w") or [{}])[0]
    raise AssertionError((line, word))


for line, word, want in [("正義", "正義", "せいぎ"), ("正義の味方", "正義", "せいぎ"), ("一途に", "一途", "いちず"),
                         ("一途な想い", "一途", "いちず"), ("ねえ君", "君", "きみ"), ("君と僕", "君", "きみ"),
                         ("田中君", "君", "くん"), ("それが私", "私", "わたし"), ("健太", "健太", "けんた")]:
    got, w = reading(line, word)
    assert got == want, (line, word, got, want)
assert not reading("正義", "正義")[1].get("n")  # a word, not a name
assert reading("健太", "健太")[1].get("n")       # a real name stays one
print("Japanese readings ok")
