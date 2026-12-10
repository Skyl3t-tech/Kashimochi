"""One long held sound cut into two lyric lines comes back as one (lyrics.join_held; V, 2026-12-10, Same Blue 1:52).
Run by build/checks/run.sh."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app"))
import lyrics  # noqa: E402

for t, v in [("ああああああ", "あ"), ("あー", "あ"), ("Oh oh oh", "o"), ("ahh", "a"), ("아아아", "아"),
             ("足りないもの", None), ("Oh my love", None), ("ah oh", None)]:
    assert lyrics.held_sound(t) == v, (t, lyrics.held_sound(t))
lines = [{"start": 103.22, "end": 108.9, "text": "あなたという季節の流れ"}, {"start": 110.67, "end": 112.96, "text": "ああああああ"},
         {"start": 112.96, "end": 113.86, "text": "ああ"}, {"start": 113.76, "end": 117.92, "text": "足りないもの"}]
got = lyrics.join_held(lines)
assert [l["text"] for l in got] == ["あなたという季節の流れ", "ああああああああ", "足りないもの"], got
assert got[1]["start"] == 110.67 and got[1]["end"] == 113.86
apart = [{"start": 1, "end": 2, "text": "oh"}, {"start": 4, "end": 5, "text": "oh"}]  # two separate oh's stay two
assert len(lyrics.join_held(apart)) == 2
words = [{"w": "ああああ", "s": 10.0, "e": 12.0, "seg_start": True}, {"w": "ああ", "s": 12.0, "e": 12.8, "seg_start": True}]
assert [l["text"] for l in lyrics.lines_from_transcript(words)] == ["ああああああ"]
print("held sounds ok")
