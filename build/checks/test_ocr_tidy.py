"""Lyrics read from a video: common misreads put right, the rest flagged (ocr.tidy_text; DW-28, from V's library).
Run by build/checks/run.sh. The ゛/゜ swap needs word frequencies: a small stand-in table here."""
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app"))
import ocr  # noqa: E402

con = sqlite3.connect(":memory:")
con.execute("CREATE TABLE freq(word TEXT PRIMARY KEY, zipf REAL)")
con.executemany("INSERT INTO freq VALUES(?,?)", [("パカ", 2.61), ("バカ", 5.1), ("プーツ", 0.0), ("ブーツ", 4.2),
                                                   ("パン", 4.87), ("バン", 4.4), ("ピアノ", 4.47)])
FIXED = [("変わリ者とパカにされても", "変わり者とバカにされても"), ("お決まリのハーフツイン巻いて", "お決まりのハーフツイン巻いて"),
         ("重い厚底プーツ", "重い厚底ブーツ"), ("Chu!ぶリっ子でごめん", "Chu!ぶりっ子でごめん")]
SAME = ["パンが好き", "ピアノを弾く", "今日もリンゴ", "アイラブユー", "エモい", "女子カ高くてごめん", "ミルフィーユのLサイズを1つ",
        "また1から探し始めるさ", "確か4時からは", "君とLOVEソング"]
for a, b in FIXED:
    assert ocr.tidy_text(a, "ja", con) == (b, False), (a, ocr.tidy_text(a, "ja", con))
for a in SAME:
    assert ocr.tidy_text(a, "ja", con) == (a, False), (a, ocr.tidy_text(a, "ja", con))
assert ocr.tidy_text('"ユ44オ"', "ja", con) == ('"ユ44オ"', True)
assert ocr.tidy_text("사랑2해", "ko")[1] and not ocr.tidy_text("사랑해 2번", "ko")[1]
assert ocr.tidy_text("我爱3你", "zh")[1] and not ocr.tidy_text("我爱你3000遍", "zh")[1]
assert ocr.tidy_text("I love you 2", "en") == ("I love you 2", False)
lines = ocr.tidy([{"text": "ユ44オ"}, {"text": "君がいて"}], "ja")  # (no dictionary in CI: the swap is skipped)
assert lines[0].get("check") and "check" not in lines[1]
print("ocr tidy ok")
