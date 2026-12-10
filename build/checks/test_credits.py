"""Sign-offs and subtitle credits aren't lyrics: lyrics.is_credit, used on Whisper's words (drop_not_sung) and on a
video's subtitle cues (video.parse_subs). Run by build/checks/run.sh."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app"))
import lyrics  # noqa: E402
import video  # noqa: E402

CREDITS = ["한글자막 by 한효주", "한국어 자막 제공: 누구", "자막 번역: 김", "번역 by sam", "Subtitles by the Amara.org community",
           "English subs by Jay", "Translated by Kim", "翻訳：山田", "翻译：小王", "字幕由某某提供", "Please subscribe",
           "Like and subscribe", "Subscribe to my channel", "ご視聴ありがとうございました", "다음 영상에서 만나요"]
SUNG = ["사랑해 by your side", "번역할 수 없는 마음", "I'm translated by your love tonight and forever more my dear",
        "Subscribe to my heart", "널 보낼 수 없는 나의 욕심이", "字幕のない映画みたい", "Thank you for loving me"]

for t in CREDITS:
    assert lyrics.is_credit(t), t
for t in SUNG:
    assert not lyrics.is_credit(t), t
SRT = ("1\n00:00:01,000 --> 00:00:03,000\n널 보낼 수 없는\n\n"
       "2\n00:04:32,400 --> 00:04:34,700\n한글자막 by 한효주\n")
assert [c["text"] for c in video.parse_subs(SRT)] == ["널 보낼 수 없는"]
words = [{"w": "다음", "seg_start": True}, {"w": " 영상에서"}, {"w": " 만나요"}, {"w": "사랑해", "seg_start": True}]
assert [w["w"] for w in lyrics.drop_not_sung(words)] == ["사랑해"]
print("credits ok")
