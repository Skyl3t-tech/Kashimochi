"""The app's engine room: a small local web server the window talks to.
  POST /api/<name>   JSON in, JSON out (methods of Api below)
  POST /upload       a file from the window (Anki import); returns a token
  GET  /events       server-sent events: job progress and changes
  GET  /media/...    audio, clips and covers (with seeking)
  GET  /...          the window itself (web/)
"""
import difflib
import json
import mimetypes
import os
import queue
import re
import unicodedata
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import lang as languages
import ollama_engine as oe
import lyrics as lyr
import media
import scoring
import bases
import srs
import video as vid
from deepl import TARGETS as DEEPL_TARGETS, DeepL, DeepLError
from translators import LANG_NAMES, LocalLLM, Microsoft, TranslateError, explain_song
from ankifiles import AnkiConnect, anki_deck_name, export_apkg, guess_mapping, note_fields, read_apkg, sound_of, strip_html
from paths import APP, AUDIO, CLIPS, COVERS, DATA, DICTS, GPU_LIBS, MODELS, NO_WINDOW, ROOT, env, python
from store import Settings, Store, pos_kind

WEB = APP / "web"
EXTRA_DICTS = DATA / "dicts"
PARTIAL = DATA / "partial"
languages.EXTRA_DIR = EXTRA_DICTS
VERSION = "1.7.2"
GITHUB_REPO = "Skyl3t-tech/Kashimochi"  # "owner/repo" once the project is on GitHub: the app then checks its releases for updates


class Events:
    def __init__(self):
        self.subs, self.lock = [], threading.Lock()

    def subscribe(self):
        q = queue.Queue()
        with self.lock:
            self.subs.append(q)
        return q

    def unsubscribe(self, q):
        with self.lock:
            if q in self.subs:
                self.subs.remove(q)

    def emit(self, kind, **data):
        msg = json.dumps({"type": kind, **data}, ensure_ascii=False)
        with self.lock:
            for q in self.subs:
                q.put(msg)


class UserError(Exception):
    pass



UPDATE_FILES = {"win32": ("Kashimochi-Setup.exe",), "darwin": ("Kashimochi-mac.dmg",)}
# Macs that can't run the main Mac build (Intel, or macOS 12-13) get their own disk image; build.txt in the app
# says which one this copy is, so it updates from the same kind
try:
    _FLAVOUR = (ROOT / "build.txt").read_text(encoding="utf-8").strip()
except OSError:
    _FLAVOUR = ""
if _FLAVOUR in ("mac-intel", "mac-legacy"):
    UPDATE_FILES["darwin"] = (f"Kashimochi-{_FLAVOUR}.dmg",)
# Mac: once the app has closed, swap Kashimochi.app for the one in the new disk image and open it again.
# If the app's folder can't be written to, the disk image opens instead, for dragging into Applications.
MAC_UPDATE_SCRIPT = r"""#!/bin/bash
PID="$1"; APP="$2"; DMG="$3"
for i in $(seq 1 60); do kill -0 "$PID" 2>/dev/null || break; sleep 0.5; done
MNT=$(mktemp -d)
if ! hdiutil attach -nobrowse -quiet -mountpoint "$MNT" "$DMG"; then open "$DMG"; exit 1; fi
NEW="$MNT/Kashimochi.app"; [ -d "$NEW" ] || NEW="$MNT/Lyricards.app"
if [ -w "$(dirname "$APP")" ] && [ -d "$NEW" ]; then
  # the app takes its new name (Lyricards.app becomes Kashimochi.app)
  DEST="$(dirname "$APP")/$(basename "$NEW")"
  rm -rf "$APP.old" && mv "$APP" "$APP.old" && ditto "$NEW" "$DEST" && rm -rf "$APP.old"
  [ -d "$DEST" ] || mv "$APP.old" "$APP"
  APP="$DEST"
  hdiutil detach -quiet "$MNT"
  xattr -dr com.apple.quarantine "$APP" 2>/dev/null
  open "$APP"
else
  hdiutil detach -quiet "$MNT"
  open "$DMG"
fi
"""


def mac_ui_lang():
    """The app language matching the Mac's first preferred language, English otherwise."""
    try:
        out = subprocess.run(["defaults", "read", "-g", "AppleLanguages"], capture_output=True, text=True, timeout=5).stdout
        first = re.findall(r'"?([A-Za-z]{2,3}(?:-[A-Za-z]{2,4})?(?:-[A-Za-z]{2})?)"?', out.replace("(", " "))[0]
    except Exception:
        return "en"
    if first.startswith("zh"):
        return "zh-Hant" if any(x in first for x in ("Hant", "TW", "HK", "MO")) else "zh-Hans"
    return first[:2] if first[:2] in ("fr", "ja", "ko", "es") else "en"


# kinds of words, for focused review sessions (parts of speech as the analyzers name them)
WORD_GROUPS = {"nouns": ["noun", "pronoun", "name"], "verbs": ["verb", "auxiliary"], "adjectives": ["adjective", "na-adjective"],
               "adverbs": ["adverb"]}

MUSIC_HOSTS = ("music.youtube.com", "soundcloud.com", "bandcamp.com", "spotify.com", "music.apple.com")
MUSIC_WORDS = re.compile(r"(\bm/?v\b|official (audio|video|music video)|music video|\blyrics?\b|lyric video|\bcover\b|live clip|"
                         r"performance video|dance practice|歌ってみた|歌詞|가사|뮤직비디오|音乐|歌曲)", re.I)


def looks_like_song(info, url=""):
    """True if the link is clearly music, False if the site files it under something else, None if we can't tell."""
    url = (info.get("webpage_url") or url or "").lower()
    if any(h in url for h in MUSIC_HOSTS) or info.get("track") or info.get("artist"):
        return True
    cats = [c.lower() for c in info.get("categories") or [] if c]
    if any("music" in c for c in cats) or (info.get("channel") or info.get("uploader") or "").endswith(" - Topic"):
        return True
    if MUSIC_WORDS.search(info.get("title") or ""):
        return True
    return False if cats else None


def link_key(url):
    """The same song pasted as youtu.be, youtube.com, music.youtube.com or a shorts link gets one key."""
    m = re.search(r"(?:youtube\.com/(?:watch\?(?:[^#]*&)?v=|shorts/|embed/|live/)|youtu\.be/)([\w-]{11})", url or "")
    return f"Youtube-{m.group(1)}" if m else (url or "").split("#")[0].rstrip("/")


# Clean vocals: HT-Demucs v4 fine-tuned vocals model (Meta, MIT), ONNX export by StemSplit (fp16 weights)
VOCAL_MODEL = MODELS / "vocals" / "htdemucs_ft_vocals_fp16weights.onnx"
VOCAL_MODEL_URL = "https://huggingface.co/StemSplitio/htdemucs-ft-vocals-onnx/resolve/main/htdemucs_ft_vocals_fp16weights.onnx"
VOCAL_MODEL_SHA256 = "0cbe651f535415c9d26a7bb614f7d322dd5a080fa0298f2e50f478030a994dce"
VOCAL_MODEL_SIZE = 165612636
SEP_SILENCE = int(os.environ.get("LYRICARDS_SEP_SILENCE") or 300)  # seconds without any news from a voice separation before it counts as stuck
VOCALS_DIR = DATA / "vocals"
FONTS_DIR = DATA / "fonts"  # lyrics fonts, downloaded the first time they're picked
TAKES_DIR = DATA / "takes"  # your singing: the mixed take (.m4a), your voice alone, and a .json about it
ALIGN_DIR = MODELS / "aligner"  # the lyric-timing model (MMS forced aligner), downloaded once
MEANINGS_DIR = DATA / "meanings"  # dictionaries with meanings in other languages than English (<lang>-<base>.db)
MEANINGS_URL = "https://github.com/Skyl3t-tech/Kashimochi/releases/download/meanings/"
GUIDE_DIR = MODELS / "guidevoice"  # the guide voice (guidevoice.py): its models, downloaded the first time it's used
GUIDE_URL = "https://github.com/Skyl3t-tech/Kashimochi/releases/download/guide-voice-models/"
ALIGN_URL = "https://github.com/Skyl3t-tech/Kashimochi/releases/download/models/"
ALIGN_FILES = ("mms-fa-int8.onnx", "mms-fa-labels.json")
KARAOKE_DIR = DATA / "karaoke"  # songs without the singer (.m4a), and their videos with that sound (.mp4)
ORT_GPU = "onnxruntime-gpu==1.24.4"  # the last line of builds made for CUDA 12, like the transcription's libraries

KEEP = re.compile(r"[^\s\.,!?、。！？…~〜・\-—'\"“”‘’()（）「」『』\[\]]")


# Lyrics fonts, per script: the computer's own (always there), and fonts from Google Fonts (SIL Open Font License;
# Permanent Marker: Apache 2.0) downloaded the first time they're picked. weight: how bold the lyrics are drawn.
def _f(key, label, family, file="", weight=400, stack=""):
    return {"key": key, "label": label, "family": family, "file": file, "weight": weight, "stack": stack}


LYRIC_FONTS = {
    "ja": [_f("sys", "System", "", stack='"Yu Gothic UI", "Meiryo UI", "Hiragino Sans", sans-serif'),
           _f("sysbold", "System bold", "", weight=900, stack='"HGSoeiKakugothicUB", "HG創英角ｺﾞｼｯｸUB", "Meiryo", "Yu Gothic", sans-serif'),
           _f("mplus", "M+ Rounded", "M PLUS Rounded 1c", weight=800),
           _f("zenmaru", "Zen Maru Gothic", "Zen Maru Gothic", "ofl/zenmarugothic/ZenMaruGothic-Bold.ttf", 700),
           _f("dela", "Dela Gothic", "Dela Gothic One", "ofl/delagothicone/DelaGothicOne-Regular.ttf"),
           _f("rocknroll", "RocknRoll", "RocknRoll One", "ofl/rocknrollone/RocknRollOne-Regular.ttf"),
           _f("mochiy", "Mochiy Pop", "Mochiy Pop One", "ofl/mochiypopone/MochiyPopOne-Regular.ttf"),
           _f("shippori", "Shippori Mincho", "Shippori Mincho", "ofl/shipporimincho/ShipporiMincho-Regular.ttf"),
           _f("zenold", "Zen Old Mincho", "Zen Old Mincho", "ofl/zenoldmincho/ZenOldMincho-Regular.ttf"),
           _f("yuji", "Yuji Syuku (brush)", "Yuji Syuku", "ofl/yujisyuku/YujiSyuku-Regular.ttf"),
           _f("klee", "Klee (handwritten)", "Klee One", "ofl/kleeone/KleeOne-Regular.ttf"),
           _f("hachimaru", "Hachi Maru Pop", "Hachi Maru Pop", "ofl/hachimarupop/HachiMaruPop-Regular.ttf"),
           _f("dot", "DotGothic16 (pixel)", "DotGothic16", "ofl/dotgothic16/DotGothic16-Regular.ttf")],
    "ko": [_f("sys", "System", "", stack='"Malgun Gothic", "Apple SD Gothic Neo", sans-serif'),
           _f("sysbold", "System bold", "", weight=900, stack='"Malgun Gothic", "Apple SD Gothic Neo", sans-serif'),
           _f("blackhan", "Black Han Sans", "Black Han Sans", "ofl/blackhansans/BlackHanSans-Regular.ttf"),
           _f("dohyeon", "Do Hyeon", "Do Hyeon", "ofl/dohyeon/DoHyeon-Regular.ttf"),
           _f("jua", "Jua (rounded)", "Jua", "ofl/jua/Jua-Regular.ttf"),
           _f("sunflower", "Sunflower", "Sunflower", "ofl/sunflower/Sunflower-Bold.ttf", 700),
           _f("myeongjo", "Nanum Myeongjo", "Nanum Myeongjo", "ofl/nanummyeongjo/NanumMyeongjo-Regular.ttf"),
           _f("yeonsung", "Yeon Sung (brush)", "Yeon Sung", "ofl/yeonsung/YeonSung-Regular.ttf"),
           _f("pen", "Nanum Pen (handwritten)", "Nanum Pen Script", "ofl/nanumpenscript/NanumPenScript-Regular.ttf"),
           _f("gamja", "Gamja Flower", "Gamja Flower", "ofl/gamjaflower/GamjaFlower-Regular.ttf"),
           _f("gaegu", "Gaegu", "Gaegu", "ofl/gaegu/Gaegu-Regular.ttf"),
           _f("gugi", "Gugi", "Gugi", "ofl/gugi/Gugi-Regular.ttf")],
    "zh": [_f("sys", "System", "", stack='"Microsoft YaHei", "Microsoft JhengHei", "PingFang SC", sans-serif'),
           _f("sysbold", "System bold", "", weight=900, stack='"Microsoft JhengHei", "Microsoft YaHei", "PingFang TC", sans-serif'),
           _f("qingke", "ZCOOL QingKe (bold)", "ZCOOL QingKe HuangYou", "ofl/zcoolqingkehuangyou/ZCOOLQingKeHuangYou-Regular.ttf"),
           _f("kuaile", "ZCOOL KuaiLe (pop)", "ZCOOL KuaiLe", "ofl/zcoolkuaile/ZCOOLKuaiLe-Regular.ttf"),
           _f("xiaowei", "ZCOOL XiaoWei (serif)", "ZCOOL XiaoWei", "ofl/zcoolxiaowei/ZCOOLXiaoWei-Regular.ttf"),
           _f("mashan", "Ma Shan Zheng (brush)", "Ma Shan Zheng", "ofl/mashanzheng/MaShanZheng-Regular.ttf"),
           _f("zhimang", "Zhi Mang Xing (cursive)", "Zhi Mang Xing", "ofl/zhimangxing/ZhiMangXing-Regular.ttf"),
           _f("longcang", "Long Cang (handwritten)", "Long Cang", "ofl/longcang/LongCang-Regular.ttf"),
           _f("liujian", "Liu Jian Mao Cao", "Liu Jian Mao Cao", "ofl/liujianmaocao/LiuJianMaoCao-Regular.ttf")],
    "en": [_f("sys", "System", "", stack='"Segoe UI", "Helvetica Neue", Arial, sans-serif'),
           _f("sysbold", "System bold", "", weight=900, stack='"Arial Black", "Segoe UI Black", "Helvetica Neue", sans-serif'),
           _f("anton", "Anton", "Anton", "ofl/anton/Anton-Regular.ttf"),
           _f("bungee", "Bungee", "Bungee", "ofl/bungee/Bungee-Regular.ttf"),
           _f("fredoka", "Fredoka (rounded)", "Fredoka", "ofl/fredoka/Fredoka%5Bwdth,wght%5D.ttf", 600),
           _f("playfair", "Playfair (serif)", "Playfair Display", "ofl/playfairdisplay/PlayfairDisplay%5Bwght%5D.ttf", 700),
           _f("pacifico", "Pacifico (script)", "Pacifico", "ofl/pacifico/Pacifico-Regular.ttf"),
           _f("caveat", "Caveat (handwritten)", "Caveat", "ofl/caveat/Caveat%5Bwght%5D.ttf", 600),
           _f("marker", "Permanent Marker", "Permanent Marker", "apache/permanentmarker/PermanentMarker-Regular.ttf"),
           _f("pixel", "Press Start (pixel)", "Press Start 2P", "ofl/pressstart2p/PressStart2P-Regular.ttf")],
}


def karaoke_times(lines, words):
    """When each character of each line is sung, for the karaoke fill:
    line["kt"] = per seg, a list of [start, end] for each of its characters (spaces and punctuation left out).
    Each line's text is lined up character by character with what the transcription heard around it, so lyrics
    from anywhere (pasted, subtitles, sites) get the heard timings; characters that weren't heard the same way
    (other spellings, kanji written as kana…) share the time between their neighbours. No transcription: the line's
    time is spread evenly. line["kx"] = share of characters with heard timings."""
    heard = []  # (char, start, end), in song order
    for w in words or []:
        if w.get("s") is None or w.get("e") is None:
            continue
        t = [c.lower() for c in w.get("w", "") if KEEP.match(c)]
        d = max(0.0, w["e"] - w["s"])
        for k, c in enumerate(t):
            heard.append((c, w["s"] + d * k / len(t), w["s"] + d * (k + 1) / len(t)))
    for l in lines:
        st, en, segs = l.get("start"), l.get("end"), l.get("segs") or []
        if st is None or en is None or en <= st or not segs:
            continue
        chars = [(si, c.lower()) for si, sg in enumerate(segs) for c in sg.get("t", "") if KEEP.match(c)]
        if not chars:
            continue
        near = [h for h in heard if st - 1.0 <= h[1] <= en + 0.5]
        times = [None] * len(chars)
        found = 0
        if near:
            sm = difflib.SequenceMatcher(None, [c for _, c in chars], [h[0] for h in near], autojunk=False)
            for a, b, size in sm.get_matching_blocks():
                for k in range(size):
                    h = near[b + k]
                    times[a + k] = [max(st, h[1]), min(en, max(h[2], h[1] + 0.05))]
        # keep the found times in order, then share the gaps between neighbours (or the line's edges)
        last = st
        for k, t in enumerate(times):
            if t and t[0] < last - 0.05:
                times[k] = None
            elif t:
                last = t[0]
                found += 1
        k = 0
        while k < len(times):
            if times[k]:
                k += 1
                continue
            j = k
            while j < len(times) and not times[j]:
                j += 1
            a = times[k - 1][1] if k else st
            b = max(a, times[j][0] if j < len(times) else en)
            n = j - k
            d = (b - a) / n
            if found and d > 0.6:  # next to heard words: don't stretch a few characters over a pause
                d = 0.6
                if j >= len(times):  # at the end of the line: they come right after the last heard word
                    b = a + d * n
                else:  # before a heard word: they lead into it
                    a = b - d * n
            for m in range(n):
                times[k + m] = [a + d * m, a + d * (m + 1)]
            k = j
        per = [[] for _ in segs]
        for (si, _), t in zip(chars, times):
            per[si].append([round(t[0], 2), round(max(t[0], t[1]), 2)])
        l["kt"], l["kx"] = per, round(found / len(chars), 2)


# The Studio's effects, the same in the window (studio.js) and in the exported mix: echo = two repeats a beat apart
# (or 3/8 s without a tempo); reverb = a room made of short repeats. Amounts 0-1.
REVERB_TAPS = [(0.023, 0.50), (0.037, 0.44), (0.051, 0.40), (0.067, 0.35), (0.083, 0.31), (0.101, 0.27),
               (0.127, 0.23), (0.151, 0.19), (0.179, 0.16), (0.211, 0.13), (0.251, 0.10), (0.293, 0.08)]


def studio_fx(l, bpm, length):
    """ffmpeg filters for a layer's fades, echo and reverb (after its trim)."""
    out = ""
    fi, fo = max(0.0, float(l.get("fade_in") or 0)), max(0.0, float(l.get("fade_out") or 0))
    if fi > 0.01:
        out += f",afade=t=in:st=0:d={fi:.3f}"
    if fo > 0.01 and length < 1e8:
        out += f",afade=t=out:st={max(0.0, length - fo):.3f}:d={fo:.3f}"
    taps = []
    echo = max(0.0, min(1.0, float(l.get("echo") or 0)))
    if echo > 0.01:
        d = 60 / bpm if bpm > 0 else 0.375
        taps += [(d, 0.5 * echo), (2 * d, 0.25 * echo)]
    rev = max(0.0, min(1.0, float(l.get("reverb") or 0)))
    if rev > 0.01:
        taps += [(t, g * rev) for t, g in REVERB_TAPS]
    if taps:
        out += ",apad=pad_dur=1.5,aecho=1:1:" + "|".join(f"{t * 1000:.0f}" for t, _ in taps) + ":" + "|".join(f"{g:.3f}" for _, g in taps)
    return out


def melody_times(lines, notes, reach=0.18):
    """The karaoke fill fitted to the melody: a sung syllable starts on a note (the singer's voice, taken out of the
    song), so each character's start moves to the nearest note start within `reach` seconds (in order, never past
    the next one), its end runs to the next character's start, and a line's last character ends with its note.
    Lines whose words were timed by hand are left alone (those come after)."""
    if not notes:
        return
    starts = sorted(n[0] for n in notes)
    ends = sorted(n[1] for n in notes)
    import bisect

    def nearest(arr, t, lo, hi):
        i = bisect.bisect_left(arr, t)
        best = None
        for j in (i - 1, i):
            if 0 <= j < len(arr) and lo < arr[j] < hi and abs(arr[j] - t) <= reach and (best is None or abs(arr[j] - t) < abs(best - t)):
                best = arr[j]
        return best
    for l in lines:
        kt = l.get("kt")
        if not kt or l.get("start") is None or l.get("kt_fa"):
            continue
        flat = [c for seg in kt for c in seg if c]
        if len(flat) < 2:
            continue
        prev, moved = l["start"] - reach, 0
        orig = [list(c) for c in flat]
        for k, c in enumerate(flat):
            nxt = orig[k + 1][0] if k + 1 < len(orig) else c[1]
            got = nearest(starts, c[0], prev + 0.04, max(prev + 0.05, nxt - 0.02 if k + 1 < len(orig) else c[1]))
            if got is not None:
                c[0] = round(got, 3)
                moved += 1
            prev = c[0]
        for k in range(len(flat) - 1):  # each runs to the next (when they were joined), and never backwards
            if orig[k][1] >= orig[k + 1][0] - 0.06 or flat[k][1] > flat[k + 1][0]:
                flat[k][1] = flat[k + 1][0]
            flat[k][1] = max(flat[k][1], flat[k][0] + 0.03)
        last = flat[-1]
        e = nearest(ends, last[1], last[0] + 0.05, last[1] + reach + 0.01)
        if e is not None:
            last[1] = round(e, 3)
        last[1] = max(last[1], last[0] + 0.05)
        if moved:
            l["kt_mel"] = moved


def syllable_starts(text):
    """Where each sung syllable of an alphabet word starts, as indexes among its letters: "dreaming" -> [0, 4]
    (drea-ming), "baby" -> [0, 2]. A final silent e isn't one (love)."""
    s = "".join(c.lower() for c in text if KEEP.match(c))
    groups = [m.start() for m in re.finditer(r"[aeiouy]+", s)]
    if len(groups) > 1 and s.endswith("e") and groups[-1] == len(s) - 1 and not s.endswith(("le", "ee", "ye")):
        groups.pop()
    starts = [0]
    for g in groups[1:]:
        b = g - 1 if g - 1 > starts[-1] and s[g - 1] not in "aeiouy" else g  # a consonant goes with the vowel after it
        starts.append(max(starts[-1] + 1, b))
    return [x for x in starts if x < max(1, len(s))]


def melody_times_syllables(lines, notes, reach=0.18):
    """melody_times for the alphabet: syllables (not letters) start on notes; a syllable's letters share its time.
    Each line also gets "syl": per seg, the letters where a syllable starts (the Studio's notes follow them)."""
    work = []
    for l in lines:
        kt, segs = l.get("kt"), l.get("segs") or []
        if not kt or l.get("kt_fa"):
            continue
        bounds_all, gkt, syl = [], [], []
        for si, seg in enumerate(kt):
            st = syllable_starts(segs[si].get("t", "")) if seg and si < len(segs) else []
            st = [a for a in st if a < len(seg)]
            bounds = [(a, st[k + 1] if k + 1 < len(st) else len(seg)) for k, a in enumerate(st)]
            bounds_all.append(bounds)
            syl.append(st)
            gkt.append([[seg[a][0], seg[b - 1][1]] for a, b in bounds])
        l["syl"] = syl
        work.append((l, bounds_all, {"kt": gkt, "start": l.get("start")}))
    melody_times([w[2] for w in work], notes, reach)
    for l, bounds_all, g in work:
        if not g.get("kt_mel"):
            continue
        for si, bounds in enumerate(bounds_all):
            for (a, b), (s, e) in zip(bounds, g["kt"][si]):
                n = b - a
                for k in range(n):
                    l["kt"][si][a + k] = [round(s + (e - s) * k / n, 3), round(s + (e - s) * (k + 1) / n, 3)]
        l["kt_mel"] = g["kt_mel"]


def apply_word_times(lines, by_idx):
    """Words timed by hand (the Studio) replace the worked-out fill: each word's time spread over its characters."""
    for l in lines:
        got = by_idx.get(l.get("idx"))
        segs = l.get("segs") or []
        if not got or got[0] != l.get("text") or len(got[1]) != len(segs):
            continue
        per = []
        for sg, w in zip(segs, got[1]):
            n = sum(1 for c in sg.get("t", "") if KEEP.match(c))
            if not w or not n:
                per.append([])
                continue
            a, b = float(w[0]), max(float(w[0]), float(w[1]))
            per.append([[round(a + (b - a) * k / n, 3), round(a + (b - a) * (k + 1) / n, 3)] for k in range(n)])
        l["kt"], l["kx"], l["kt_hand"] = per, 1.0, True


class Api:
    def __init__(self, window_hooks=None):
        DATA.mkdir(parents=True, exist_ok=True)
        self.store = Store(DATA / "library.db")
        self.settings = Settings(DATA / "settings.json")
        self.events = Events()
        self.hooks = window_hooks or {}
        self.jobs = queue.Queue()
        self.uploads = {}
        self.active = {}
        self.live = {}
        self.local_files, self.local_tokens = {}, {}
        self.stopped = set()
        self.vdl = {}  # songs whose video is being downloaded: progress, time left
        self.kara = {}  # songs whose karaoke version is being made: progress, time left
        self.key_q, self.key_worker, self.key_want, self.key_lock = {}, {}, {}, threading.Lock()  # karaoke keys being made
        self.nat_q, self.nat_busy = [], False  # guide vocals waiting to be sung again in their key by the vocoder
        self.closing = False
        self._meaning_busy = set()  # songs whose meaning the local AI is working out
        if not self.settings.get("sync_reset"):  # 1.7.1: the karaoke sync is never set automatically anymore
            self.store.x("UPDATE songs SET sync = 0 WHERE sync IS NOT NULL AND sync != 0")
            self.settings.update({"sync_reset": True})
        self.engine = oe.Engine()  # the built-in local AI (Ollama), started when translations need it
        self._first_run()
        # two lines of work: downloads (light, one after another) and transcriptions (heavy;
        # how many run together is the "parallel" setting, 1 by default)
        self.tq, self.tcond, self.running = [], threading.Condition(), set()
        self.sep_lock = threading.Lock()
        threading.Thread(target=self._worker, daemon=True).start()
        for _ in range(3):
            threading.Thread(target=self._transcriber, daemon=True).start()
        # songs that were mid-way when the app closed go back in the queue
        for s in self.store.q("SELECT id, audio FROM songs WHERE status IN ('working', 'queued') ORDER BY created"):
            if s["audio"]:
                self._queue_transcription(s["id"], None)
            else:
                self.store.save_song(s["id"], status="queued", step="Waiting to download...")
                self.jobs.put(("song", s["id"], {}))
        # karaoke versions that were being made (or waiting for their song) when the app closed
        def resume_karaoke():
            time.sleep(4)
            for r in self.store.q("SELECT id FROM songs WHERE auto_kara = 1 AND status = 'ready' ORDER BY created"):
                self._auto_karaoke(r["id"])
        threading.Thread(target=resume_karaoke, daemon=True).start()

    # ------------------------------------------------------------------ helpers
    def lang(self, code):
        if code not in languages.LANGUAGES:
            raise UserError("Pick the song's language first.")
        return languages.get(code, DICTS)

    def progress(self, sid, step, frac=None, eta=None):
        """Job progress: also kept in memory so a page opened later shows the same bar and time left."""
        self.store.save_song(sid, step=step)
        live = self.live.setdefault(sid, {"started": time.time()})
        live.update(step=step, progress=frac, eta=eta if eta is not None and eta >= 0 else None, at=time.time())
        self.events.emit("song", id=sid, status="working", **live)

    def song_summary(self, s, vocab_cache=None):
        out = dict(s)
        out["cover"] = f"/media/covers/{s['thumb']}" if s.get("thumb") else ""
        try:
            out["tags"] = json.loads(s.get("tags") or "[]")
        except ValueError:
            out["tags"] = []
        out["known"] = None
        if s.get("lang") in languages.LANGUAGES and s.get("status") == "ready":
            L = self.lang(s["lang"])
            cache = vocab_cache if vocab_cache is not None else {}
            if s["lang"] not in cache:
                cache[s["lang"]] = (self.store.vocab(s["lang"]), self.store.in_decks(s["lang"]))
            vocab, decks = cache[s["lang"]]
            out["known"] = scoring.known_share(L, self.store.lines(s["id"]), vocab, decks)
        if s["id"] in self.live and s.get("status") in ("working", "queued"):
            out["live"] = self.live[s["id"]]
        out["cards"] = self.store.one("SELECT COUNT(*) n FROM notes WHERE song_id = ?", (s["id"],))["n"]
        out["kara"] = (s.get("kind") or "song") == "song" and bool(self._karaoke_ready(s["id"], s))
        if s["id"] in self.kara:
            out["kara_busy"] = {k: v for k, v in self.kara[s["id"]].items() if k != "stopped"}
        return out

    # ------------------------------------------------------------------ boot
    def boot(self):
        return {"settings": self.settings.data, "languages": languages.choices(), "levels": scoring.LEVELS, "fonts": LYRIC_FONTS,
                "kinds": srs.KINDS, "word_kinds": srs.WORD_KINDS, "version": VERSION, "platform": sys.platform,
                "dicts": {c: languages.get(c, DICTS).dict_info() if (DICTS / f"{c}.db").exists() else {"installed": False}
                          for c in languages.LANGUAGES},
                "reading_names": {c: L.reading_name for c, L in languages.LANGUAGES.items()},
                "gpu": self.gpu_status(), "models": [{"id": k, "size": v} for k, v in
                                                     __import__("transcribe").SIZES.items()],
                "summary": self.summary()}

    def settings_update(self, values):
        out = self.settings.update(values)
        if "natural_voice" in values and not values["natural_voice"]:
            threading.Thread(target=self._natural_undo, daemon=True).start()
        if {"base_lang", "learn_langs", "ui_lang"} & set(values):
            self.meanings_get()  # the meaning dictionaries for the language learnt from, in the background
        if "parallel" in values:
            with self.tcond:
                self._announce_queue()
                self.tcond.notify_all()
        return out

    # ------------------------------------------------------------------ songs
    def songs(self):
        cache = {}
        return [self.song_summary(s, cache) for s in self.store.q("SELECT * FROM songs ORDER BY COALESCE(opened, created) DESC")]

    def add_song(self, url, lang="auto", tags=None, karaoke=False):
        url = (url or "").strip()
        if not re.match(r"^https?://", url):
            raise UserError("Paste a link that starts with http:// or https://")
        have = self._library_keys()
        key = link_key(url)
        if key in have:
            sid = have[key]
            if tags:
                self._add_tags(sid, tags)
            if karaoke:
                self._auto_karaoke(sid, force=True)
            return {"id": sid, "existing": True}
        tmp_id = "pending-" + secrets.token_hex(4)
        self.store.save_song(tmp_id, url=url, title=url, lang=lang, status="queued", tags=json.dumps(tags or [], ensure_ascii=False),
                             auto_kara=1 if karaoke else 0,
                             step="Waiting to download..." if self.active else "Starting...")
        self.events.emit("songs")
        self.jobs.put(("song", tmp_id, {}))
        return {"id": tmp_id}

    # ------------------------------------------------------------------ batches, playlists, tags
    def _library_keys(self):
        out = {}
        for r in self.store.q("SELECT id, url FROM songs WHERE COALESCE(kind, 'song') = 'song'"):
            out[r["id"]] = r["id"]
            if r.get("url"):
                out[link_key(r["url"])] = r["id"]
        return out

    def check_links(self, text):
        """Finds every link in the pasted text and looks each one up: a song, a playlist (with its songs),
        or a link that won't work. Marks what's already in the library."""
        urls = list(dict.fromkeys(u.rstrip(").,;]>'\"") for u in re.findall(r"https?://[^\s<>\"']+", text or "")))
        if not urls:
            raise UserError("No links found. Paste one link per line.")
        if len(urls) > 300:
            raise UserError("That's more than 300 links. Add them in a few rounds.")
        with ThreadPoolExecutor(4) as ex:
            items = list(ex.map(self._check_link, urls))
        have = self._library_keys()
        seen = set()
        for it in items:
            for e in ([it] if it["kind"] == "song" else it.get("entries", [])):
                k = e.get("id") or link_key(e["url"])
                e["in_library"] = k in have or link_key(e["url"]) in have
                e["repeat"] = k in seen
                seen.add(k)
        return {"items": items}

    def _check_link(self, url):
        mix = re.search(r"[?&]list=(RD|UL|LL|WL)", url)  # radio mixes and personal lists: just the one song
        plist = re.search(r"[?&]list=", url) and not mix
        args = [media.tool("yt-dlp"), "-J", "--flat-playlist", "--no-warnings",
                "--yes-playlist" if plist else "--no-playlist", url]
        try:
            code, out, err = media.run(args, timeout=180)
        except subprocess.TimeoutExpired:
            return {"url": url, "kind": "error", "error": "The site took too long to answer."}
        if code != 0:
            return {"url": url, "kind": "error", "error": media.friendly(err)}
        try:
            info = json.loads(out)
        except ValueError:
            return {"url": url, "kind": "error", "error": "The site sent back something unexpected."}
        if info.get("_type") == "playlist":
            entries = []
            for e in info.get("entries") or []:
                if not e:
                    continue
                eurl = e.get("url") or e.get("webpage_url") or ""
                if e.get("ie_key") == "Youtube" or (e.get("id") and "youtube" in (eurl or url)):
                    eurl = f"https://www.youtube.com/watch?v={e['id']}"
                title, artist = media.split_title({**e, "uploader": e.get("uploader") or e.get("channel") or ""})
                gone = (e.get("title") or "").strip("[]").lower() in ("private video", "deleted video") or \
                    e.get("availability") in ("private", "needs_auth", "subscriber_only")
                entries.append({"url": eurl, "id": media.song_id({"extractor_key": e.get("ie_key") or info.get("extractor_key"),
                                                                   "id": e.get("id")}) if e.get("id") else "",
                                "title": (e.get("title") or "").strip("[]") if gone else title, "artist": artist, "duration": e.get("duration") or 0, "unavailable": gone})
            v = re.search(r"[?&]v=([\w-]{11})", url)
            return {"url": url, "kind": "playlist", "title": info.get("title") or "Playlist",
                    "uploader": info.get("uploader") or info.get("channel") or "", "entries": entries,
                    "single": next((e for e in entries if v and e["url"].endswith(v.group(1))), None)}
        title, artist = media.split_title(info)
        return {"url": info.get("webpage_url") or url, "kind": "song", "id": media.song_id(info), "title": title,
                "artist": artist, "duration": info.get("duration") or 0, "lang": info.get("language") or "",
                "music": looks_like_song(info, url), "category": ((info.get("categories") or [""])[0] or "")}

    def add_batch(self, urls, lang="auto", collection="", collection_url=""):
        collection = (collection or "").strip()[:80]
        if collection:
            self.store.x("INSERT OR IGNORE INTO collections VALUES(?,?,?)", (collection, collection_url or "", time.time()))
        added, existing = 0, 0
        for u in urls:
            r = self.add_song(u, lang, [collection] if collection else None)
            existing += bool(r.get("existing"))
            added += not r.get("existing")
        self.events.emit("songs")
        return {"added": added, "existing": existing}

    def _tags(self, sid):
        s = self.store.song(sid) or {}
        try:
            return json.loads(s.get("tags") or "[]")
        except ValueError:
            return []

    def _add_tags(self, sid, tags):
        cur = self._tags(sid)
        self.store.save_song(sid, tags=json.dumps(cur + [t for t in tags if t and t not in cur], ensure_ascii=False))
        self.events.emit("songs")

    def set_tags(self, id, tags):
        clean = list(dict.fromkeys(t.strip()[:40] for t in tags if t and t.strip()))
        self.store.save_song(id, tags=json.dumps(clean, ensure_ascii=False))
        self.events.emit("songs")
        return clean

    def tags(self):
        counts = {}
        for r in self.store.q("SELECT tags FROM songs WHERE tags IS NOT NULL AND tags != '[]'"):
            for t in json.loads(r["tags"] or "[]"):
                counts[t] = counts.get(t, 0) + 1
        cols = {r["name"]: r["url"] for r in self.store.q("SELECT * FROM collections")}
        return [{"name": t, "count": n, "playlist": t in cols, "url": cols.get(t, "")}
                for t, n in sorted(counts.items(), key=lambda kv: kv[0].lower())]

    def rename_tag(self, old, new):
        new = (new or "").strip()[:40]
        for r in self.store.q("SELECT id, tags FROM songs WHERE tags LIKE ?", (f"%{json.dumps(old, ensure_ascii=False)[1:-1]}%",)):
            t = json.loads(r["tags"] or "[]")
            if old in t:
                t = [x for x in t if x != old]
                if new and new not in t:
                    t.append(new)
                self.store.save_song(r["id"], tags=json.dumps(t, ensure_ascii=False))
        if new:
            self.store.x("UPDATE OR IGNORE collections SET name = ? WHERE name = ?", (new, old))
        self.store.x("DELETE FROM collections WHERE name = ?", (old,))
        self.events.emit("songs")
        return True

    def retry_song(self, id):
        self.stopped.discard(id)
        s = self.store.song(id)
        self.store.save_song(id, status="queued", step="Waiting...", error="")
        self.events.emit("songs")
        if s and s.get("kind") == "video" and not s.get("audio"):
            self.jobs.put(("clip", id, {}))
        elif s and s.get("kind") == "video":
            self._queue_transcription(id, None)
        else:
            self.jobs.put(("song", id, {}))
        return True

    def retranscribe(self, id, model=None):
        self.stopped.discard(id)
        (PARTIAL / f"{id}.json").unlink(missing_ok=True)  # asked to do it again: start from the beginning
        s = self.store.song(id)
        if not s or not s.get("audio"):
            raise UserError("The song's audio isn't downloaded yet.")
        self.store.save_song(id, status="queued", step="Waiting to transcribe...")
        self.events.emit("song", id=id, status="queued", step="Waiting to transcribe...")
        self._queue_transcription(id, model)
        return True

    @staticmethod
    def _remove_files(paths):
        """Deletes a song's files. A file still open (Windows: the video the window was playing) is tried again for a
        few seconds, then left in a background retry, so the rest of the work never stops half-way."""
        left = []
        for f in paths:
            try:
                Path(f).unlink(missing_ok=True)
            except OSError:
                try:
                    left.append((Path(f), Path(f).stat().st_mtime))
                except OSError:
                    pass

        def later():
            for _ in range(40):
                time.sleep(0.5)
                for f, mt in list(left):
                    try:
                        if not f.exists() or f.stat().st_mtime != mt:  # gone, or already made again: leave it
                            left.remove((f, mt))
                            continue
                        f.unlink()
                        left.remove((f, mt))
                    except OSError:
                        pass
                if not left:
                    return
            print("couldn't delete (still in use):", ", ".join(str(f) for f, _ in left))
        if left:
            threading.Thread(target=later, daemon=True).start()

    def _song_files(self, id, s):
        files = [VOCALS_DIR / f"{id}.flac"] + (list(KARAOKE_DIR.glob(f"{id}.*")) if KARAOKE_DIR.exists() else [])
        if s.get("audio"):
            files.append(AUDIO / s["audio"])
        if s.get("video"):
            files.append(vid.VIDEOS / s["video"])
        return files

    def delete_song(self, id, keep_cards=True):
        s = self.store.song(id)
        if not s:
            return True
        self._remove_files(self._song_files(id, s) + ([COVERS / s["thumb"]] if s.get("thumb") else []))
        self.store.delete_song(id)
        self.events.emit("songs")
        return True

    def _repair_missing(self):
        """A song whose sound file is gone (e.g. a start-over cut short in an older version) is started over."""
        for s in self.store.q("SELECT id, audio, url, kind, status FROM songs WHERE status = 'ready'"):
            if (s.get("kind") or "song") == "song" and s.get("url") and s.get("audio") and not (AUDIO / s["audio"]).exists():
                print("sound missing, starting over:", s["id"])
                try:
                    self.reset_song(s["id"])
                except UserError as e:
                    print("  couldn't:", e)

    def reset_song(self, id):
        """Starts a song over, as if it had just been added: its sound, video, lyrics, timings, translations and
        karaoke version are made again. Cards, takes and playlists stay."""
        s = self.store.song(id)
        if not s:
            raise UserError("This song isn't in the library anymore.")
        if s.get("status") in ("working", "queued") or id in self.kara:
            raise UserError("Wait until it's done, then start over.")
        if (s.get("kind") or "song") != "song" or not s.get("url"):
            raise UserError("Only songs added from a link can start over.")
        self._remove_files(self._song_files(id, s))
        self.store.clear_song_text(id)
        self.store.save_song(id, status="queued", step="Waiting to download...", error="", audio=None, video=None, lyrics_source=None,
                             sync=0, kara_key=0, view=None, position=0, auto_kara=0)
        self.stopped.discard(id)
        self.events.emit("songs")
        self.events.emit("song", id=id, status="queued")
        self.jobs.put(("song", id, {}))
        return True

    REANALYZE = ("timing", "words", "translation", "melody", "karaoke")

    def reanalyze_song(self, id, parts):
        """Re-analyze song: only the chosen parts made again (Start over, "everything", is reset_song).
        timing: the words listened to again (on the clean voice when there is one), the lines lined up with the
        singing, hand timings and sync dropped; words: split again; translation: translated again; melody: heard
        again, with tempo and key; karaoke: the voice taken out again (timing and melody follow it)."""
        s = self.store.song(id)
        if not s:
            raise UserError("This song isn't in the library anymore.")
        parts = [p for p in self.REANALYZE if p in (parts or [])]
        if not parts:
            raise UserError("Choose what to analyze again.")
        if s.get("status") in ("working", "queued") or id in self.kara:
            raise UserError("Wait until it's done, then try again.")
        if not self.store.lines(id):
            raise UserError("This song has no lyrics yet: start it over instead.")
        if "words" in parts:
            self.analyze(id)
        if "karaoke" in parts:
            if not s.get("audio"):
                raise UserError("This song has no sound yet.")
            (VOCALS_DIR / f"{id}.flac").unlink(missing_ok=True)
            for f in KARAOKE_DIR.glob(f"{id}.*") if KARAOKE_DIR.exists() else []:
                f.unlink(missing_ok=True)
            self.make_karaoke(id)  # the melody, tempo and timing are worked out again after it
        if "timing" in parts:
            for idx in list(self.store.word_times(id)):
                self.store.set_word_times(id, idx, None, None)
            self.store.save_song(id, sync=0)
            if "karaoke" not in parts:
                with self.tcond:
                    if id not in [x[0] for x in self.tq] and id not in self.running:
                        self.tq.append((id, "relisten"))
                        self.tcond.notify_all()
        if "melody" in parts and "karaoke" not in parts:
            def melody():
                try:
                    if (VOCALS_DIR / f"{id}.flac").exists():
                        self.redetect_melody(id)
                    self.analyze_song(id, force=True)
                    self.events.emit("timing", id=id)
                    self.events.emit("reanalyze", id=id, part="melody", done=True)
                except Exception as e:
                    print("re-analyze melody:", id, e)
                    self.events.emit("reanalyze", id=id, part="melody", error=f"Couldn't hear the melody again: {e}")
            threading.Thread(target=melody, daemon=True).start()
        if "translation" in parts:
            def translate():
                try:
                    lines = [l["text"] for l in self.store.lines(id)]
                    # every translation shown (one or two) is made again; none shown: the default one
                    choices = [c for c in self._shown(s) if c not in ("subs", "off")] or [self._default_target()]
                    for choice in choices:
                        key = self._mt_key(choice)
                        if lines:
                            self.store.x(f"DELETE FROM mt WHERE target = ? AND src IN ({','.join('?' * len(lines))})", (key, *lines))
                    self.store.x("DELETE FROM translations WHERE song_id = ? AND label NOT LIKE '%subtitles%'", (id,))
                    for choice in choices:
                        self._fill(self.store.song(id), choice)
                    self.store.save_song(id, tr_choice=choices[0], tr_shown=json.dumps(choices[:2]))
                    self.events.emit("song", id=id, status="translated")
                    self.events.emit("reanalyze", id=id, part="translation", done=True)
                except UserError as e:
                    self.events.emit("reanalyze", id=id, part="translation", error=str(e))
                except Exception as e:
                    traceback.print_exc()
                    self.events.emit("reanalyze", id=id, part="translation", error=f"Couldn't translate it again: {e}")
            threading.Thread(target=translate, daemon=True).start()
        self.events.emit("songs")
        return {"parts": parts}

    # ------------------------------------------------------------------ backup
    def export_backup(self, media=False):
        """One .zip in the export folder: the library (songs, lyrics, decks, cards, playlists), settings, covers and
        takes; with media, the songs' sound and videos too. Made in the background."""
        import sqlite3
        import zipfile
        out = self._unique(self._export_folder() / f"Kashimochi backup {time.strftime('%Y-%m-%d')}.zip")

        def work():
            tmp = Path(tempfile.mkdtemp(prefix="lyricards-bk-"))
            try:
                db = tmp / "library.db"
                src = sqlite3.connect(str(DATA / "library.db"))
                dst = sqlite3.connect(str(db))
                src.backup(dst)  # a consistent copy, while the app keeps running
                dst.close()
                src.close()
                folders = [COVERS, TAKES_DIR] + ([AUDIO, CLIPS, vid.VIDEOS] if media else [])
                files = [(f, f.relative_to(DATA)) for d in folders if d.exists() for f in d.rglob("*") if f.is_file()]
                total = sum(f.stat().st_size for f, _ in files) or 1
                done = 0
                with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, allowZip64=True) as z:
                    z.writestr("manifest.json", json.dumps({"app": "Kashimochi", "version": VERSION, "created": time.time(), "media": bool(media)}))
                    z.write(db, "library.db")
                    if (DATA / "settings.json").exists():
                        z.write(DATA / "settings.json", "settings.json")
                    for f, rel in files:
                        packed = f.suffix.lower() in (".m4a", ".mp4", ".webm", ".jpg", ".png", ".opus", ".mp3")
                        z.write(f, rel.as_posix(), compress_type=zipfile.ZIP_STORED if packed else zipfile.ZIP_DEFLATED)
                        done += f.stat().st_size
                        self.events.emit("backup", progress=done / total)
                self.events.emit("backup", done=True, path=str(out))
            except Exception as e:
                traceback.print_exc()
                out.unlink(missing_ok=True)
                self.events.emit("backup", error=f"Couldn't make the backup: {e}")
            finally:
                shutil.rmtree(tmp, ignore_errors=True)
        threading.Thread(target=work, daemon=True).start()
        return {"path": str(out)}

    def restore_backup(self, token):
        """Checks a backup and gets it ready: it's put in place the next time Kashimochi starts."""
        import zipfile
        up = self.uploads.pop(token, None)
        if not up:
            raise UserError("The file didn't arrive.")
        f = Path(up["path"])
        try:
            with zipfile.ZipFile(f) as z:
                names = z.namelist()
                if "library.db" not in names or "manifest.json" not in names:
                    raise UserError("This isn't a Kashimochi backup.")
                man = json.loads(z.read("manifest.json"))
                shutil.rmtree(RESTORE, ignore_errors=True)
                RESTORE.mkdir(parents=True)
                for n in names:
                    p = (RESTORE / n).resolve()
                    if not str(p).startswith(str(RESTORE.resolve())):  # nothing outside the folder
                        continue
                    if n.endswith("/"):
                        continue
                    p.parent.mkdir(parents=True, exist_ok=True)
                    with z.open(n) as src, open(p, "wb") as dst:
                        shutil.copyfileobj(src, dst)
        except zipfile.BadZipFile:
            raise UserError("This isn't a Kashimochi backup.")
        finally:
            f.unlink(missing_ok=True)
        return {"created": man.get("created"), "media": man.get("media"), "version": man.get("version")}

    def cancel_restore(self):
        shutil.rmtree(RESTORE, ignore_errors=True)
        return True

    def quit_now(self):
        q = self.hooks.get("quit")
        if q:
            threading.Timer(0.5, q).start()
            return True
        return False

    # ------------------------------------------------------------------ storage
    def _size(self, files):
        n = b = 0
        for f in files:
            try:
                b += f.stat().st_size
                n += 1
            except OSError:
                pass
        return {"bytes": b, "count": n}

    def storage(self):
        """What the app keeps on disk, by kind."""
        rec = lambda d: [f for f in d.rglob("*") if f.is_file()] if d.exists() else []
        kar = [f for f in KARAOKE_DIR.glob("*") if f.is_file()] if KARAOKE_DIR.exists() else []
        keys = [f for f in kar if re.search(r"\.k[+-]\d+\.", f.name)]
        vids = [f for f in kar if f.suffix == ".mp4"]
        return [
            {"key": "audio", **self._size(rec(AUDIO))}, {"key": "videos", **self._size(rec(vid.VIDEOS))},
            {"key": "karaoke", **self._size([f for f in kar if f not in keys and f not in vids])},
            {"key": "keys", **self._size(keys)}, {"key": "vocals", **self._size(rec(VOCALS_DIR))},
            {"key": "takes", **self._size(rec(TAKES_DIR))}, {"key": "models", **self._size(rec(MODELS))},
            {"key": "dicts", **self._size(rec(DICTS))}, {"key": "folder", "path": str(DATA)},
        ]

    def cleanup(self, what):
        """Frees space: 'keys' (prepared keys other than the one each song is sung in), 'vocals' (separated voices,
        made again when needed), 'old' (karaoke versions of songs not sung in 60 days)."""
        freed = 0

        def rm(f):
            nonlocal freed
            try:
                freed += f.stat().st_size
                f.unlink()
            except OSError:
                pass
        if what == "keys" and KARAOKE_DIR.exists():
            keep = {r["id"]: int(r["kara_key"] or 0) for r in self.store.q("SELECT id, kara_key FROM songs")}
            for f in [*KARAOKE_DIR.glob("*.k*.m4a"), *KARAOKE_DIR.glob("*.k*.voice.natural")]:
                m = re.match(r"^(.*)\.k([+-]\d+)(\.voice)?\.(m4a|natural)$", f.name)
                if m and keep.get(m.group(1)) != int(m.group(2)):
                    rm(f)
        elif what == "vocals" and VOCALS_DIR.exists():
            for f in VOCALS_DIR.glob("*.flac"):
                rm(f)
        elif what == "old":
            limit = time.time() - 60 * 86400
            for r in self.store.q("SELECT id, sung_at FROM songs"):
                files = list(KARAOKE_DIR.glob(f"{r['id']}.*")) if KARAOKE_DIR.exists() else []
                if not files or (r["sung_at"] or 0) > limit or r["id"] in self.kara:
                    continue
                if max(f.stat().st_mtime for f in files) > limit:  # made recently, not sung yet
                    continue
                for f in files:
                    rm(f)
                (VOCALS_DIR / f"{r['id']}.flac").exists() and rm(VOCALS_DIR / f"{r['id']}.flac")
        self.events.emit("songs")
        return {"freed": freed}

    def song(self, id):
        s = self.store.song(id)
        if not s:
            raise UserError("This song isn't in the library anymore.")
        self.store.x("UPDATE songs SET opened = ? WHERE id = ?", (time.time(), id))
        out = {"song": self.song_summary(s), "lines": self.store.lines(id), "words": [],
               "audio": f"/media/audio/{urllib.parse.quote(s['audio'])}" if s.get("audio") else "",
               "video": f"/media/videos/{urllib.parse.quote(s['video'])}" if s.get("video") else "",
               "has_transcript": self.store.transcript(id) is not None, "translation": ""}
        shown = self._shown(s)
        labels = []
        for i, c in enumerate(shown):
            _, label, trs = self._line_translations({**s, "tr_choice": c}, out["lines"])
            labels.append(label)
            for l, t in zip(out["lines"], trs):
                l["tr" if i == 0 else "tr2"] = t
        if not shown:
            for l in out["lines"]:
                l["tr"] = ""
        out["translation"], out["tr_choice"], out["tr_shown"] = " · ".join(labels), shown[0] if shown else "off", shown
        out["tr_available"] = self._tr_available(s, out["lines"])
        out["tr_providers"] = self._tr_providers()
        out["tr_langs"] = [{"code": c, "name": n, "native": bases.NATIVE[c]} for c, n in bases.BASES.items()
                           if bases.SAME.get(c) != s.get("lang")]
        out["tr_base"] = bases.base_of(self.settings)
        kara = self._karaoke_ready(id, s)
        out["karaoke"] = {"ready": bool(kara), "busy": self.kara.get(id)}
        if kara:
            # once made, the song plays from its two parts: the voice's volume makes it the original or the karaoke
            out["stems"] = {"music": f"/media/karaoke/{id}.m4a", "voice": f"/media/karaoke/{id}.voice.m4a"}
            # Karaoke can be in another key (made once per key); Video and Audio stay in the song's own key
            key = int(s.get("kara_key") or 0)
            if key and self._key_ready(id, key):
                tag = self._key_tag(key)
                vf = KARAOKE_DIR / f"{id}{tag}.voice.m4a"
                out["stems_key"] = {"music": f"/media/karaoke/{id}{tag}.m4a",
                                    "voice": f"/media/karaoke/{id}{tag}.voice.m4a?v={int(vf.stat().st_mtime)}"}
                out["karaoke"]["natural"] = self._natural_ready(id, key)
        out["karaoke"]["key"] = int(s.get("kara_key") or 0) if kara else 0
        out["karaoke_view"] = bool(kara) and s.get("view") == "karaoke"
        if out["karaoke_view"] and id not in self.kara:
            k = out["karaoke"]["key"]
            if k and not self._key_ready(id, k):  # its key isn't made (yet, or anymore): make it first, it loads when ready
                self.key_want[id] = k
                self._queue_keys(id, [k], first=True)
            elif k:
                self._queue_natural(id, k)
            self._queue_keys(id, [k + 1, k - 1] + ([1, -1, 2, -2] if k == 0 else []))
        if s.get("lang") in languages.LANGUAGES and out["lines"]:
            out["words"] = self.pick_words(s, out["lines"])
            self._word_forms(s, out["lines"], out["words"])  # as written in its first line (the stand-out words list)
        try:
            heard = self.store.transcript(id) or []
            karaoke_times(out["lines"], heard)
            self._apply_alignment(id, out["lines"])
            (melody_times_syllables if s.get("lang") == "en" else melody_times)(out["lines"], self._melody_notes(id))
            apply_word_times(out["lines"], self.store.word_times(id))
            if not heard and self.settings.get("karaoke") and s.get("audio") and s.get("status") == "ready" and out["lines"]:
                self._queue_timing(id)  # lyrics from subtitles or pasted: listen once in the background for word timings
        except Exception:
            traceback.print_exc()
        out["song"]["sync"] = s.get("sync") or 0
        if id in self.vdl:
            out["vdl"] = {k: self.vdl[id].get(k) for k in ("progress", "eta")}
        return out

    def pick_words(self, s, lines):
        L = self.lang(s["lang"])
        lvl = (self.settings.get("level") or {}).get(s["lang"], "beginner")
        return scoring.pick(L, lines, self.store.vocab(s["lang"]), self.store.in_decks(s["lang"]), lvl,
                            int(self.settings.get("picks") or 12), bool(self.settings.get("include_names")))

    # ------------------------------------------------------------------ review the song (after singing it)
    def _word_forms(self, s, lines, words):
        """Each word as it's written in its first line, with its kind (form, kind, how, parts)."""
        try:
            L, by_idx, forms = self.lang(s["lang"]), {l["idx"]: l for l in lines}, {}
            for w in words:
                li = (w.get("lines") or [None])[0]
                if li in by_idx:
                    if li not in forms:
                        forms[li] = L.word_forms(by_idx[li]["text"])
                    got = forms[li].get(w["lemma"])
                    if got:
                        w["form"], w["kind"], w["how"], w["parts"] = got
        except Exception:
            traceback.print_exc()

    @staticmethod
    def _norm_line(t):
        t = unicodedata.normalize("NFKC", t or "").lower()
        return "".join(c for c in t if c.isalnum())

    def _key_parts(self, s, lines, words):
        """The lines and words that matter most to the song, found without AI: the lines it repeats (chorus, hook),
        the lines with its title, the lines full of stand-out words; the words it repeats, in its title or chorus.
        -> (lines: [{idx, count, reasons, score}], words: [{lemma, ..., reasons, score}])"""
        norm = [self._norm_line(l["text"]) for l in lines]
        groups = []  # [first line index in lines, [positions]]
        for i, n in enumerate(norm):
            if len(n) < 2:
                continue
            for g in groups:
                m = norm[g[0]]
                if n == m or (min(len(n), len(m)) >= 6 and difflib.SequenceMatcher(None, n, m).ratio() >= 0.85):
                    g[1].append(i)
                    break
            else:
                groups.append([i, [i]])
        title = self._norm_line(re.sub(r"\(.*?\)|\[.*?\]|\s[-–]\s.*$", "", s.get("title") or ""))
        picked = {w["lemma"] for w in words if w.get("picked")}
        func = ("pronoun", "determiner", "particle", "conjunction", "auxiliary", "interjection", "preposition", "number")
        content = {w["lemma"] for w in words if not w.get("name") and pos_kind(w.get("pos")) not in func}
        chorus = set()
        out = []
        for first, pos in groups:
            l = lines[first]
            lem = {w["k"] for seg in l["segs"] for w in seg.get("w", [])}
            reasons, score = [], 0.0
            if len(pos) > 1:
                reasons.append("repeated")
                score += 1.6 * min(len(pos) - 1, 3)
                chorus.update(lines[i]["idx"] for i in pos)
            if len(title) >= 2 and title in norm[first]:
                reasons.append("title")
                score += 2.5
            k = len(lem & picked)
            if k:
                reasons.append("words")
                score += 0.9 * min(k, 3)
            score += 0.15 * min(len(lem & content), 5)
            out.append({"idx": l["idx"], "count": len(pos), "reasons": reasons, "score": round(score, 2)})
        key_lines = sorted([x for x in out if x["reasons"]], key=lambda x: -x["score"])[:6]
        kw = []
        for w in words:
            if w.get("name") or not w.get("has_entry") or w["lemma"] not in content:
                continue
            reasons, score = [], 0.35 * min(w["count"], 6) + (0.6 if w.get("picked") else 0)
            if w["count"] > 1:
                reasons.append("repeated")
            if any(i in chorus for i in w["lines"]):
                reasons.append("chorus")
                score += 1.0
            if len(title) >= 2 and self._norm_line(w.get("surface") or w["lemma"]) in title:
                reasons.append("title")
                score += 1.5
            if pos_kind(w.get("pos")) in ("noun", "verb", "adjective", "na-adjective"):
                score += 0.5
            score += 0.4 * max(0.0, 1.0 - abs((w.get("zipf") or 4) - 4.0) / 2.5)  # neither the commonest nor rare
            kw.append({**w, "reasons": reasons, "score": round(score, 2)})
        kw.sort(key=lambda w: -w["score"])
        return key_lines, kw[:10]

    def song_review(self, id):
        """Review the song: what it means (from the local AI, when there is one), its key lines and key words."""
        s = self.store.song(id)
        if not s:
            raise UserError("This song isn't in the library anymore.")
        lines = self.store.lines(id)
        if s.get("lang") not in languages.LANGUAGES or not lines:
            raise UserError("This song has no lyrics split into words yet.")
        _, label, trs = self._line_translations(s, lines)
        for l, t in zip(lines, trs):
            l["tr"] = t
        words = self.pick_words(s, lines)
        self._word_forms(s, lines, words)
        key_lines, key_words = self._key_parts(s, lines, words)
        base = bases.base_of(self.settings)
        row = self.store.one("SELECT data FROM song_meaning WHERE song_id = ? AND base = ?", (id, base))
        ai = json.loads(row["data"]) if row else None
        if ai:  # the AI's lines and words first, with why they matter; the others fill in
            by_n = {i: l["idx"] for i, l in enumerate(lines)}
            mine = {x["idx"]: x for x in key_lines}
            merged = []
            for x in ai.get("lines", []):
                idx = by_n.get(x["n"])
                if idx is None:
                    continue
                m = mine.pop(idx, {"idx": idx, "count": 1, "reasons": [], "score": 0})
                merged.append({**m, "why": x.get("why", "")})
            merged += sorted(mine.values(), key=lambda x: -x["score"])[:max(0, 7 - len(merged))]
            key_lines = merged
            seg_of = {}
            for l in lines:
                for seg in l["segs"]:
                    if seg.get("w"):
                        seg_of.setdefault(seg["t"], seg["w"][0]["k"])
            by_lemma = {w["lemma"]: w for w in words}
            mine = {w["lemma"]: w for w in key_words}
            merged = []
            for x in ai.get("words", []):
                lemma = seg_of.get(x["word"]) or next((k for t, k in seg_of.items() if x["word"] in t), None)
                if lemma and lemma in by_lemma and lemma not in [m.get("lemma") for m in merged]:
                    merged.append({**mine.pop(lemma, by_lemma[lemma]), "why": x.get("why", "")})
                elif not lemma:
                    merged.append({"word": x["word"], "why": x.get("why", "")})
            merged += list(mine.values())[:max(0, 10 - len(merged))]
            key_words = merged
        key_lines.sort(key=lambda x: x["idx"])
        return {"song": self.song_summary(s), "audio": f"/media/audio/{urllib.parse.quote(s['audio'])}" if s.get("audio") else "",
                "lines": lines, "words": words, "key_lines": key_lines, "key_words": key_words,
                "translation": label, "meaning": ai, "base": base,
                "meaning_busy": id in self._meaning_busy, "ai": self._ai_available()}

    def _ai_available(self):
        if oe.installed():
            return True
        try:
            return bool(self._llm(start=False).status().get("has_model"))
        except Exception:
            return False

    def song_meaning(self, id):
        """Asks the local AI what the song means (in the background; a "meaning" event says when it's done)."""
        s = self.store.song(id)
        if not s:
            raise UserError("This song isn't in the library anymore.")
        if id in self._meaning_busy:
            return True
        self._meaning_busy.add(id)
        base = bases.base_of(self.settings)

        def work():
            try:
                lines = [l["text"] for l in self.store.lines(id)]
                data = explain_song(self._llm(), lines, s.get("lang"), base, s.get("title") or "", s.get("artist") or "",
                                    video=s.get("kind") == "video")
                self.store.x("INSERT OR REPLACE INTO song_meaning VALUES(?,?,?,?)",
                             (id, base, json.dumps(data, ensure_ascii=False), time.time()))
                self.events.emit("meaning", id=id, done=True)
            except TranslateError as e:
                self.events.emit("meaning", id=id, error=str(e))
            except Exception as e:
                traceback.print_exc()
                self.events.emit("meaning", id=id, error=str(e))
            finally:
                self._meaning_busy.discard(id)
        threading.Thread(target=work, daemon=True).start()
        return True

    def reanalyze(self, id):
        """Splits the lines into words again (with the current dictionaries) and picks the stand-out words again."""
        s = self.store.song(id)
        if not s or not self.store.lines(id):
            raise UserError("There are no lines to analyze yet.")
        self.analyze(id)
        return self.song(id)

    def _download_song_video(self, sid, url, report=None):
        """The song's video; "" when it can't be had (the song then carries on with the sound only).
        report(fraction, seconds left): progress for a song already in the library."""
        vid.VIDEOS.mkdir(parents=True, exist_ok=True)
        dest = vid.VIDEOS / f"{sid}.mp4"
        height = int(self.settings.get("video_quality") or 720)
        if not report:
            self.progress(sid, "Downloading the video...", 0.05)
            report = lambda f, eta: self.progress(sid, "Downloading the video...", 0.05 + 0.15 * f, eta)  # noqa: E731
        try:
            vid.download_video(url, dest, height, report, lambda p: self.active.__setitem__(sid, p))
            return dest.name if dest.exists() else ""
        except media.MediaError:
            traceback.print_exc()
            return ""
        finally:
            self.active.pop(sid, None)

    def add_video(self, id):
        """Downloads the video for a song added with its sound only."""
        s = self.store.song(id)
        if not s or not s.get("url") or s.get("kind") == "video":
            raise UserError("This song has no link to download a video from.")

        if id in self.vdl:
            return True
        self.vdl[id] = {"progress": 0, "eta": None, "part": 0, "last": 0}

        def report(f, eta):
            # yt-dlp fetches the picture, then the sound: two runs from 0 to 100 %, the picture being most of it
            st = self.vdl.get(id)
            if st is None:
                return
            if f + 0.3 < st["last"]:
                st["part"] = 1
            st["last"] = f
            total = 0.88 * f if st["part"] == 0 else 0.88 + 0.12 * f
            st["progress"] = max(st["progress"], total)
            st["eta"] = None if eta is None or eta < 0 else eta + (5 if st["part"] == 0 else 0)
            self.events.emit("vdl", id=id, progress=st["progress"], eta=st["eta"])

        def work():
            self.events.emit("vdl", id=id, progress=0, eta=None)
            try:
                name = self._download_song_video(id, s["url"], report)
            finally:
                stopped = self.vdl.pop(id, {}).get("stopped")
            if stopped:
                (vid.VIDEOS / f"{id}.mp4").unlink(missing_ok=True)
                self.events.emit("vdl", id=id, stopped=True)
                return
            if name:
                self.store.save_song(id, video=name, view="video")
                self.events.emit("song", id=id, status="video-ready")
            else:
                self.events.emit("song", id=id, status="video-failed")
        threading.Thread(target=work, daemon=True).start()
        return True

    def stop_video(self, id):
        if id in self.vdl:
            self.vdl[id]["stopped"] = True
            p = self.active.get(id)
            if p:
                try:
                    p.kill()
                except Exception:
                    pass
        return True

    def set_view(self, id, view):
        """Study a song with its video or with the sound only."""
        self.store.save_song(id, view=view if view in ("audio", "karaoke") else "video")
        return True

    def save_position(self, id, t):
        """Where you were in the song or clip, to pick up from there next time."""
        self.store.x("UPDATE songs SET position = ? WHERE id = ?", (round(float(t or 0), 2), id))
        return True

    def set_language(self, id, lang):
        self.store.save_song(id, lang=lang)
        self.analyze(id)
        return self.song(id)

    def update_song(self, id, title=None, artist=None, genre=None, title_native=None, artist_native=None):
        fields = {k: v.strip() for k, v in (("title", title), ("artist", artist), ("genre", genre),
                                            ("title_native", title_native), ("artist_native", artist_native)) if v is not None}
        if fields.get("title") == "":
            fields.pop("title")  # a song always keeps a main title
        self.store.save_song(id, **fields)
        self.events.emit("songs")
        return True

    def romanize_names(self, id, title="", artist=""):
        """The title and artist written in the alphabet, from how they're written in the song's native script."""
        s = self.store.song(id) or {}
        code = s.get("lang") or ""
        if code not in languages.LANGUAGES:
            return {"title": "", "artist": ""}
        L = self.lang(code)

        def rom(t):
            t = (t or "").strip()
            if not t or not re.search(r"[^\x00-\u024f]", t):
                return t  # already in the alphabet
            try:
                r = L.romanize(t) or ""
            except Exception:
                return ""
            r = re.sub(r"\s+", " ", r).strip()
            r = re.sub(r"\s+([,.!?)\]」』])", r"\1", re.sub(r"([(\[「『])\s+", r"\1", r))
            if code == "zh":  # names are usually written without tone marks
                r = "".join(c for c in unicodedata.normalize("NFD", r) if unicodedata.category(c) != "Mn").replace("u\u0308", "ü")
            small = {"no", "wa", "ga", "wo", "o", "ni", "de", "to", "e", "mo", "ka", "ya", "he"} if code == "ja" else set()
            return " ".join(w if i and w in small else w[:1].upper() + w[1:] for i, w in enumerate(r.split(" ")))
        return {"title": rom(title), "artist": rom(artist)}

    # ------------------------------------------------------------------ genre
    def find_genre(self, id, title=None, artist=None):
        """The song's genre from Apple's music catalog (the iTunes Search API, no account needed): the store of the
        song's language first (K-Pop, J-Pop…), then the US one. None when nothing matches."""
        s = self.store.song(id) or {}
        names = [(s.get("title_native"), s.get("artist_native") or s.get("artist")), (title or s.get("title"), artist or s.get("artist"))]
        for t, a in dict.fromkeys(((t or "").strip(), (a or "").strip()) for t, a in names):
            if t and not t.startswith("http"):
                g = self._itunes_genre(t, a, s.get("lang") or "")
                if g:
                    return g
        return None

    def _itunes_genre(self, title, artist, lang):
        term = urllib.parse.quote_plus(f"{artist} {title}".strip())
        for country in dict.fromkeys([{"ko": "kr", "ja": "jp", "zh": "tw"}.get(lang, "us"), "us"]):
            try:
                req = urllib.request.Request(f"https://itunes.apple.com/search?term={term}&entity=song&limit=5&country={country}",
                                             headers={"User-Agent": "Kashimochi"})
                with urllib.request.urlopen(req, timeout=10) as r:
                    res = json.loads(r.read().decode("utf-8")).get("results") or []
            except Exception as e:
                print("genre lookup:", e)
                continue
            def score(x):  # the result whose title and artist look most like the song's
                a = difflib.SequenceMatcher(None, (x.get("trackName") or "").lower(), title.lower()).ratio()
                b = difflib.SequenceMatcher(None, (x.get("artistName") or "").lower(), artist.lower()).ratio() if artist else 0.5
                return a + b
            res = [x for x in res if x.get("primaryGenreName")]
            if res:
                best = max(res, key=score)
                if score(best) >= 0.9:
                    return best["primaryGenreName"]
        return None

    def _set_genre(self, sid, g):
        """A genre found for a song: kept, and added to its tags."""
        self.store.save_song(sid, genre=g, genre_tagged=1)
        self._add_tags(sid, [g])

    def find_missing_genres(self):
        """Looks up the genre of every song that has none, and adds it to the song's tags (in the background)."""
        ids = [r["id"] for r in self.store.q("SELECT id FROM songs WHERE COALESCE(kind, 'song') = 'song' AND status = 'ready' "
                                              "AND COALESCE(genre, '') = ''")]

        def work():
            found = 0
            for sid in ids:
                g = self.find_genre(sid)
                if g:
                    self._set_genre(sid, g)
                    found += 1
            self.events.emit("songs")
            self.events.emit("genres", done=True, found=found, total=len(ids))
        threading.Thread(target=work, daemon=True).start()
        return len(ids)

    # ------------------------------------------------------------------ playlists
    def playlists(self):
        out = []
        for r in self.store.q("SELECT * FROM playlists ORDER BY created DESC"):
            out.append({"id": r["id"], "name": r["name"], "songs": json.loads(r["songs"] or "[]"), "created": r["created"]})
        return out

    def playlist_save(self, name, songs=None, id=None):
        name = (name or "").strip() or "Playlist"
        songs = [x for x in dict.fromkeys(songs or [])]
        if id:
            self.store.x("UPDATE playlists SET name = ?, songs = ? WHERE id = ?", (name, json.dumps(songs), id))
            return id
        self.store.x("INSERT INTO playlists(name, songs, created) VALUES(?, ?, ?)", (name, json.dumps(songs), time.time()))
        return self.store.one("SELECT MAX(id) id FROM playlists")["id"]

    def playlist_add(self, id, song):
        p = next((x for x in self.playlists() if x["id"] == id), None)
        if not p:
            raise UserError("This playlist is gone.")
        if song not in p["songs"]:
            p["songs"].append(song)
            self.playlist_save(p["name"], p["songs"], id)
        return True

    def playlist_delete(self, id):
        self.store.x("DELETE FROM playlists WHERE id = ?", (id,))
        return True

    # ------------------------------------------------------------------ jobs
    def _worker(self):
        while True:
            kind, sid, opts = self.jobs.get()
            try:
                if kind == "song":
                    self._job_song(sid)
                elif kind == "transcribe":
                    self._job_transcribe(sid, opts.get("model"))
                elif kind == "gpu":
                    self._job_gpu()
                elif kind == "source":
                    self._job_source(sid)
                elif kind == "proxy":
                    self._job_proxy(sid)
                elif kind == "clip":
                    self._job_clip(sid, opts)
            except UserError as e:
                self._fail(sid, str(e))
            except media.MediaError as e:
                self._fail(sid, str(e))
            except Exception as e:
                traceback.print_exc()
                self._fail(sid, f"Something went wrong: {e}")

    def _done(self, sid):
        self.live.pop(sid, None)
        self._auto_karaoke(sid)
        s = self.store.song(sid)
        if s and (s.get("kind") or "song") == "song" and not s.get("genre"):
            def genre():
                g = self.find_genre(sid)
                if g:
                    self._set_genre(sid, g)
            threading.Thread(target=genre, daemon=True).start()

    def _auto_karaoke(self, sid, force=False):
        """A song added from the Karaoke section gets its karaoke version as soon as it's ready."""
        s = self.store.song(sid)
        if not s or not (force or s.get("auto_kara")) or s.get("status") != "ready" or not s.get("audio"):
            return
        if not VOCAL_MODEL.exists():  # waits for the voice model (downloading)
            if force:
                self.store.save_song(sid, auto_kara=1)
            return
        self.store.save_song(sid, auto_kara=0)
        if self._karaoke_ready(sid, s) or sid in self.kara:
            return
        try:
            self.make_karaoke(sid)
        except Exception as e:
            print("auto karaoke:", e)

    def _queue_transcription(self, sid, model):
        with self.tcond:
            if sid not in [x[0] for x in self.tq]:
                self.tq.append((sid, model))
            self.store.save_song(sid, status="queued")
            self._announce_queue()
            self.tcond.notify_all()

    def _queue_timing(self, sid):
        with self.tcond:
            if sid not in [x[0] for x in self.tq] and sid not in self.running:
                self.tq.append((sid, "timing"))
                self.tcond.notify_all()

    def set_sync(self, id, sync):
        """Shifts the karaoke fill of one song earlier (-) or later (+), in seconds."""
        v = round(max(-3.0, min(3.0, float(sync))), 2)
        self.store.save_song(id, sync=v)
        return v

    def _limit(self):
        try:
            return max(1, min(3, int(self.settings.get("parallel") or 1)))
        except (TypeError, ValueError):
            return 1

    def _announce_queue(self):
        """Tells each waiting song where it is in line (call with tcond held)."""
        for i, (sid, model) in enumerate(self.tq):
            if model in ("timing", "retime", "relisten"):
                continue
            ahead = len(self.running) + i
            step = f"Waiting to be transcribed ({ahead} song{'s' if ahead != 1 else ''} ahead)"
            if i == 0 and len(self.running) < self._limit():
                step = "Starting..."
            self.store.save_song(sid, step=step)
            self.live.pop(sid, None)
            self.events.emit("song", id=sid, status="queued", step=step)

    def _transcriber(self):
        while True:
            with self.tcond:
                while not self.tq or len(self.running) >= self._limit():
                    self.tcond.wait(2)
                sid, model = self.tq.pop(0)
                self.running.add(sid)
                self._announce_queue()
            try:
                if model == "relisten":
                    self._relisten(sid)
                elif model in ("timing", "retime"):
                    self._job_timing(sid, clean=model == "retime")
                elif sid not in self.stopped:
                    self._job_transcribe(sid, model)
                    if self.settings.get("check_lrclib"):
                        threading.Thread(target=self._check_lrclib, args=(sid,), daemon=True).start()
            except UserError as e:
                if model in ("timing", "retime", "relisten"):
                    print("timing:", e)
                else:
                    self._fail(sid, str(e))
            except Exception as e:
                traceback.print_exc()
                if model not in ("timing", "retime", "relisten"):
                    self._fail(sid, f"Something went wrong: {e}")
            finally:
                with self.tcond:
                    self.running.discard(sid)
                    self._announce_queue()
                    self.tcond.notify_all()

    def _fail(self, sid, msg):
        if self.closing:  # the app is closing: leave the song as it was so it carries on next time
            return
        self.live.pop(sid, None)
        if sid in self.stopped:  # stopped on purpose: cancel() already said so
            return
        if sid and self.store.song(sid):
            self.store.save_song(sid, status="failed", error=msg, step="")
        self.events.emit("song", id=sid, status="failed", error=msg)
        self.events.emit("songs")

    def _job_song(self, sid):
        s = self.store.song(sid)
        if not s or s.get("status") == "stopped":
            return
        self.stopped.discard(sid)
        self.store.save_song(sid, status="working")
        if sid.startswith("pending-") or not s.get("audio"):
            self.progress(sid, "Reading the link...", 0.02)
            info = media.fetch_info(s["url"])
            real = info["id"]
            if real != sid and sid.startswith("pending-"):  # a song started over keeps its id
                existing = self.store.song(real)
                tags = json.loads(s.get("tags") or "[]")
                if existing and existing.get("status") == "ready":
                    if tags:
                        self._add_tags(real, tags)
                    if s.get("auto_kara"):
                        self._auto_karaoke(real, force=True)
                    self.store.delete_song(sid)
                    self.events.emit("songs")
                    self.events.emit("song", id=sid, status="duplicate", replaced_by=real)
                    return
                self.store.delete_song(sid)
                self.store.save_song(real, url=info["url"], lang=s.get("lang") or "auto", status="working",
                                     tags=json.dumps(tags, ensure_ascii=False), auto_kara=s.get("auto_kara") or 0)
                self.events.emit("song", id=sid, status="renamed", replaced_by=real)
                self.live[real] = self.live.pop(sid, {"started": time.time()})
                sid = real
            lang = s.get("lang") or "auto"
            if lang == "auto":
                site_lang = info["language"][:2] if info["language"][:2] in languages.LANGUAGES else ""
                guess = languages.detect(info["full_title"] + " " + info["title"] + " " + info["artist"])
                if guess == "zh" and site_lang != "zh":
                    guess = ""  # kanji-only titles are often Japanese: let the transcription hear which it is
                lang = guess or site_lang or "auto"
            self.store.save_song(sid, title=info["title"], artist=info["artist"], duration=info["duration"], lang=lang)
            self.events.emit("songs")
            video = ""
            if self.settings.get("song_video"):
                video = self._download_song_video(sid, info["url"])
                if sid in self.stopped:
                    return
            if video:
                # the sound for the transcription and the card clips comes from the video file
                AUDIO.mkdir(parents=True, exist_ok=True)
                audio = Path(vid.extract_audio(vid.VIDEOS / video, AUDIO / f"{sid}.m4a")).name
            else:
                self.progress(sid, "Downloading the audio...", 0.05)
                try:
                    audio = media.download_audio(info["url"], sid, lambda f, eta: self.progress(
                        sid, "Downloading the audio...", 0.05 + 0.15 * f, eta), lambda p: self.active.__setitem__(sid, p))
                finally:
                    self.active.pop(sid, None)
            if sid in self.stopped:
                return
            if video:
                self.store.save_song(sid, video=video)
            thumb = media.save_cover(info["thumb"], sid)
            if not thumb and video:
                COVERS.mkdir(parents=True, exist_ok=True)
                f = vid.frame(vid.VIDEOS / video, min(30.0, (info.get("duration") or 60) * 0.3), COVERS / f"{sid}.jpg")
                thumb = Path(f).name if f else ""
            self.store.save_song(sid, audio=audio, thumb=thumb)
            self.events.emit("songs")
            if self._song_subtitles(sid, info):
                return
        self._queue_transcription(sid, None)

    def _song_subtitles(self, sid, info):
        """Lyrics from the video's own subtitles when it has people-made ones in the language being
        studied (timed already, usually more accurate than a transcription); English subtitles become
        the line-by-line translation. False when there are none: the song is then transcribed."""
        choices = vid.link_sub_choices(info)
        if not choices:
            return False
        s = self.store.song(sid)
        lang = s.get("lang")
        human = [c for c in choices if not c["auto"] and c["lang"] in languages.LANGUAGES]
        if lang not in languages.LANGUAGES and len({c["lang"] for c in human}) == 1:
            lang = human[0]["lang"]
            self.store.save_song(sid, lang=lang)
        src = {"id": sid, "kind": "link", "ref": info["url"], "extra": {"url": info["url"]}}
        try:
            en = self._choose_sub(choices, lang, "auto", english=True)
            if en:
                self.progress(sid, "Getting the English subtitles...", 0.2)
                cues = self._sub_cues(src, en)
                if cues:
                    label = "English subtitles" + (" (machine translation)" if en.get("auto") else "")
                    self.store.x("INSERT OR REPLACE INTO translations VALUES(?,?,?)",
                                 (sid, json.dumps(cues, ensure_ascii=False), label))
            target = self._choose_sub(choices, lang, "auto") if self.settings.get("prefer_subs") and \
                lang in languages.LANGUAGES else None
            if not target:
                return False
            self.progress(sid, "Reading the subtitles...", 0.22)
            cues = self._sub_cues(src, target)
            if len(cues) < 3:
                return False
            self.store.save_lines(sid, [{"start": round(c["start"], 2), "end": round(c["end"], 2), "text": c["text"]} for c in cues])
            self.store.save_song(sid, lyrics_source=f"Subtitles ({target['label']})")
            self.analyze(sid)
            self.store.save_song(sid, status="ready", step="", error="")
            self._done(sid)
            threading.Thread(target=self._auto_translate, args=(sid,), daemon=True).start()
            self.events.emit("song", id=sid, status="ready")
            self.events.emit("songs")
            return True
        except Exception:
            traceback.print_exc()
            return False
        finally:
            for f in vid.SOURCES.glob(f"{sid}.*"):
                f.unlink(missing_ok=True)

    def _check_lrclib(self, sid):
        s = self.store.song(sid)
        try:
            found = self._lrclib_names(s)
        except Exception:
            return
        good = [f for f in found if f["synced"] and (not s.get("duration") or abs((f["duration"] or 0) - s["duration"]) < 8)]
        if good:
            self.events.emit("lrclib", id=sid, count=len(good))

    def _job_transcribe(self, sid, model=None):
        s = self.store.song(sid)
        if not s or sid in self.stopped:
            return
        model = model or self.settings.get("model") or "turbo"
        self.store.save_song(sid, status="working")
        self.progress(sid, "Getting the speech model ready...", 0.2)
        result = self._run_whisper(sid, s, model)
        words = result["words"]
        self.store.save_transcript(sid, words, model)
        lang = s.get("lang")
        if lang not in languages.LANGUAGES and result.get("language") in languages.LANGUAGES:
            self.store.save_song(sid, lang=result["language"])
        lines = lyr.lines_from_transcript(words)
        if not lines:
            raise UserError("No singing was found in this song. You can paste the lyrics instead.")
        self.store.save_lines(sid, lines)
        self.store.save_song(sid, lyrics_source=f"Transcription ({model})")
        self.analyze(sid)
        self.store.save_song(sid, status="ready", step="", error="")
        self._done(sid)
        threading.Thread(target=self._auto_translate, args=(sid,), daemon=True).start()
        self.events.emit("song", id=sid, status="ready")
        self.events.emit("songs")

    def _job_timing(self, sid, clean=False):
        """Listens to a song only to learn when each word is sung: lyrics that came from elsewhere, or (clean) the
        song again on its separated voice once it has a karaoke version, for more precise karaoke timing."""
        s = self.store.song(sid)
        if not s or not s.get("audio") or (self.store.transcript(sid) and not clean):
            return
        voice = VOCALS_DIR / f"{sid}.flac"
        if clean and not voice.exists():
            return
        model = self.settings.get("model") or "turbo"
        result = self._run_whisper(sid, s, model, quiet=True, voice=voice if clean else None)
        if result.get("words"):
            self.store.save_transcript(sid, result["words"], model)
        self.events.emit("timing", id=sid)
        if clean:
            self._queue_align(sid, force=True)

    def _relisten(self, sid):
        """Re-analyze song › Lyric timing: the words listened to again, then each line moved to where it's sung
        (only near where it is now, so a line can't jump to a repeat of it elsewhere)."""
        s = self.store.song(sid)
        if not s or not s.get("audio"):
            return
        voice = VOCALS_DIR / f"{sid}.flac"
        try:
            result = self._run_whisper(sid, s, self.settings.get("model") or "turbo", quiet=True, voice=voice if voice.exists() else None)
            words = result.get("words")
            if words:
                self.store.save_transcript(sid, words, self.settings.get("model") or "turbo")
                lines = self.store.lines(sid)
                sung = lyr.align([{**l, "start": None, "end": None} for l in lines], words, fill=False)
                for l, a in zip(lines, sung):
                    if a["start"] is None:
                        continue
                    if l["start"] is None or l["start"] - 4 <= a["start"] <= max(l["end"] or 0, l["start"] + 8) + 2:
                        l["start"], l["end"] = a["start"], a["end"]
                self.store.save_lines(sid, lines)
            self._queue_align(sid, force=True)
        finally:
            self.events.emit("reanalyze", id=sid, part="timing", done=True)
            self.events.emit("timing", id=sid)

    def _retime_after_karaoke(self, sid):
        """The karaoke version is made: if the words were timed on the full song, time them again on the clean
        voice (in the background); then line the timing up with the singing."""
        voice = VOCALS_DIR / f"{sid}.flac"
        made = self.store.transcript_time(sid)
        if voice.exists() and (not made or made < voice.stat().st_mtime - 5):
            with self.tcond:
                if sid not in [x[0] for x in self.tq] and sid not in self.running:
                    self.tq.append((sid, "retime"))
                    self.tcond.notify_all()
        else:
            self.events.emit("timing", id=sid)
            self._queue_align(sid, force=True)

    def retime_check(self, id):
        """Opening a song to sing: one made into karaoke before this existed gets its finer timing now."""
        s = self.store.song(id)
        voice = VOCALS_DIR / f"{id}.flac"
        made = self.store.transcript_time(id)
        if s and self._karaoke_ready(id, s) and voice.exists() and made and made < voice.stat().st_mtime - 5:
            self._retime_after_karaoke(id)
            return True
        if s and self._karaoke_ready(id, s) and not (KARAOKE_DIR / f"{id}.align.json").exists():
            self._queue_align(id)  # a song made into karaoke before precise timing existed
        return False

    # ---------- precise lyric timing (forced alignment on the clean voice)
    def _queue_align(self, sid, force=False):
        """Precise timing for a song, in the background (one song at a time); the model downloads first if needed."""
        if not self.settings.get("precise_timing"):
            return
        if not hasattr(self, "_align_q"):
            import queue
            self._align_q, self._align_set = queue.Queue(), set()
            threading.Thread(target=self._align_worker, daemon=True).start()
        if sid in self._align_set:
            return
        self._align_set.add(sid)
        self._align_q.put((sid, force))

    def _align_worker(self):
        while True:
            sid, force = self._align_q.get()
            try:
                if not self.closing:
                    self._align_song(sid, force)
            except Exception:
                traceback.print_exc()
            finally:
                self._align_set.discard(sid)

    def _aligner_model(self):
        """The lyric-timing model, downloaded once (a few hundred MB) from the app's "models" release."""
        if all((ALIGN_DIR / f).exists() for f in ALIGN_FILES):
            if getattr(self, "_aligner", None) is None:
                import aligner
                self._aligner = aligner.Aligner(ALIGN_DIR / ALIGN_FILES[0], ALIGN_DIR / ALIGN_FILES[1])
            return self._aligner
        ALIGN_DIR.mkdir(parents=True, exist_ok=True)
        for name in ALIGN_FILES:
            dest = ALIGN_DIR / name
            if dest.exists():
                continue
            part = dest.with_suffix(dest.suffix + ".part")
            try:
                req = urllib.request.Request(ALIGN_URL + name, headers={"User-Agent": "Kashimochi"})
                with urllib.request.urlopen(req, timeout=60) as r, open(part, "wb") as out:
                    total, done, last = int(r.headers.get("Content-Length") or 0), 0, 0.0
                    while True:
                        chunk = r.read(1 << 20)
                        if not chunk:
                            break
                        out.write(chunk)
                        done += len(chunk)
                        if total and time.time() - last > 1:
                            last = time.time()
                            self.events.emit("align", progress=done / total, step=f"Getting the lyric timing model: {done / 1e6:.0f} of {total / 1e6:.0f} MB")
                part.replace(dest)
            except Exception as e:
                part.unlink(missing_ok=True)
                print("lyric timing model:", e)
                return None
        self.events.emit("align", done=True, step="The lyric timing model is ready.")
        return self._aligner_model()

    def _align_song(self, sid, force=False):
        """Each line's syllables placed where they're sung in the separated voice; saved next to the karaoke files.
        Lines the model isn't sure about (or that changed since) keep the timing worked out from the transcription."""
        s = self.store.song(sid)
        cache = KARAOKE_DIR / f"{sid}.align.json"
        if not s or s.get("lang") not in languages.LANGUAGES or (cache.exists() and not force):
            return
        voice = VOCALS_DIR / f"{sid}.flac"
        if not voice.exists():
            voice = KARAOKE_DIR / f"{sid}.voice.m4a"
        if not voice.exists():
            return
        model = self._aligner_model()
        if model is None:
            return
        import numpy as np
        import aligner
        p = subprocess.run([media.tool("ffmpeg"), "-v", "error", "-nostdin", "-i", str(voice), "-ac", "1", "-ar", "16000",
                            "-f", "f32le", "-"], capture_output=True, timeout=600, creationflags=NO_WINDOW, stdin=subprocess.DEVNULL)
        wave = np.frombuffer(p.stdout, np.float32)
        out, kept = {}, 0
        for l in self.store.lines(sid):
            if l["start"] is None or l["end"] is None or not l.get("segs"):
                continue
            units = aligner.units_of(s["lang"], l["segs"], KEEP)
            n = sum(1 for sg in l["segs"] for c in sg.get("t", "") if KEEP.match(c))
            if not units or not n:
                continue
            a, b = max(0.0, l["start"] - 0.6), l["end"] + 0.8
            times, conf = model.align_units(wave[int(a * 16000):int(b * 16000)], units, offset=a)
            if conf >= 0.12 and times:
                out[str(l["idx"])] = {"text": l["text"], "t": [times.get(i) for i in range(n)], "c": round(conf, 3)}
                kept += 1
        tmp = cache.with_suffix(".part")
        tmp.write_text(json.dumps({"v": 1, "lines": out}), encoding="utf-8")
        tmp.replace(cache)
        self._align_cache = {}
        print(f"lyric timing {sid}: {kept} lines aligned")
        self.events.emit("timing", id=sid)

    def _apply_alignment(self, sid, lines):
        """The precise timing, where there is some, in place of the worked-out fill (kt per seg, as karaoke_times)."""
        f = KARAOKE_DIR / f"{sid}.align.json"
        if not f.exists():
            return
        cache = getattr(self, "_align_cache", None) or {}
        self._align_cache = cache
        m = f.stat().st_mtime
        if cache.get(sid, (None,))[0] != m:
            try:
                cache[sid] = (m, json.loads(f.read_text(encoding="utf-8")).get("lines", {}))
            except (OSError, ValueError):
                return
        got = cache[sid][1]
        for l in lines:
            g = got.get(str(l.get("idx")))
            segs = l.get("segs") or []
            if not g or g.get("text") != l.get("text") or not segs:
                continue
            t = list(g["t"])
            if not any(t):
                continue
            # characters without a time (punctuation-like, unknown) share the gap between their neighbours
            k = 0
            while k < len(t):
                if t[k]:
                    k += 1
                    continue
                j = k
                while j < len(t) and not t[j]:
                    j += 1
                a = t[k - 1][1] if k else (t[j][0] if j < len(t) else l.get("start") or 0)
                b = t[j][0] if j < len(t) else a + 0.15 * (j - k)
                d = max(0.0, b - a) / (j - k)
                for x in range(k, j):
                    t[x] = [round(a + d * (x - k), 3), round(a + d * (x - k + 1), 3)]
                k = j
            per, i = [], 0
            for sg in segs:
                cs = [c for c in sg.get("t", "") if KEEP.match(c)]
                per.append([list(x) for x in t[i:i + len(cs)]])
                i += len(cs)
            if i == len(t):
                l["kt"], l["kx"], l["kt_fa"] = per, 1.0, True

    def _separate(self, sid, s, report=None):
        """Runs separate.py: the voice alone (16 kHz FLAC, for transcription) and the music without it (.m4a, for karaoke).
        report(fraction, seconds left, text). Returns True when both files are there."""
        src = AUDIO / s["audio"]
        VOCALS_DIR.mkdir(parents=True, exist_ok=True)
        KARAOKE_DIR.mkdir(parents=True, exist_ok=True)
        voice, music, sing = VOCALS_DIR / f"{sid}.flac", KARAOKE_DIR / f"{sid}.m4a", KARAOKE_DIR / f"{sid}.voice.m4a"
        device = {"on": "cuda", "off": "cpu"}.get(self.settings.get("gpu"), "auto")
        args = [python(), str(APP / "separate.py"), str(src), str(voice), str(VOCAL_MODEL), device, str(os.getpid()), str(music), str(sing)]
        # one separation at a time: two at once share the graphics card's memory and can stall each other
        if not self.sep_lock.acquire(blocking=False):
            if report:
                report(0, -1, "Waiting for another song's voice separation...")
            self.sep_lock.acquire()
        try:
            p = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                                 errors="replace", env=env(), creationflags=NO_WINDOW, stdin=subprocess.DEVNULL)
            self.active[f"{sid}|sep"] = p
            tail, last, hung = [], [time.time()], []

            def watch():  # no news for SEP_SILENCE seconds: it's stuck, so it's stopped (and the song can try again)
                while p.poll() is None:
                    time.sleep(5)
                    if time.time() - last[0] > SEP_SILENCE:
                        hung.append(True)
                        try:
                            p.kill()
                        except Exception:
                            pass
                        return
            threading.Thread(target=watch, daemon=True).start()
            for line in p.stdout:
                last[0] = time.time()
                line = line.rstrip()
                if line.startswith("@@ "):
                    _, frac, eta, text = line.split(" ", 3)
                    if report:
                        report(float(frac), float(eta), text)
                elif line:
                    tail.append(line)
            code = p.wait()
            self.active.pop(f"{sid}|sep", None)
        finally:
            self.sep_lock.release()
        if hung:
            print("separation stopped responding:", sid, "\n".join(tail[-5:]))
            for f in (voice, music, sing):
                f.unlink(missing_ok=True)
            raise RuntimeError("the voice separation stopped responding. Try again; if it happens again, restart Kashimochi")
        if code != 0 or not voice.exists():
            print("separation failed:", "\n".join(tail[-5:]))
            for f in (voice, music, sing):
                f.unlink(missing_ok=True)
            raise RuntimeError(next((x[3:] for x in reversed(tail) if x.startswith("!! ")), "the separation didn't finish"))
        return music.exists() and sing.exists()

    def _karaoke_ready(self, sid, s):
        """The song's two parts (music, voice), when they've been made from its current sound."""
        f, v = KARAOKE_DIR / f"{sid}.m4a", KARAOKE_DIR / f"{sid}.voice.m4a"
        if s.get("audio") and f.exists() and v.exists() and (AUDIO / s["audio"]).exists() \
                and f.stat().st_mtime >= (AUDIO / s["audio"]).stat().st_mtime:
            return f
        return None

    def make_karaoke(self, id):
        """Makes the song's karaoke version in the background: the music without the singer (and the video with it)."""
        s = self.store.song(id)
        if not s or not s.get("audio"):
            raise UserError("This song has no sound yet.")
        if not VOCAL_MODEL.exists():
            raise UserError("Download the voice separation model first (Settings › Clean vocals).")
        if id in self.kara:
            return True
        if s.get("status") in ("working", "queued"):  # the song is still being made: its karaoke version comes right after
            self.store.save_song(id, auto_kara=1)
            return {"waiting": True}
        self.kara[id] = {"progress": 0, "eta": None, "step": "Starting…"}
        self.store.save_song(id, auto_kara=1)  # until it's done: made again if Kashimochi closes before

        def report(frac, eta, text):
            st = self.kara.get(id)
            if st is None:
                return
            st.update(progress=0.95 * frac, eta=None if eta < 0 else eta, step=text.replace("Separating the vocals", "Taking the voice out"))
            self.events.emit("kara", id=id, **st)

        def work():
            self.events.emit("kara", id=id, progress=0, eta=None, step="Starting…")
            try:
                self._separate(id, s, report)
                stopped = self.kara.pop(id, {}).get("stopped")
                if stopped:
                    raise UserError("Stopped.")
                self.store.save_song(id, view="karaoke", auto_kara=0)
                self.events.emit("kara", id=id, done=True)
                self._queue_keys(id, [1, -1, 2, -2])  # the keys most often used, ready before they're asked for
                threading.Thread(target=lambda: (self.pitch(id), self._analyze_quietly(id), self._retime_after_karaoke(id),
                                                 self.events.emit("timing", id=id)), daemon=True).start()  # melody, grid, finer timing
            except Exception as e:
                stopped = self.kara.pop(id, {}).get("stopped")
                self.store.save_song(id, auto_kara=0)
                print("karaoke:", id, e)
                for f in KARAOKE_DIR.glob(f"{id}.*"):
                    f.unlink(missing_ok=True)
                self.events.emit("kara", id=id, stopped=True) if stopped else self.events.emit("kara", id=id, error=f"Couldn't make the karaoke version: {e}")
        threading.Thread(target=work, daemon=True).start()
        return True

    @staticmethod
    def _key_tag(semi):
        return f".k{'+' if semi > 0 else '-'}{abs(semi)}"

    def _key_ready(self, sid, semi):
        base = KARAOKE_DIR / f"{sid}.m4a"
        files = [KARAOKE_DIR / f"{sid}{self._key_tag(semi)}{x}.m4a" for x in ("", ".voice")]
        return base.exists() and all(f.exists() and f.stat().st_mtime >= base.stat().st_mtime for f in files)

    def _shift(self, src, out, semi):
        """The same sound, semi semitones higher or lower, at the same speed."""
        ratio = 2 ** (semi / 12)
        ff = media.tool("ffmpeg")
        tries = [f"rubberband=pitch={ratio:.6f}:formant=preserved",
                 f"asetrate=44100*{ratio:.6f},aresample=44100,atempo={1 / ratio:.6f}"]
        for af in tries:
            code, _, err = media.run([ff, "-v", "error", "-nostdin", "-y", "-i", str(src), "-af", af,
                                      "-ar", "44100", "-c:a", "aac", "-b:a", "192k", str(out)], timeout=900)
            if code == 0 and out.exists():
                return
            print("key change:", af.split("=")[0], err[-200:])
        out.unlink(missing_ok=True)
        raise RuntimeError("ffmpeg couldn't change the key")

    def _make_key(self, sid, semi):
        """Music and voice in the new key, both at once."""
        tag, errs = self._key_tag(semi), []

        def one(x):
            tmp = KARAOKE_DIR / f"{sid}{tag}{x}.part.m4a"
            try:
                self._shift(KARAOKE_DIR / f"{sid}{x}.m4a", tmp, semi)
                os.replace(tmp, KARAOKE_DIR / f"{sid}{tag}{x}.m4a")
            except Exception as e:
                tmp.unlink(missing_ok=True)
                errs.append(e)
        base = KARAOKE_DIR / f"{sid}.m4a"
        todo = [x for x in ("", ".voice") if not ((f := KARAOKE_DIR / f"{sid}{tag}{x}.m4a").exists() and f.stat().st_mtime >= base.stat().st_mtime)]
        ts = [threading.Thread(target=one, args=(x,), daemon=True) for x in todo]
        [t.start() for t in ts]
        [t.join() for t in ts]
        if errs:
            for f in KARAOKE_DIR.glob(f"{sid}{tag}*"):
                f.unlink(missing_ok=True)
            raise errs[0]

    def _queue_keys(self, sid, keys, first=False):
        """Keys made in the background, one song at a time: the one asked for comes first, then those around it."""
        with self.key_lock:
            q = self.key_q.setdefault(sid, [])
            for k in (reversed(keys) if first else keys):
                if k == 0 or not -6 <= k <= 6 or self._key_ready(sid, k):
                    continue
                if k in q:
                    q.remove(k)
                q.insert(0, k) if first else q.append(k)
            if self.key_worker.get(sid) or not q:
                return
            self.key_worker[sid] = True
        threading.Thread(target=self._key_work, args=(sid,), daemon=True).start()

    def _key_work(self, sid):
        while True:
            with self.key_lock:
                q = self.key_q.get(sid) or []
                if not q:
                    self.key_worker.pop(sid, None)
                    return
                semi = q.pop(0)
            try:
                if not self._key_ready(sid, semi):
                    self._make_key(sid, semi)
                err = None
            except Exception as e:
                err = f"Couldn't change the key: {e}"
            want = self.key_want.get(sid)
            if want == semi:  # the key the singer is waiting for
                self.key_want.pop(sid, None)
                if err:
                    self.events.emit("key", id=sid, key=semi, error=err)
                else:
                    self.store.save_song(sid, kara_key=semi)
                    self.events.emit("key", id=sid, key=semi, done=True)
                    self._queue_natural(sid, semi)
            elif err:
                print(err)

    # the guide vocal in another key, sung again by the guide voice (1.8): the key is made at once with the usual pitch
    # shift (quick, a bit metallic), then the guide voice's version replaces the voice in the background, for the key
    # the singer picked (the ones around it, made ahead, stay as they are until picked)
    def _natural_mark(self, sid, semi):
        return KARAOKE_DIR / f"{sid}{self._key_tag(semi)}.voice.natural"

    def _natural_ready(self, sid, semi):
        m, v = self._natural_mark(sid, semi), KARAOKE_DIR / f"{sid}{self._key_tag(semi)}.voice.m4a"
        return m.exists() and v.exists() and m.stat().st_mtime >= v.stat().st_mtime - 1

    def _natural_undo(self):
        """With the natural guide voice off, the keys it sang go back to the usual pitch shift (made again when sung)."""
        # 1.7.2: the first try (OpenVPI's vocoder, non-commercial licence) is gone: its model and the keys it sang too
        first_try = (MODELS / "vocoder").exists()
        shutil.rmtree(MODELS / "vocoder", ignore_errors=True)
        if (self.settings.get("natural_voice") and not first_try) or not KARAOKE_DIR.exists():
            return
        for m in KARAOKE_DIR.glob("*.voice.natural"):
            m.with_suffix(".m4a").unlink(missing_ok=True)  # <id>.k+N.voice.m4a
            m.unlink(missing_ok=True)

    def _queue_natural(self, sid, semi):
        if not semi or not self.settings.get("natural_voice") or self._natural_ready(sid, semi):
            return
        with self.key_lock:
            if (sid, semi) in self.nat_q:
                return
            self.nat_q.append((sid, semi))
            if self.nat_busy:
                return
            self.nat_busy = True
        threading.Thread(target=self._natural_work, daemon=True).start()

    def _natural_work(self):
        while True:
            with self.key_lock:
                if not self.nat_q:
                    self.nat_busy = False
                    return
                sid, semi = self.nat_q.pop(0)
            try:
                if self._key_ready(sid, semi) and not self._natural_ready(sid, semi):
                    self._make_natural(sid, semi)
            except Exception as e:
                print("natural guide vocal:", e)

    def _guide_voice(self):
        """True once the guide voice's models are here; downloads them the first time (about 2 GB)."""
        import guidevoice
        if all((GUIDE_DIR / f).exists() for f in guidevoice.FILES):
            return True
        GUIDE_DIR.mkdir(parents=True, exist_ok=True)
        for i, name in enumerate(guidevoice.FILES):
            dest = GUIDE_DIR / name
            if dest.exists():
                continue
            part = dest.with_suffix(dest.suffix + ".part")
            try:
                req = urllib.request.Request(GUIDE_URL + name, headers={"User-Agent": "Kashimochi"})
                with urllib.request.urlopen(req, timeout=60) as r, open(part, "wb") as out:
                    total, done, last = int(r.headers.get("Content-Length") or 0), 0, 0.0
                    while True:
                        chunk = r.read(1 << 20)
                        if not chunk:
                            break
                        out.write(chunk)
                        done += len(chunk)
                        if total and time.time() - last > 1:
                            last = time.time()
                            self.events.emit("natural", progress=done / total, step=f"Getting the guide voice ({i + 1} of {len(guidevoice.FILES)}): {done / 1e6:.0f} of {total / 1e6:.0f} MB")
                part.replace(dest)
            except Exception as e:
                part.unlink(missing_ok=True)
                print("guide voice model:", e)
                self.events.emit("natural", error=True, step="Couldn't download the guide voice. It will try again next time.")
                return False
        self.events.emit("natural", done=True, step="The guide voice is ready.")
        return True

    def _read_mono(self, path, sr, dest):
        p = subprocess.run([media.tool("ffmpeg"), "-v", "error", "-nostdin", "-y", "-i", str(path), "-ac", "1", "-ar", str(sr),
                            "-f", "f32le", str(dest)], capture_output=True, timeout=600, creationflags=NO_WINDOW, stdin=subprocess.DEVNULL)
        return p.returncode == 0 and Path(dest).exists() and Path(dest).stat().st_size > 0

    def _make_natural(self, sid, semi):
        """The guide vocal in another key, sung again by the guide voice (guidevoice.py, run apart: it takes a while
        on the processor, much less on a graphics card)."""
        if not self._guide_voice():
            return
        tag = self._key_tag(semi)
        src, dest = KARAOKE_DIR / f"{sid}.voice.m4a", KARAOKE_DIR / f"{sid}{tag}.voice.m4a"
        t0 = time.time()
        self.events.emit("natural", id=sid, key=semi, busy=True, progress=0)
        tmpd = Path(tempfile.mkdtemp(prefix="lyricards-gv-"))
        try:
            a44, a16, out = tmpd / "in44.f32", tmpd / "in16.f32", tmpd / "out.f32"
            if not (self._read_mono(src, 44100, a44) and self._read_mono(src, 16000, a16)):
                raise RuntimeError("couldn't read the voice")
            device = {"on": "cuda", "off": "cpu"}.get(self.settings.get("gpu"), "auto")
            proc = subprocess.Popen([python(), str(APP / "guidevoice.py"), str(GUIDE_DIR), str(a44), str(a16), str(out),
                                     str(semi), device], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env(),
                                    creationflags=NO_WINDOW, stdin=subprocess.DEVNULL)
            for line in proc.stdout:
                if line.startswith("progress "):
                    self.events.emit("natural", id=sid, key=semi, busy=True, progress=float(line.split()[1]))
            err = proc.stderr.read()
            if proc.wait() != 0 or not out.exists():
                raise RuntimeError((err or "the guide voice stopped")[-300:])
            part = KARAOKE_DIR / f"{sid}{tag}.voice.natural.part.m4a"
            q = subprocess.run([media.tool("ffmpeg"), "-v", "error", "-nostdin", "-y", "-f", "f32le", "-ar", "44100", "-ac", "1",
                                "-i", str(out), "-ac", "2", "-c:a", "aac", "-b:a", "192k", str(part)], capture_output=True,
                               timeout=600, creationflags=NO_WINDOW, stdin=subprocess.DEVNULL)
            if q.returncode != 0 or not part.exists():
                part.unlink(missing_ok=True)
                raise RuntimeError(q.stderr.decode(errors="replace")[-200:])
            if not self._key_ready(sid, semi):  # the karaoke version was made again meanwhile
                part.unlink(missing_ok=True)
                return
            os.replace(part, dest)
        finally:
            shutil.rmtree(tmpd, ignore_errors=True)
        self._natural_mark(sid, semi).write_text("")
        print(f"guide voice {sid}{tag}: {time.time() - t0:.0f} s")
        self.events.emit("natural", id=sid, key=semi, done=True)
        self.events.emit("key", id=sid, key=semi, done=True)  # the player picks up the new voice

    def set_key(self, id, semi):
        """Karaoke key: -6 to +6 semitones. Each key is made once (music and voice) and kept."""
        semi = max(-6, min(6, int(semi)))
        s = self.store.song(id)
        if not s or not self._karaoke_ready(id, s):
            raise UserError("Make the karaoke version first.")
        near = [semi + 1, semi - 1] if semi else []
        if semi == 0 or self._key_ready(id, semi):
            self.key_want.pop(id, None)
            self.store.save_song(id, kara_key=semi)
            self._queue_keys(id, near)  # ready for the next click
            if semi:
                self._queue_natural(id, semi)
            return {"ready": True, "key": semi}
        self.key_want[id] = semi
        self._queue_keys(id, [semi] + near, first=True)
        return {"ready": False, "key": semi}

    # ------------------------------------------------------------------ saving: the instrumental, a karaoke video
    def _export_folder(self):
        folder = Path(self.settings.get("export_folder") or Path.home() / "Downloads")
        folder.mkdir(parents=True, exist_ok=True)
        return folder

    def _export_name(self, s, what, ext):
        base = s.get("title") or s["id"]
        if s.get("artist"):
            base = f"{s['artist']} - {base}"
        base = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", base).strip(" .")[:110]
        return self._unique(self._export_folder() / f"{base} ({what}){ext}")

    @staticmethod
    def _unique(path):
        n, p = 2, path
        while p.exists():
            p = path.with_name(f"{path.stem} {n}{path.suffix}")
            n += 1
        return p

    def _sung_music(self, id, s):
        """The music without the singer, in the key it's sung in now."""
        key = int(s.get("kara_key") or 0)
        if key and self._key_ready(id, key):
            return KARAOKE_DIR / f"{id}{self._key_tag(key)}.m4a", key
        return KARAOKE_DIR / f"{id}.m4a", 0

    def export_instrumental(self, id):
        """The instrumental (the music without the singer, in its current key) into the export folder."""
        s = self.store.song(id)
        if not s or not self._karaoke_ready(id, s):
            raise UserError("Make the karaoke version first.")
        music, key = self._sung_music(id, s)
        what = "instrumental" + (f", key {'+' if key > 0 else ''}{key}" if key else "")
        out = self._export_name(s, what, ".m4a")
        shutil.copyfile(music, out)
        return {"path": str(out)}

    def _ass(self, id, s):
        """The karaoke lyrics as an .ass subtitle file: two staggered lines that fill as they're sung."""
        d = self.song(id)
        st = self.settings.data
        lines = [l for l in d["lines"] if l.get("start") is not None and l.get("end") is not None]
        sync = float(s.get("sync") or 0)
        fonts = {"ko": ("Malgun Gothic", "Apple SD Gothic Neo"), "ja": ("Yu Gothic", "Hiragino Sans"),
                 "zh": ("Microsoft YaHei", "PingFang SC")}.get(s.get("lang"), ("Segoe UI", "Helvetica Neue"))
        font = fonts[1] if sys.platform == "darwin" else fonts[0]

        def col(hexc, default):
            h = (hexc or default).lstrip("#")
            return f"&H00{h[4:6]}{h[2:4]}{h[0:2]}".upper()

        def ts(t):
            t = max(0.0, t)
            return f"{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}"
        out = ["[Script Info]", "ScriptType: v4.00+", "PlayResX: 1920", "PlayResY: 1080", "WrapStyle: 2", "",
               "[V4+ Styles]",
               "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
               "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
               f"Style: K,{font},92,{col(st.get('kara_fill'), '#ffd84d')},{col(st.get('kara_rest'), '#ffffff')},&H00000000,&H64000000,"
               "1,0,0,0,100,100,0,0,1,5,2,5,0,0,0,1", "",
               "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
        keep = re.compile(r"[^\s\.,!?、。！？…~〜・\-—'\"“”‘’()（）「」『』\[\]]")
        shown_until = [0.0, 0.0]
        for i, l in enumerate(lines):
            start, end = l["start"] + sync, l["end"] + sync
            row = i % 2
            show = max(shown_until[row] + 0.15, start - 3.0, (lines[i - 1]["start"] + sync) if i else 0.0)
            hide = end + 0.6
            shown_until[row] = hide
            # each character fills over the time it's sung: {\k} for the wait before it, {\kf} for the fill
            parts, t = [], show
            kt = l.get("kt") or []
            for si, sg in enumerate(l.get("segs") or [{"t": l["text"]}]):
                times = list(kt[si]) if si < len(kt) else []
                for ch in sg.get("t", ""):
                    txt = ch.replace("{", "(").replace("}", ")").replace("\\", "/")
                    if keep.match(ch) and times:
                        a, b = times.pop(0)
                        a, b = a + sync, b + sync
                        if a > t:
                            parts.append(f"{{\\k{int(round((a - t) * 100))}}}")
                        parts.append(f"{{\\kf{max(1, int(round((b - max(a, t)) * 100)))}}}{txt}")
                        t = max(t, b)
                    else:
                        parts.append(txt)
            pos = r"{\an1\pos(150,840)}" if row == 0 else r"{\an3\pos(1770,990)}"
            out.append(f"Dialogue: 0,{ts(show)},{ts(hide)},K,,0,0,0,,{pos}{''.join(parts)}")
        return "\n".join(out) + "\n"

    def export_karaoke_video(self, id):
        """A karaoke video into the export folder (in the background): the song's video (or its cover), the music
        without the singer in its current key, and the lyrics filling as they're sung."""
        s = self.store.song(id)
        if not s or not self._karaoke_ready(id, s):
            raise UserError("Make the karaoke version first.")
        job = f"{id}|video"
        if job in self.kara:
            return True
        music, key = self._sung_music(id, s)
        out = self._export_name(s, "karaoke" + (f", key {'+' if key > 0 else ''}{key}" if key else ""), ".mp4")
        self.kara[job] = {"progress": 0}

        def work():
            tmp = Path(tempfile.mkdtemp(prefix="lyricards-kv-"))
            try:
                (tmp / "k.ass").write_text(self._ass(id, s), encoding="utf-8-sig")
                video = vid.VIDEOS / (s.get("video") or "")
                cover = COVERS / (s.get("thumb") or "")
                dur = float(s.get("duration") or 0) or 1.0
                fit = "scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2,setsar=1"
                if s.get("video") and video.is_file():
                    ins = ["-i", str(video), "-i", str(music)]
                    vf = f"[0:v]{fit},subtitles=k.ass[v]"
                elif s.get("thumb") and cover.is_file():
                    ins = ["-loop", "1", "-framerate", "25", "-i", str(cover), "-i", str(music)]
                    vf = f"[0:v]{fit},boxblur=20:2,eq=brightness=-0.18,subtitles=k.ass[v]"
                else:
                    ins = ["-f", "lavfi", "-i", "color=c=0x15161c:s=1920x1080:r=25", "-i", str(music)]
                    vf = "[0:v]subtitles=k.ass[v]"
                args = [media.tool("ffmpeg"), "-v", "error", "-nostdin", "-y", *ins, "-filter_complex", vf,
                        "-map", "[v]", "-map", "1:a:0", "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p",
                        "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", "-progress", "pipe:1", str(out)]
                p = subprocess.Popen(args, cwd=str(tmp), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                     env=env(), creationflags=NO_WINDOW, stdin=subprocess.DEVNULL)
                self.active[job] = p
                for line in p.stdout:
                    if line.startswith("out_time_ms="):
                        try:
                            frac = min(0.99, int(line.split("=")[1]) / 1e6 / dur)
                        except ValueError:
                            continue
                        if frac - self.kara.get(job, {}).get("progress", 0) >= 0.01:
                            self.kara[job] = {"progress": frac}
                            self.events.emit("kvid", id=id, progress=frac)
                err = p.stderr.read()
                code = p.wait()
                self.active.pop(job, None)
                if self.kara.get(job, {}).get("stopped"):
                    out.unlink(missing_ok=True)
                    self.events.emit("kvid", id=id, stopped=True)
                elif code != 0 or not out.exists():
                    print("karaoke video failed:", err[-500:])
                    out.unlink(missing_ok=True)
                    self.events.emit("kvid", id=id, error="Couldn't make the karaoke video.")
                else:
                    self.events.emit("kvid", id=id, done=True, path=str(out))
            except Exception as e:
                traceback.print_exc()
                self.events.emit("kvid", id=id, error=f"Couldn't make the karaoke video: {e}")
            finally:
                self.kara.pop(job, None)
                shutil.rmtree(tmp, ignore_errors=True)
        threading.Thread(target=work, daemon=True).start()
        return True

    def stop_karaoke_video(self, id):
        job = f"{id}|video"
        if job in self.kara:
            self.kara[job]["stopped"] = True
            p = self.active.get(job)
            if p:
                try:
                    p.kill()
                except Exception:
                    pass
        return True

    def export_take(self, name):
        """A copy of a take (or a Studio mix) into the export folder."""
        f = TAKES_DIR / f"{name}.m4a"
        if not re.fullmatch(r"[\w.\-]+", name or "") or not f.exists():
            raise UserError("Not a take.")
        try:
            m = json.loads((TAKES_DIR / f"{name}.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            m = {}
        s = self.store.song(m.get("song") or "") or {"id": name, "title": m.get("title") or name, "artist": m.get("artist")}
        when = time.strftime("%Y-%m-%d %H.%M", time.localtime(m.get("created") or f.stat().st_mtime))
        out = self._export_name(s, f"{'mix' if m.get('kind') == 'mix' else 'take'} {when}", ".m4a")
        shutil.copyfile(f, out)
        return {"path": str(out)}

    # ------------------------------------------------------------------ the app's own microphone (audio_engine)
    def _engine(self):
        if getattr(self, "_eng", None) is None:
            if self.settings.get("mic_asio") and os.name == "nt":
                os.environ["SD_ENABLE_ASIO"] = "1"  # read when the audio library loads: takes effect at the next start
            import audio_engine
            self._eng = audio_engine.Engine(lambda kind, **kw: self.events.emit(kind, **kw))
        return self._eng

    def mic_devices(self):
        try:
            return self._engine().devices()
        except Exception as e:
            return {"available": False, "error": str(e), "devices": []}

    def mic_start(self, device=None, channels=None, monitor=False, echo=0.3, vol=1.0):
        try:
            return self._engine().start(device, channels, monitor, echo, vol)
        except Exception as e:
            print("mic start:", e)
            raise UserError(f"Couldn't open the microphone: {e}")

    def mic_set(self, monitor=None, echo=None, vol=None):
        return self._engine().set(monitor, echo, vol)

    def mic_stop(self):
        if getattr(self, "_eng", None):
            self._eng.stop()
        return True

    def mic_record_start(self, id, start, out_latency=0.0):
        """Starts writing your voice (song time: start). out_latency: how late the window plays the music."""
        TAKES_DIR.mkdir(parents=True, exist_ok=True)
        path = TAKES_DIR / f"rec-{secrets.token_hex(4)}.wav"
        info = self._engine().record_start(path)
        self._rec = {"id": id, "start": float(start), "offset": float(info["in"] or 0) + float(out_latency or 0), "path": path}
        return True

    def mic_record_stop(self, save=True):
        """Stops writing; the take is then mixed and listed like the window's."""
        r, self._rec = getattr(self, "_rec", None), None
        got = self._engine().record_stop()
        if not r or not got:
            return None
        if not save or got["duration"] < 1.5:
            Path(got["path"]).unlink(missing_ok=True)
            return None
        try:
            return self.save_take(r["id"], start=r["start"], offset=r["offset"], duration=got["duration"], src_path=got["path"])
        finally:
            Path(got["path"]).unlink(missing_ok=True)

    # ------------------------------------------------------------------ takes (your singing, recorded)
    def save_take(self, id, token=None, start=0.0, offset=0.0, duration=0.0, src_path=None):
        """Your voice (recorded in the window from song time start) mixed with the music you sang over, in its key.
        offset: how late the voice reached the recording (sound out + microphone in), cut from its start."""
        up = self.uploads.pop(token, None) if token else None
        s = self.store.song(id)
        if not s or (not up and not src_path):
            raise UserError("The recording didn't arrive.")
        src = Path(src_path) if src_path else Path(up["path"])
        key = int(s.get("kara_key") or 0) if self._karaoke_ready(id, s) else 0
        if self._karaoke_ready(id, s):
            music = KARAOKE_DIR / (f"{id}{self._key_tag(key)}.m4a" if key and self._key_ready(id, key) else f"{id}.m4a")
        else:
            music = AUDIO / s["audio"]
        TAKES_DIR.mkdir(parents=True, exist_ok=True)
        name = f"{id}-{time.strftime('%Y%m%d-%H%M%S')}"
        out, voice = TAKES_DIR / f"{name}.m4a", TAKES_DIR / f"{name}.voice{src.suffix or '.webm'}"
        if src.suffix.lower() == ".wav":  # the app's own recording: kept as .m4a, much smaller
            voice = TAKES_DIR / f"{name}.voice.m4a"
            code, _, err = media.run([media.tool("ffmpeg"), "-v", "error", "-nostdin", "-y", "-i", str(src), "-c:a", "aac",
                                      "-b:a", "192k", str(voice)], timeout=600)
            if code != 0:
                print("take voice:", err[-200:])
                voice = TAKES_DIR / f"{name}.voice.wav"
                shutil.copyfile(src, voice)
        else:
            shutil.copyfile(src, voice)
        src.unlink(missing_ok=True)
        start, offset = max(0.0, float(start or 0)), max(0.0, min(1.0, float(offset or 0)))
        graph = (f"[0:a]aformat=channel_layouts=stereo,volume=0.85[m];[1:a]atrim=start={offset:.3f},asetpts=PTS-STARTPTS,"
                 "aformat=channel_layouts=mono,aformat=channel_layouts=stereo,volume=1.6[v];"
                 "[m][v]amix=inputs=2:duration=shortest:normalize=0,alimiter=limit=0.95[out]")
        code, _, err = media.run([media.tool("ffmpeg"), "-v", "error", "-nostdin", "-y", "-ss", f"{start:.3f}", "-i", str(music),
                                  "-i", str(voice), "-filter_complex", graph, "-map", "[out]", "-c:a", "aac", "-b:a", "192k",
                                  str(out)], timeout=600)
        if code != 0 or not out.exists():
            print("take failed:", err[-300:])
            raise UserError("Couldn't save the take.")
        dur = max(0.0, float(duration or 0) - offset)
        meta = {"name": name, "song": id, "title": s.get("title"), "artist": s.get("artist"), "start": start, "offset": round(offset, 4),
                "duration": round(dur, 2), "key": key, "created": time.time(), "voice": voice.name}
        meta["bleed"] = self._bleed(voice, music, start)
        (TAKES_DIR / f"{name}.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
        return self._take_out(meta)

    def _bleed(self, voice, music, start):
        """How much the microphone recorded the music as well (0 to 1): the voice compared with the music it was sung over."""
        try:
            import numpy as np

            def pcm(f, ss=0.0, t=None):
                p = subprocess.run([media.tool("ffmpeg"), "-v", "error", "-nostdin", "-ss", f"{ss:.3f}", "-i", str(f),
                                    *(["-t", f"{t:.3f}"] if t else []), "-ac", "1", "-ar", "8000", "-f", "f32le", "-"],
                                   capture_output=True, timeout=120, creationflags=NO_WINDOW, stdin=subprocess.DEVNULL)
                return np.frombuffer(p.stdout, np.float32)
            v = pcm(voice, 0, 30)
            m = pcm(music, max(0.0, start - 0.5), 31.5)
            n = min(len(v), len(m) - 8000)
            if n < 8000 * 3:
                return None
            v = v[:n] - v[:n].mean()
            best = 0.0
            for lag in range(0, 8000, 16):  # the music can reach the microphone up to a second later
                w = m[lag:lag + n]
                c = float(np.dot(v, w) / (np.sqrt(np.dot(v, v) * np.dot(w, w)) + 1e-9))
                best = max(best, c)
            return round(best, 3)
        except Exception as e:
            print("bleed check:", e)
            return None

    def _take_out(self, m):
        return {**m, "url": f"/media/takes/{m['name']}.m4a", "path": str(TAKES_DIR / f"{m['name']}.m4a")}

    def takes(self, id=None):
        """Your takes, newest first: all of them, or one song's."""
        out = []
        for f in TAKES_DIR.glob("*.json") if TAKES_DIR.exists() else []:
            if f.name.endswith((".studio.json", ".pitch.json")):
                continue
            try:
                m = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if m.get("name") and (not id or m.get("song") == id) and (TAKES_DIR / f"{m['name']}.m4a").exists():
                out.append(self._take_out(m))
        return sorted(out, key=lambda m: -m.get("created", 0))

    def delete_take(self, name):
        if not re.fullmatch(r"[\w.\-]+", name or "") or name.endswith(".studio"):
            raise UserError("Not a take.")
        for f in TAKES_DIR.glob(f"{name}.*"):
            f.unlink(missing_ok=True)
        return True

    # ------------------------------------------------------------------ studio: takes as layers over the music
    def _studio_music(self, id, s, key):
        if self._karaoke_ready(id, s):
            return KARAOKE_DIR / (f"{id}{self._key_tag(key)}.m4a" if key and self._key_ready(id, key) else f"{id}.m4a")
        return AUDIO / s["audio"]

    def _layer_from_take(self, t, n):
        return {"id": secrets.token_hex(4), "take": t["name"], "voice": t["voice"], "name": n,
                "at": t.get("start", 0), "trim_start": min(1.0, float(t.get("offset", 0) or 0)), "trim_end": None,
                "vol": 1.0, "pan": 0.0, "mute": False, "solo": False}

    def studio(self, id):
        """The song's studio project (made from its latest take the first time), with what's needed to play it."""
        s = self.store.song(id)
        if not s or not s.get("audio"):
            raise UserError("This song has no sound yet.")
        f = TAKES_DIR / f"{id}.studio.json"
        takes = [t for t in self.takes(id) if t.get("kind") != "mix"]
        try:
            proj = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            key = takes[0]["key"] if takes else int(s.get("kara_key") or 0)
            proj = {"key": key, "music": {"vol": 0.85, "mute": False, "solo": False},
                    "layers": [self._layer_from_take(takes[0], "Main vocal")] if takes else []}
        have = {t["name"]: t for t in takes}
        proj["layers"] = [l for l in proj.get("layers", []) if l.get("take") in have]  # takes deleted since
        proj.setdefault("singer", {"vol": 1.0, "pan": 0.0, "mute": True, "solo": False})
        proj.setdefault("master", {"vol": 1.0, "limiter": True})
        key = int(proj.get("key") or 0)
        music = self._studio_music(id, s, key)
        rel = f"/media/karaoke/{music.name}" if music.parent == KARAOKE_DIR else f"/media/audio/{urllib.parse.quote(music.name)}"
        singer = self._studio_singer(id, s, key)
        return {"project": proj, "takes": takes, "music_url": rel, "duration": s.get("duration"),
                "singer_url": f"/media/karaoke/{singer.name}" if singer else None}

    def _studio_singer(self, id, s, key):
        """The singer's own voice, taken out of the song (in the project's key when it was made in it)."""
        if not self._karaoke_ready(id, s):
            return None
        f = KARAOKE_DIR / (f"{id}{self._key_tag(key)}.voice.m4a" if key and self._key_ready(id, key) else f"{id}.voice.m4a")
        return f if f.exists() else None

    def import_take(self, id, token, start=0.0, name=""):
        """An audio file brought into the Studio (an instrument, a backing vocal…): kept with the takes, in stereo."""
        up = self.uploads.pop(token, None)
        s = self.store.song(id)
        if not s or not up:
            raise UserError("The file didn't arrive.")
        src = Path(up["path"])
        TAKES_DIR.mkdir(parents=True, exist_ok=True)
        tname = f"{id}-{time.strftime('%Y%m%d-%H%M%S')}-in"
        out = TAKES_DIR / f"{tname}.m4a"
        code, _, err = media.run([media.tool("ffmpeg"), "-v", "error", "-nostdin", "-y", "-i", str(src), "-vn", "-ac", "2", "-c:a", "aac",
                                  "-b:a", "256k", str(out)], timeout=900)
        src.unlink(missing_ok=True)
        if code != 0 or not out.exists():
            print("import failed:", err[-300:])
            raise UserError("Couldn't read that file as audio.")
        p = subprocess.run([media.tool("ffmpeg"), "-v", "error", "-nostdin", "-i", str(out), "-ac", "1", "-ar", "1000", "-f", "u8", "-"],
                           capture_output=True, timeout=300, creationflags=NO_WINDOW, stdin=subprocess.DEVNULL)
        meta = {"name": tname, "song": id, "title": s.get("title"), "artist": s.get("artist"), "start": max(0.0, float(start or 0)),
                "offset": 0, "duration": round(len(p.stdout) / 1000, 2), "key": 0, "created": time.time(), "voice": out.name,
                "kind": "import", "label": str(name or up.get("name") or "")[:80]}
        (TAKES_DIR / f"{tname}.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
        return self._take_out(meta)

    def studio_projects(self):
        """Songs that have a Studio project: [{id, layers, updated}], the latest first."""
        out = []
        for f in TAKES_DIR.glob("*.studio.json") if TAKES_DIR.exists() else []:
            try:
                proj = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            out.append({"id": f.name[:-len(".studio.json")], "layers": len(proj.get("layers") or []), "updated": f.stat().st_mtime})
        return sorted(out, key=lambda x: -x["updated"])

    def studio_save(self, id, project):
        TAKES_DIR.mkdir(parents=True, exist_ok=True)
        tmp = TAKES_DIR / f"{id}.studio.tmp"
        tmp.write_text(json.dumps(project, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, TAKES_DIR / f"{id}.studio.json")
        return True

    def studio_layer(self, id, take, name="Layer"):
        """A take as a new layer, where it was sung."""
        t = next((x for x in self.takes(id) if x["name"] == take), None)
        if not t:
            raise UserError("Not a take.")
        return self._layer_from_take(t, name)

    def studio_export(self, id, project):
        """The mix as one file: the music and every layer heard, with their volume, pan, place and trim."""
        s = self.store.song(id)
        if not s:
            raise UserError("This song is no longer in the library.")
        self.studio_save(id, project)
        music_p, singer_p, master = project.get("music") or {}, project.get("singer") or {"mute": True}, project.get("master") or {}
        layers = [l for l in project.get("layers", []) if (TAKES_DIR / l.get("voice", "")).is_file()]
        singer_f = self._studio_singer(id, s, int(project.get("key") or 0))
        solo = any(l.get("solo") for l in layers) or music_p.get("solo") or (singer_f and singer_p.get("solo"))
        heard = lambda x: not x.get("mute") and (not solo or x.get("solo"))
        ins, parts = [], []
        if heard(music_p):
            ins += ["-i", str(self._studio_music(id, s, int(project.get("key") or 0)))]
            parts.append(f"[0:a]aformat=channel_layouts=stereo,volume={float(music_p.get('vol', 0.85)):.3f}[a0]")
        if singer_f and heard(singer_p):
            i = len(ins) // 2
            ins += ["-i", str(singer_f)]
            pan = max(-1.0, min(1.0, float(singer_p.get("pan") or 0)))
            fx = studio_fx(singer_p, float(project.get("bpm") or 0), 1e9)
            parts.append(f"[{i}:a]aformat=channel_layouts=stereo,volume={float(singer_p.get('vol', 1)):.3f}{fx},"
                         f"pan=stereo|c0={min(1.0, 1 - pan):.3f}*c0|c1={min(1.0, 1 + pan):.3f}*c1[a{i}]")
        for l in layers:
            if not heard(l):
                continue
            i = len(ins) // 2
            ins += ["-i", str(TAKES_DIR / l["voice"])]
            ts = max(0.0, float(l.get("trim_start") or 0))
            te = l.get("trim_end")
            trim = f"atrim=start={ts:.3f}" + (f":end={float(te):.3f}" if te else "")
            pan = max(-1.0, min(1.0, float(l.get("pan") or 0)))
            lg, rg = min(1.0, 1 - pan), min(1.0, 1 + pan)
            ms = int(max(0.0, float(l.get("at") or 0)) * 1000)
            length = (float(te) if te else 1e9) - ts
            fx = studio_fx(l, float(project.get("bpm") or 0), length)
            if l.get("stereo"):  # an imported file: kept in stereo, at its own level
                parts.append(f"[{i}:a]{trim},asetpts=PTS-STARTPTS,aformat=channel_layouts=stereo,volume={float(l.get('vol', 1)):.3f}{fx},"
                             f"pan=stereo|c0={lg:.3f}*c0|c1={rg:.3f}*c1,adelay={ms}|{ms}[a{i}]")
            else:
                parts.append(f"[{i}:a]{trim},asetpts=PTS-STARTPTS,aformat=channel_layouts=mono,volume={float(l.get('vol', 1)) * 1.6:.3f}{fx},"
                             f"pan=stereo|c0={lg:.3f}*c0|c1={rg:.3f}*c0,adelay={ms}|{ms}[a{i}]")
        if not parts:
            raise UserError("Nothing to hear: every track is muted.")
        n = len(parts)
        labels = [p[p.rindex("["):] for p in parts]
        mvol = max(0.0, min(2.0, float(master.get("vol", 1) or 0)))
        tail = f"volume={mvol:.3f}" + (",alimiter=limit=0.95" if master.get("limiter", True) else "")
        graph = ";".join(parts) + ";" + "".join(labels) + f"amix=inputs={n}:duration=longest:normalize=0,{tail}[out]"
        TAKES_DIR.mkdir(parents=True, exist_ok=True)
        name = f"{id}-mix-{time.strftime('%Y%m%d-%H%M%S')}"
        out = TAKES_DIR / f"{name}.m4a"
        code, _, err = media.run([media.tool("ffmpeg"), "-v", "error", "-nostdin", "-y", *ins, "-filter_complex", graph,
                                  "-map", "[out]", "-c:a", "aac", "-b:a", "256k", str(out)], timeout=900)
        if code != 0 or not out.exists():
            print("studio export failed:", err[-400:])
            raise UserError("Couldn't make the mix.")
        meta = {"name": name, "song": id, "title": s.get("title"), "artist": s.get("artist"), "start": 0, "kind": "mix",
                "duration": float(s.get("duration") or 0), "key": int(project.get("key") or 0), "created": time.time()}
        (TAKES_DIR / f"{name}.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
        return {"path": str(out), "url": f"/media/takes/{out.name}"}

    # ------------------------------------------------------------------ pitch: how well you sing the melody
    def pitch(self, id):
        """The singer's melody (from the separated voice), one MIDI note per 20 ms (x10, 0 = none). Made once."""
        voice = KARAOKE_DIR / f"{id}.voice.m4a"
        if not voice.exists():
            return None
        cache = KARAOKE_DIR / f"{id}.pitch.json"
        if cache.exists() and cache.stat().st_mtime >= voice.stat().st_mtime:
            try:
                return json.loads(cache.read_text(encoding="utf-8"))
            except ValueError:
                pass
        import numpy as np
        import pitch as P
        p = subprocess.run([media.tool("ffmpeg"), "-v", "error", "-nostdin", "-i", str(voice), "-ac", "1", "-ar", str(P.SR),
                            "-f", "f32le", "-"], capture_output=True, timeout=600, creationflags=NO_WINDOW, stdin=subprocess.DEVNULL)
        m = P.track(np.frombuffer(p.stdout, np.float32))
        out = {"hop": P.HOP / P.SR, "frames": [int(round(v * 10)) for v in m]}
        cache.write_text(json.dumps(out, separators=(",", ":")), encoding="utf-8")
        return out

    def _melody_notes(self, id):
        """The sung notes (from the cached pitch of the separated voice; none if it isn't worked out yet), kept in
        memory while the pitch file stays the same."""
        f = KARAOKE_DIR / f"{id}.pitch.json"
        if not f.exists():
            return []
        cache = getattr(self, "_mel_cache", None) or {}
        self._mel_cache = cache
        m = f.stat().st_mtime
        if cache.get(id, (None,))[0] != m:
            try:
                import analysis as A
                pt = json.loads(f.read_text(encoding="utf-8"))
                cache[id] = (m, A.notes(pt["frames"], pt["hop"]))
            except (OSError, ValueError, KeyError):
                return []
        return cache[id][1]

    def redetect_melody(self, id):
        """The melody heard again in the separated voice (the cache dropped, the hand-made changes too), and the key
        worked out again from it."""
        (KARAOKE_DIR / f"{id}.pitch.json").unlink(missing_ok=True)
        (KARAOKE_DIR / f"{id}.notes.json").unlink(missing_ok=True)
        pt = self.pitch(id)
        if not pt:
            raise UserError("The melody shows once the song has a karaoke version.")
        import analysis as A
        key = A.key(pt["frames"])[0]
        if key:
            self.store.save_song(id, song_key=key)
        out = self.notes_of(id)
        out["key"] = key
        return out

    # ------------------------------------------------------------------ studio: grid, sections, outro, lyric timing
    def analyze_song(self, id, force=False):
        """The song's tempo, first beat and key (worked out once; the person can change them in the Studio)."""
        s = self.store.song(id)
        if not s or not s.get("audio"):
            raise UserError("This song has no sound yet.")
        if s.get("bpm") and not force:
            return {"bpm": s["bpm"], "beat0": s.get("beat0") or 0, "key": s.get("song_key"), "tempos": json.loads(s.get("tempos") or "[]")}
        import numpy as np
        import analysis as A
        src = self._studio_music(id, s, 0)
        p = subprocess.run([media.tool("ffmpeg"), "-v", "error", "-nostdin", "-i", str(src), "-ac", "1", "-ar", str(A.SR),
                            "-t", "240", "-f", "f32le", "-"], capture_output=True, timeout=600, creationflags=NO_WINDOW,
                           stdin=subprocess.DEVNULL)
        x = np.frombuffer(p.stdout, np.float32)
        bpm, beat0 = A.tempo(x)
        tempos = []
        if bpm:
            bpm, beat0, tempos = A.tempo_map(x, bpm, beat0 or 0)
        key = None
        pt = self.pitch(id)
        if pt:
            key = A.key(pt["frames"])[0]
        self.store.save_song(id, bpm=bpm or 0, beat0=beat0 or 0, song_key=key, tempos=json.dumps(tempos))
        return {"bpm": bpm or 0, "beat0": beat0 or 0, "key": key, "tempos": tempos}

    def _analyze_quietly(self, id):
        """Tempo, beats and key worked out as soon as the karaoke version exists, so the Studio's grid is ready."""
        try:
            self.analyze_song(id)
        except Exception:
            traceback.print_exc()

    def song_meta(self, id, values):
        """The Studio's notes on a song: tempo, first beat (bar 1), key, outro (seconds, or None), sections [{t, name}],
        meter ("4/4"), grid division ("1/16", "1/8T"…), swing (0-1), tempo changes [{t, bpm}], melody tidying {…}."""
        s = self.store.song(id)
        if not s:
            raise UserError("This song is no longer in the library.")
        out = {}
        for k in ("bpm", "beat0", "outro"):
            if k in values:
                out[k] = None if values[k] is None else round(float(values[k]), 3)
        if "key" in values:
            out["song_key"] = values["key"] or None
        if "meter" in values:
            out["meter"] = str(values["meter"] or "4/4")[:6]
        if "division" in values:
            out["grid_div"] = str(values["division"] or "1/16")[:6]
        if "swing" in values:
            out["swing"] = max(0.0, min(1.0, float(values["swing"] or 0)))
        if "tempos" in values:
            out["tempos"] = json.dumps(sorted(({"t": round(float(x["t"]), 3), "bpm": round(max(20.0, min(300.0, float(x["bpm"]))), 2)}
                                               for x in values["tempos"] or []), key=lambda x: x["t"]))
        if "tidy" in values:
            out["tidy"] = json.dumps(values["tidy"] or {})
        if "sections" in values:
            secs = sorted(({"t": round(float(x["t"]), 2), "name": str(x.get("name") or "")[:40]} for x in values["sections"] or []),
                          key=lambda x: x["t"])
            out["sections"] = json.dumps(secs, ensure_ascii=False)
        if out:
            self.store.save_song(id, **out)
        return True

    def set_line_times(self, id, changes):
        """Lines moved or stretched in the Studio: [{idx, start, end}]. The karaoke fill follows (it's worked out
        from the line's time and what was heard in it)."""
        lines = self.store.lines(id)
        by = {l["idx"]: l for l in lines}
        hand = self.store.word_times(id)
        for c in changes or []:
            l = by.get(int(c["idx"]))
            if l is None:
                continue
            st, en = max(0.0, float(c["start"])), float(c["end"])
            if en - st < 0.2:
                en = st + 0.2
            self.store.x("UPDATE lines SET start = ?, end = ? WHERE song_id = ? AND idx = ?", (round(st, 2), round(en, 2), id, l["idx"]))
            if l["idx"] in hand and l.get("start") is not None:  # words timed by hand move with their line
                text, words = hand[l["idx"]]
                if abs((en - st) - ((l.get("end") or 0) - l["start"])) < 0.02:
                    d = st - l["start"]
                    self.store.set_word_times(id, l["idx"], text, [[round(w[0] + d, 3), round(w[1] + d, 3)] if w else w for w in words])
                else:
                    self.store.set_word_times(id, l["idx"], text, None)
            self._shift_alignment(id, l, st, en)
        self.events.emit("timing", id=id)
        return True

    def _shift_alignment(self, sid, l, st, en):
        """A line moved by hand: its precise timing moves with it (or, stretched, is dropped for the worked-out fill)."""
        f = KARAOKE_DIR / f"{sid}.align.json"
        if not f.exists() or l.get("start") is None:
            return
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        g = data.get("lines", {}).get(str(l["idx"]))
        if not g:
            return
        if abs((en - st) - ((l.get("end") or 0) - l["start"])) < 0.02:
            d = st - l["start"]
            g["t"] = [[round(x[0] + d, 3), round(x[1] + d, 3)] if x else x for x in g["t"]]
        else:
            data["lines"].pop(str(l["idx"]), None)
        f.write_text(json.dumps(data), encoding="utf-8")

    def set_word_times(self, id, idx, words=None):
        """A line's words timed by hand in the Studio: [[start, end]] per word (seg), or None to go back to the
        worked-out timing. Returns the line's karaoke fill as it now is."""
        l = next((x for x in self.store.lines(id) if x["idx"] == int(idx)), None)
        if not l:
            raise UserError("This line is no longer there.")
        if words is not None:
            words = [[round(max(0.0, float(w[0])), 3), round(max(float(w[0]), float(w[1])), 3)] if w else None for w in words]
        self.store.set_word_times(id, l["idx"], l["text"], words)
        self.events.emit("timing", id=id)
        return True

    def notes_of(self, id):
        """The singer's melody as notes [[start, end, midi]] for the Studio's note lane: the one fixed by hand in
        the Studio if there is one ({"edited": true}), else the one worked out from the separated voice (always
        given as "detected": the Studio tidies it to the song's grid)."""
        import analysis as A
        pt = self.pitch(id)
        detected = A.notes(pt["frames"], pt["hop"]) if pt else []
        f = KARAOKE_DIR / f"{id}.notes.json"
        if f.exists():
            try:
                return {"notes": json.loads(f.read_text(encoding="utf-8")), "edited": True, "detected": detected}
            except ValueError:
                pass
        return {"notes": detected, "edited": False, "detected": detected}

    def notes_save(self, id, notes=None):
        """The melody fixed by hand ([[start, end, midi]]), or None to go back to the detected one."""
        f = KARAOKE_DIR / f"{id}.notes.json"
        if notes is None:
            f.unlink(missing_ok=True)
            return self.notes_of(id)
        clean = sorted([[round(max(0.0, float(a)), 3), round(max(float(a) + 0.03, float(b)), 3), int(round(float(m)))]
                        for a, b, m in notes if 20 <= float(m) <= 108], key=lambda n: n[0])
        KARAOKE_DIR.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(clean), encoding="utf-8")
        return {"notes": clean, "edited": True}

    def take_pitch(self, id, take):
        """A take's (or layer's) sung pitch, MIDI x10 per 20 ms, dated from the take's own start. Made once."""
        t = next((x for x in self.takes(id) if x["name"] == take), None)
        if not t:
            raise UserError("Not a take.")
        voice = TAKES_DIR / t["voice"]
        cache = voice.with_suffix(".pitch.json")
        if cache.exists() and cache.stat().st_mtime >= voice.stat().st_mtime:
            try:
                return json.loads(cache.read_text(encoding="utf-8"))
            except ValueError:
                pass
        import numpy as np
        import pitch as P
        p = subprocess.run([media.tool("ffmpeg"), "-v", "error", "-nostdin", "-i", str(voice), "-ac", "1", "-ar", str(P.SR),
                            "-f", "f32le", "-"], capture_output=True, timeout=600, creationflags=NO_WINDOW, stdin=subprocess.DEVNULL)
        m = P.track(np.frombuffer(p.stdout, np.float32))
        out = {"hop": P.HOP / P.SR, "frames": [int(round(v * 10)) for v in m]}
        cache.write_text(json.dumps(out, separators=(",", ":")), encoding="utf-8")
        return out

    def song_sung(self, id):
        """A song sung (at least half a minute of it): for "Recently sung" and "Most sung"."""
        s = self.store.song(id)
        if s:
            self.store.save_song(id, sung_count=int(s.get("sung_count") or 0) + 1, sung_at=time.time())
        return True

    def stop_karaoke(self, id):
        if id in self.kara:
            self.kara[id]["stopped"] = True
            p = self.active.get(f"{id}|sep")
            if p:
                try:
                    p.kill()
                except Exception:
                    pass
        return True

    def _clean_vocals(self, sid, s, quiet=False):
        """The song's voice alone (16 kHz FLAC), when "Clean vocals" is on and its model is downloaded.
        Kept with the song so transcribing again doesn't separate again. None: use the full song."""
        if not self.settings.get("clean_vocals") or not VOCAL_MODEL.exists():
            return None
        src = AUDIO / s["audio"]
        dst = VOCALS_DIR / f"{sid}.flac"
        if dst.exists() and dst.stat().st_mtime >= src.stat().st_mtime:
            return dst
        try:
            # the music without the voice comes out of the same run: the karaoke version is then ready too
            self._separate(sid, s, None if quiet else lambda f, eta, text: self.progress(sid, text, 0.2 + 0.25 * f, eta))
            if sid in self.stopped:
                raise UserError("Stopped.")
            return dst if dst.exists() else None
        except UserError:
            raise
        except Exception:
            if sid in self.stopped:
                raise UserError("Stopped.")
            traceback.print_exc()
            return None

    def _run_whisper(self, sid, s, model, quiet=False, voice=None):
        voice = voice or self._clean_vocals(sid, s, quiet)
        lo, span = (0.45, 0.5) if voice else (0.2, 0.75)
        out = Path(tempfile.gettempdir()) / f"lyricards-{sid}.json"
        device = {"on": "cuda", "off": "cpu"}.get(self.settings.get("gpu"), "auto")
        e = env()
        e["LYRICARDS_THREADS"] = str(max(1, (os.cpu_count() or 4) // self._limit()))
        PARTIAL.mkdir(parents=True, exist_ok=True)
        partial = PARTIAL / f"{sid}.json"
        args = [python(), str(APP / "transcribe.py"), str(voice or AUDIO / s["audio"]), s.get("lang") or "auto", model, device, str(out),
                str(os.getpid()), str(partial)]
        p = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                             errors="replace", env=e, creationflags=NO_WINDOW, stdin=subprocess.DEVNULL)
        self.active[sid] = p
        tail = []
        for line in p.stdout:
            line = line.rstrip()
            if line.startswith("@@ "):
                if quiet:
                    continue
                _, frac, eta, text = line.split(" ", 3)
                self.progress(sid, text, lo + span * float(frac), float(eta))
            elif line:
                tail.append(line)
        code = p.wait()
        self.active.pop(sid, None)
        if code != 0 or not out.exists():
            err = next((l[3:] for l in reversed(tail) if l.startswith("!! ")), tail[-1] if tail else "unknown error")
            raise UserError(f"Couldn't write down the lyrics: {err}")
        result = json.loads(out.read_text(encoding="utf-8"))
        out.unlink(missing_ok=True)
        partial.unlink(missing_ok=True)
        return result

    def analyze(self, sid):
        s = self.store.song(sid)
        if s.get("lang") not in languages.LANGUAGES:
            text = " ".join(l["text"] for l in self.store.lines(sid))
            guess = languages.detect(text)
            if not guess:
                return
            self.store.save_song(sid, lang=guess)
            s["lang"] = guess
        L = self.lang(s["lang"])
        lines = self.store.lines(sid)
        for l in lines:
            l["segs"] = L.analyze(l["text"])
        self.store.save_lines(sid, lines)

    def cancel(self, id):
        """Stop button: ends a running job at once, or takes a waiting song out of the queue."""
        self.stopped.add(id)
        threading.Timer(2, lambda: (PARTIAL / f"{id}.json").unlink(missing_ok=True)).start()  # Stop means start over
        with self.tcond:
            self.tq = [x for x in self.tq if x[0] != id]
            self._announce_queue()
        p = self.active.get(id)
        if p:
            try:
                p.kill()
            except Exception:
                pass
        self.live.pop(id, None)
        if self.store.song(id):
            self.store.save_song(id, status="stopped", step="", error="Stopped. Use Try again to start over.")
        self.events.emit("song", id=id, status="stopped")
        self.events.emit("songs")
        return True

    def shutdown(self):
        self.closing = True
        self.engine.stop()
        for p in list(self.active.values()):
            try:
                p.kill()
            except Exception:
                pass

    # ------------------------------------------------------------------ other lyrics sources
    def _lrclib_names(self, s):
        """LRCLIB, with the song's native-script names first when it has them, then its names in the alphabet."""
        tries = [(s.get("title_native"), s.get("artist_native") or s.get("artist")), (s["title"], s.get("artist"))]
        found = []
        for title, artist in dict.fromkeys((t.strip(), (a or "").strip()) for t, a in tries if t and t.strip()):
            found = lyr.lrclib_search(title, artist, s.get("duration"))
            if found:
                break
        return found

    def lrclib(self, id):
        s = self.store.song(id)
        try:
            return self._lrclib_names(s)
        except Exception as e:
            raise UserError(f"Couldn't search LRCLIB ({e}).")

    def search_lrclib(self, title, artist="", duration=None):
        try:
            return lyr.lrclib_search(title, artist, duration)
        except Exception as e:
            raise UserError(f"Couldn't search LRCLIB ({e}).")

    def page_lyrics(self, id, url):
        s = self.store.song(id)
        L = self.lang(s["lang"]) if s.get("lang") in languages.LANGUAGES else None
        script = L.script if L else re.compile(r"[\uac00-\ud7a3\u3040-\u30ff\u4e00-\u9fff]")
        try:
            text = lyr.from_page(url, script)
        except Exception as e:
            text = ""
            err = str(e)
        else:
            err = ""
        if not text and self.hooks.get("render_page"):
            text = self.hooks["render_page"](url, script.pattern) or ""
            text = "\n".join(lyr.clean_lines(text))
        if not text:
            raise UserError("Couldn't find lyrics on that page" + (f" ({err})" if err else "") +
                            ". Copy them from the page and paste them instead.")
        return {"text": text}

    # ------------------------------------------------------------------ lyrics sites
    def lyric_sites(self):
        mine = self.settings.get("lyric_sites")
        return mine if isinstance(mine, list) else [dict(x) for x in lyr.DEFAULT_SITES]

    def save_lyric_sites(self, sites):
        clean = []
        for x in sites or []:
            if not x.get("search") or "{" not in x["search"] or not re.match(r"^https?://", x["search"]):
                raise UserError(f"The search address for {x.get('name') or 'a site'} needs {{q}} where the song name goes.")
            clean.append({"name": (x.get("name") or urllib.parse.urlparse(x["search"]).hostname or "Site")[:40],
                          "langs": [l for l in x.get("langs") or [] if l in languages.LANGUAGES] or list(languages.LANGUAGES),
                          "search": x["search"], "on": bool(x.get("on", True))})
        self.settings.update({"lyric_sites": clean})
        return clean

    def site_template(self, url, words):
        t = lyr.template_from_example((url or "").strip(), (words or "").strip())
        if not t:
            raise UserError("Couldn't find the words you searched in that address. Search the site for a song, copy the "
                            "address of the results page, and type exactly the words you searched.")
        return {"search": t, "name": (urllib.parse.urlparse(t).hostname or "").removeprefix("www.")}

    def _get_html(self, url):
        try:
            return lyr.fetch_page(url)
        except Exception as e:
            render = self.hooks.get("render_html")
            if render:
                html_ = render(url)
                if html_:
                    return html_
            raise e

    def site_lyrics(self, id, title=None, artist=None, only=None):
        """Searches the switched-on lyrics sites for the song's language; returns what each one found."""
        s = self.store.song(id)
        title = (title if title is not None else s.get("title") or "").strip()
        artist = (artist if artist is not None else s.get("artist") or "").strip()
        lang = s.get("lang")
        L = self.lang(lang) if lang in languages.LANGUAGES else None
        script = L.script if L else re.compile(r"[\uac00-\ud7a3\u3040-\u30ff\u4e00-\u9fff]")
        sites = [x for x in self.lyric_sites() if x.get("on") and (not L or lang in x["langs"]) and (not only or x["name"] == only)]
        if not sites:
            raise UserError("No lyrics sites are switched on for this language. Add one in Settings → Lyrics sites.")

        def one(site):
            try:
                url = lyr.site_url(site["search"], title, artist)
                links = lyr.site_links(self._get_html(url), url, title, artist)
                if not links and artist and "{q}" in site["search"]:
                    url = lyr.site_url(site["search"], title, "")
                    links = lyr.site_links(self._get_html(url), url, title, artist)
                if not links:
                    return {"site": site["name"], "error": "No match for this song."}
                for score, link, label in links[:2]:
                    text = lyr.site_text(self._get_html(link), script)
                    if len(text) > 30:
                        return {"site": site["name"], "url": link, "found": label, "text": text, "lines": text.count("\n") + 1}
                return {"site": site["name"], "error": "Found the song, but couldn't read its lyrics.", "url": links[0][1]}
            except Exception as e:
                code = getattr(e, "code", None)
                why = "The site turned the visit away." if code in (403, 429, 503) else f"Couldn't reach the site ({e})."
                return {"site": site["name"], "error": why}

        with ThreadPoolExecutor(4) as ex:
            return list(ex.map(one, sites))

    def use_lyrics(self, id, text, source="Pasted", page="", retime=False):
        t0 = time.time()
        try:
            return self._use_lyrics(id, text, source, page, retime)
        finally:
            print(f"use_lyrics {id}: {time.time() - t0:.2f}s")  # in the log, to see where saving an edit spends its time

    def _use_lyrics(self, id, text, source, page, retime=False):
        lines = lyr.plain_to_lines(text)
        if not lines:
            raise UserError("There are no lyrics in that text.")
        timed = all(l["start"] is not None for l in lines)
        words = self.store.transcript(id)
        if timed and retime and words:
            # times read off the video say when a line is on screen; the singing inside that window is more exact
            sung = lyr.align([{**l, "start": None, "end": None} for l in lines], words, fill=False)
            n = 0
            for l, a in zip(lines, sung):
                if a["start"] is not None and l["start"] - 1.5 <= a["start"] <= max(l["end"] or 0, l["start"] + 8) + 0.5:
                    l["start"], l["end"] = a["start"], a["end"]
                    n += 1
            if n:
                source += " (timed from the singing)"
        elif not timed and words:
            lines = lyr.align(lines, words)
            source += " (timed from the transcription)"
        elif not timed:
            s = self.store.song(id)
            lyr.fill_gaps(lines, s.get("duration"))
            source += " (no timing)"
        self.store.save_lines(id, lines)
        self.store.save_song(id, lyrics_source=source, lyrics_page=page, status="ready", error="", step="")
        s = self.store.song(id)
        if s.get("lang") not in languages.LANGUAGES:
            guess = languages.detect(text)
            if guess:
                self.store.save_song(id, lang=guess)
        self.analyze(id)
        self.events.emit("songs")
        return self.song(id)

    def edit_line(self, id, idx, text):
        s = self.store.song(id)
        line = self.store.one("SELECT * FROM lines WHERE song_id = ? AND idx = ?", (id, idx))
        segs = self.lang(s["lang"]).analyze(text)
        self.store.x("UPDATE lines SET text = ?, segs = ? WHERE song_id = ? AND idx = ?",
                     (text, json.dumps(segs, ensure_ascii=False), id, idx))
        return {"idx": idx, "text": text, "segs": segs, "start": line["start"], "end": line["end"]}

    def export_srt(self, id):
        """The clip's lines as an .srt subtitle file (in the export folder)."""
        s = self.store.song(id)
        lines = [l for l in self.store.lines(id) if l["start"] is not None]
        if not lines:
            raise UserError("There are no timed lines to save.")

        def ts(t):
            ms = int(round((t or 0) * 1000))
            return f"{ms // 3600000:02d}:{ms % 3600000 // 60000:02d}:{ms % 60000 // 1000:02d},{ms % 1000:03d}"
        body = "\n".join(f"{i}\n{ts(l['start'])} --> {ts(l['end'])}\n{l['text']}\n" for i, l in enumerate(lines, 1))
        folder = Path(self.settings.get("export_folder") or Path.home() / "Downloads")
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / (re.sub(r'[<>:"/\\|?*]', "_", s["title"])[:120] + f".{s.get('lang') or 'xx'}.srt")
        path.write_text(body, encoding="utf-8")
        return {"path": str(path)}

    # ---------- lyrics burnt into the video

    def _video_file(self, s):
        if s and s.get("video"):
            f = vid.VIDEOS / s["video"]
            if f.exists():
                return f
        return None

    def video_text_status(self, id):
        import ocr
        s = self.store.song(id)
        job = getattr(self, "_ocr", {}).get(id)
        return {"video": bool(self._video_file(s)), "models": ocr.have(s.get("lang")), "busy": bool(job and job.get("busy")),
                "lines": job.get("lines") if job else None}

    def read_video_text(self, id):
        """Reads the lyrics shown in the song's video, in the background ("ocr" events);
        the lines come back in the last event and from video_text_status."""
        import ocr
        s = self.store.song(id)
        path = self._video_file(s)
        if not path:
            raise UserError("This song has no video to read.")
        self._ocr = getattr(self, "_ocr", {})
        if self._ocr.get(id, {}).get("busy"):
            return True
        job = self._ocr[id] = {"busy": True, "lines": None}
        lang = s.get("lang") or ""

        def work():
            try:
                if not ocr.have(lang):
                    ocr.download(lang, lambda f: self.events.emit("ocr", id=id, progress=f * 0.1, step="Downloading the text reader…"))
                t0 = time.time()
                lines = ocr.read_video(path, lang, report=lambda f: self.events.emit(
                    "ocr", id=id, progress=0.1 + f * 0.9, step="Reading the video…"))
                print(f"ocr {id}: {len(lines)} lines in {time.time() - t0:.0f}s")
                job["lines"] = lines
                self.events.emit("ocr", id=id, done=True, lines=lines,
                                 step="Read {n} lines from the video." if lines else "No lyrics found in the video's picture.")
            except Exception as e:
                traceback.print_exc()
                self.events.emit("ocr", id=id, error=True, step=f"Couldn't read the video: {e}")
            finally:
                job["busy"] = False
        threading.Thread(target=work, daemon=True).start()
        return True

    def lyrics_text(self, id, timed=False):
        lines = self.store.lines(id)
        if timed:
            return "\n".join(f"[{int(l['start'] // 60):02d}:{l['start'] % 60:05.2f}]{l['text']}" if l["start"] is not None
                             else l["text"] for l in lines)
        return "\n".join(l["text"] for l in lines)

    # ------------------------------------------------------------------ words
    # ---------- meanings in the language learnt from (Settings › Your languages)
    def _pair_db(self, lang, base):
        """A dictionary with meanings of `lang` words written in `base` (downloaded or built), or None."""
        f = MEANINGS_DIR / f"{lang}-{base}.db"
        if not f.exists():
            return None
        cache = getattr(self, "_pairs", None) or {}
        self._pairs = cache
        key = (lang, base, f.stat().st_mtime)
        if key not in cache:
            import sqlite3
            db = sqlite3.connect(f"file:{f}?mode=ro", uri=True, check_same_thread=False)
            cache[key] = db
        return cache[key]

    def _pairs_wanted(self):
        base = bases.base_of(self.settings)
        if base == "en":
            return []
        learn = [l for l in (self.settings.get("learn_langs") or []) if l in languages.LANGUAGES] or list(languages.LANGUAGES)
        return [f"{l}-{base}" for l in learn if bases.SAME.get(base) != l]

    def _pairs_available(self):
        """The pairs the "meanings" release has ({pair: words}), asked once per run."""
        if getattr(self, "_pairs_avail", None) is None:
            try:
                req = urllib.request.Request(MEANINGS_URL + "meanings.json", headers={"User-Agent": "Kashimochi"})
                with urllib.request.urlopen(req, timeout=30) as r:
                    self._pairs_avail = json.loads(r.read())
            except Exception as e:
                print("meaning dictionaries:", e)
                return {}
        return self._pairs_avail

    def meanings_status(self):
        """For Settings › Your languages: each learnt language's meanings in the language learnt from."""
        import sqlite3
        out = []
        for pair in self._pairs_wanted():
            f = MEANINGS_DIR / f"{pair}.db"
            words = 0
            if f.exists():
                try:
                    db = sqlite3.connect(f"file:{f}?mode=ro", uri=True)
                    words = int(dict(db.execute("SELECT key, value FROM meta").fetchall()).get("words") or 0)
                    db.close()
                except Exception:
                    words = 0
            out.append({"pair": pair, "lang": pair.split("-")[0], "words": words, "busy": pair in getattr(self, "_mean_busy", set())})
        return {"base": bases.base_of(self.settings), "pairs": out}

    def meanings_get(self):
        """Downloads the meaning dictionaries the languages learnt and the language learnt from need (a few MB each)."""
        want = [p for p in self._pairs_wanted() if not (MEANINGS_DIR / f"{p}.db").exists()]
        busy = self.__dict__.setdefault("_mean_busy", set())
        want = [p for p in want if p not in busy]
        if not want:
            return False
        busy.update(want)

        def work():
            import zipfile
            try:
                avail = self._pairs_available()
                MEANINGS_DIR.mkdir(parents=True, exist_ok=True)
                for pair in want:
                    if pair not in avail:
                        continue
                    part = MEANINGS_DIR / f"{pair}.db.zip.part"
                    try:
                        req = urllib.request.Request(MEANINGS_URL + f"{pair}.db.zip", headers={"User-Agent": "Kashimochi"})
                        with urllib.request.urlopen(req, timeout=60) as r, open(part, "wb") as out:
                            shutil.copyfileobj(r, out)
                        with zipfile.ZipFile(part) as z:
                            tmp = MEANINGS_DIR / f"{pair}.db.tmp"
                            tmp.write_bytes(z.read(f"{pair}.db"))
                        os.replace(tmp, MEANINGS_DIR / f"{pair}.db")
                        self.events.emit("meanings", pair=pair, done=True)
                    except Exception as e:
                        print(f"meaning dictionary {pair}:", e)
                    finally:
                        part.unlink(missing_ok=True)
            finally:
                busy.difference_update(want)
                self.events.emit("meanings", finished=True)
        threading.Thread(target=work, daemon=True).start()
        return True

    def _in_base(self, lang, lemma, entries, translate=True):
        """The dictionary entries with their meanings in the language learnt from: from a dictionary in that language
        when there is one (marked "src": "dict"), otherwise the English meanings translated by the translation service
        and kept (marked "src": "mt"), otherwise English as it is."""
        base = bases.base_of(self.settings)
        if base == "en" or bases.SAME.get(base) == lang:
            return entries
        pair, out = self._pair_db(lang, base), []
        if pair is not None and not any(pair.execute("SELECT 1 FROM meanings WHERE head = ? LIMIT 1", (e["head"],)).fetchone()
                                        for e in entries):
            rows = pair.execute("SELECT head, reading, glosses FROM meanings WHERE head = ? ORDER BY rank LIMIT 3", (lemma,)).fetchall()
            if rows:  # in the pair's dictionary under the form looked up (or only there), not under the entries' heads
                pos = entries[0].get("pos", "") if entries else ""
                return [{"head": h, "reading": r, "pos": pos, "glosses": json.loads(g), "src": "dict"} for h, r, g in rows]
        if not entries:
            return entries
        for i, e in enumerate(entries):
            got = None
            if pair is not None:
                row = pair.execute("SELECT glosses FROM meanings WHERE head = ? AND (reading = ? OR reading = '' OR ? = '') "
                                   "ORDER BY rank LIMIT 1", (e["head"], e.get("reading") or "", e.get("reading") or "")).fetchone()
                if row:
                    got = {**e, "glosses": json.loads(row[0]), "src": "dict"}
            if got is None:
                row = self.store.one("SELECT glosses FROM gloss_mt WHERE lang = ? AND head = ? AND reading = ? AND base = ?",
                                     (lang, e["head"], e.get("reading") or "", base))
                if row:
                    got = {**e, "glosses": json.loads(row["glosses"]), "src": "mt"}
                elif translate and i < 2:  # the first meanings are the ones shown and put on cards
                    tr = self._translate_glosses(lang, e, base)
                    if tr:
                        got = {**e, "glosses": tr, "src": "mt"}
            out.append(got or {**e, "src": "en"})
        return out

    def _translate_glosses(self, lang, e, base):
        glosses = [g for g in e.get("glosses") or [] if g][:4]
        if not glosses:
            return None
        st, prov = self.settings, self.settings.get("tr_default") or "deepl"
        ctx = f"Dictionary meanings of the {LANG_NAMES.get(lang, lang)} word {e['head']}" + \
            (f" ({e['reading']})" if e.get("reading") and e["reading"] != e["head"] else "")
        try:
            if prov == "deepl" and st.get("deepl_key"):
                out = DeepL(st.get("deepl_key")).translate(glosses, "en", bases.DEEPL[base], context=ctx)
            elif prov == "ms" and st.get("ms_key"):
                out = Microsoft(st.get("ms_key"), st.get("ms_region")).translate(glosses, "en", base)
            elif prov == "llm" or oe.installed():
                out = self._llm().translate(glosses, "en", base, context=ctx, kind="gloss")
            else:
                return None
        except Exception as ex:  # no service, no key, nothing running: the English meanings stay
            print("meanings:", ex)
            return None
        out = [o.strip() for o in out if o and o.strip()]
        if len(out) != len(glosses):
            return None
        self.store.x("INSERT OR REPLACE INTO gloss_mt VALUES(?,?,?,?,?)",
                     (lang, e["head"], e.get("reading") or "", base, json.dumps(out, ensure_ascii=False)))
        return out

    def word(self, lang, lemma, reading=None):
        L = self.lang(lang)
        entries = self._in_base(lang, lemma, L.lookup(lemma, 6, reading or None))
        st = self.store.vocab(lang).get(lemma, "new")
        notes = self.store.q("SELECT n.*, d.name deck FROM notes n LEFT JOIN decks d ON d.id = n.deck_id "
                             "WHERE n.lang = ? AND n.lemma = ?", (lang, lemma))
        if notes:
            st = "deck"
        songs = []
        for s in self.store.q("SELECT id, title, artist FROM songs WHERE lang = ? AND status = 'ready'", (lang,)):
            hit = self.store.one("SELECT idx, text FROM lines WHERE song_id = ? AND segs LIKE ? LIMIT 1",
                                 (s["id"], f'%"k": {json.dumps(lemma, ensure_ascii=False)}%'))
            if hit:
                songs.append({**s, "line": hit["text"], "idx": hit["idx"]})
        return {"lemma": lemma, "entries": entries, "status": st, "notes": notes, "songs": songs[:8],
                "reading": L.word_reading(lemma, entries[0] if entries else None, reading), "zipf": L.zipf(lemma)}

    def set_word_status(self, lang, lemmas, status):
        self.store.set_vocab(lang, lemmas, status)
        self.events.emit("vocab", lang=lang)
        return True

    def known_words(self, lang, status="known"):
        return self.store.q("SELECT lemma, status, updated FROM vocab WHERE lang = ? AND status = ? ORDER BY updated DESC",
                            (lang, status))

    # ------------------------------------------------------------------ decks and cards
    def decks(self):
        now = srs.iso(srs.now())
        rows = self.store.q("SELECT * FROM decks ORDER BY name COLLATE NOCASE")
        for d in rows:
            d["kinds"] = json.loads(d["kinds"] or "[]")
            if d["id"] in getattr(self, "deleting", {}):
                d.update(deleting=self.deleting[d["id"]], notes=0, due=0, new=0)
                continue
            d["notes"] = self.store.one("SELECT COUNT(*) n FROM notes WHERE deck_id = ?", (d["id"],))["n"]
            d["due"] = self.store.one("SELECT COUNT(*) n FROM cards c JOIN notes n ON n.id = c.note_id WHERE n.deck_id = ? "
                                      "AND c.suspended = 0 AND COALESCE(c.buried, '') <= datetime('now') AND c.reps > 0 AND c.due <= ?", (d["id"], now))["n"]
            d["new"] = self.store.one("SELECT COUNT(*) n FROM cards c JOIN notes n ON n.id = c.note_id WHERE n.deck_id = ? "
                                      "AND c.suspended = 0 AND COALESCE(c.buried, '') <= datetime('now') AND c.reps = 0", (d["id"],))["n"]
        return rows

    def create_deck(self, name, lang, kinds=None):
        name = (name or "").strip()
        if not name:
            raise UserError("Give the deck a name.")
        if self.store.one("SELECT id FROM decks WHERE name = ? COLLATE NOCASE", (name,)):
            raise UserError("There's already a deck with that name.")
        did = self.store.x("INSERT INTO decks(name, lang, kinds, created) VALUES(?,?,?,?)",
                           (name, lang, json.dumps(kinds or self.settings.get("kinds")), time.time()))
        self.events.emit("decks")
        return {"id": did}

    def copy_decks_to_base(self, ids):
        """Copies of these decks with the meanings in the language learnt from (Settings › Your languages): new decks
        named "<deck> (<language>)", new cards (the progress starts again), and the original decks left as they are.
        Runs in the background; "deck_copy" events tell how far it is."""
        base = bases.base_of(self.settings)
        decks = [d for d in (self.store.one("SELECT * FROM decks WHERE id = ?", (i,)) for i in ids or []) if d]
        if not decks:
            raise UserError("Choose one.")
        if getattr(self, "_copying", False):
            raise UserError("Wait until it's done, then try again.")
        self._copying = True
        name = bases.NATIVE[base]

        def work():
            try:
                cols = [r["name"] for r in self.store.q("PRAGMA table_info(notes)") if r["name"] not in ("id", "anki_id", "anki_mod")]
                total = sum(self.store.one("SELECT COUNT(*) n FROM notes WHERE deck_id = ?", (d["id"],))["n"] for d in decks)
                done = 0
                for d in decks:
                    new = f"{d['name']} ({name})"
                    k = 2
                    while self.store.one("SELECT id FROM decks WHERE name = ? COLLATE NOCASE", (new,)):
                        new, k = f"{d['name']} ({name} {k})", k + 1
                    did = self.store.x("INSERT INTO decks(name, lang, kinds, created) VALUES(?,?,?,?)",
                                       (new, d["lang"], d["kinds"], time.time()))
                    kinds = json.loads(d["kinds"] or "null") or self.settings.get("kinds")
                    L = self.lang(d["lang"]) if d["lang"] in languages.LANGUAGES else None
                    for n in self.store.q("SELECT * FROM notes WHERE deck_id = ? ORDER BY created, id", (d["id"],)):
                        row = dict(n)
                        if L is not None and (row.get("kind") or "word") == "word":
                            entries = self._in_base(d["lang"], row["lemma"], L.lookup(row["lemma"], 3, row.get("reading") or None))
                            if entries and entries[0].get("src") in ("dict", "mt"):
                                row["meaning"] = "; ".join(entries[0]["glosses"][:3])
                        row.update(deck_id=did, created=time.time(), modified=time.time())
                        nid = self.store.x(f"INSERT INTO notes({','.join(cols)}) VALUES({','.join('?' * len(cols))})",
                                           tuple(row.get(c) for c in cols))
                        self._sync_cards(self.store.one("SELECT * FROM notes WHERE id = ?", (nid,)), kinds)
                        done += 1
                        if done % 20 == 0:
                            self.events.emit("deck_copy", progress=done / max(1, total), step=f"{done} / {total}")
                self.events.emit("deck_copy", done=True)
                self.events.emit("decks")
            except Exception as e:
                traceback.print_exc()
                self.events.emit("deck_copy", error=str(e))
            finally:
                self._copying = False
        threading.Thread(target=work, daemon=True).start()
        return True

    def update_deck(self, id, name=None, kinds=None):
        if name is not None:
            self.store.x("UPDATE decks SET name = ? WHERE id = ?", (name.strip(), id))
        if kinds is not None:
            self.store.x("UPDATE decks SET kinds = ? WHERE id = ?", (json.dumps(kinds), id))
            for n in self.store.q("SELECT * FROM notes WHERE deck_id = ?", (id,)):
                self._sync_cards(n, kinds)
        self.events.emit("decks")
        return True

    def delete_deck(self, id):
        """Deletes a deck in the background, a few hundred words at a time (the rest of the app keeps working
        meanwhile), with "deck_delete" events for its progress. The deck shows as being deleted until it's gone."""
        deck = self.store.one("SELECT * FROM decks WHERE id = ?", (id,))
        if not deck:
            return True
        if not hasattr(self, "deleting"):
            self.deleting = {}
        if id in self.deleting:
            return True
        self.deleting[id] = 0.0

        def work():
            try:
                ids = [r["id"] for r in self.store.q("SELECT id FROM notes WHERE deck_id = ?", (id,))]
                total = len(ids) or 1
                for i in range(0, len(ids), 400):
                    self.store.delete_notes(ids[i:i + 400])
                    self.deleting[id] = min(1, (i + 400) / total)
                    self.events.emit("deck_delete", id=id, progress=self.deleting[id])
                    time.sleep(0.02)  # room for the rest of the app between two batches
                self.store.delete_notes([r["id"] for r in self.store.q("SELECT id FROM notes WHERE deck_id = ?", (id,))])  # any added meanwhile
                self.store.x("DELETE FROM decks WHERE id = ?", (id,))
                self.events.emit("deck_delete", id=id, done=True, name=deck["name"])
            except Exception as e:
                traceback.print_exc()
                self.events.emit("deck_delete", id=id, error=f"Couldn't delete the deck: {e}")
            finally:
                self.deleting.pop(id, None)
                self.events.emit("decks")
        threading.Thread(target=work, daemon=True).start()
        return True

    def deck_for(self, lang):
        last = (self.settings.get("last_deck") or {}).get(lang)
        if last and self.store.one("SELECT id FROM decks WHERE id = ?", (last,)):
            return last
        d = self.store.one("SELECT id FROM decks WHERE lang = ? ORDER BY id LIMIT 1", (lang,))
        if d:
            return d["id"]
        name = {"ko": "Korean", "ja": "Japanese", "zh": "Chinese", "en": "English"}.get(lang, lang) + " lyrics"
        return self.create_deck(name, lang)["id"]

    def _sync_cards(self, note, kinds):
        have = {c["kind"]: c for c in self.store.q("SELECT * FROM cards WHERE note_id = ?", (note["id"],))}
        if note.get("kind") == "sentence":  # sentence notes: read the line, and (from videos) a scene to listen to
            kinds = ["sentence"] + (["scene"] if note.get("image") and note.get("audio") else [])
        else:
            kinds = [k for k in kinds if k not in ("sentence", "scene")]
        for k in kinds:
            if k == "listening" and not note.get("audio"):
                continue
            if k == "cloze" and not note.get("example"):
                continue
            if k not in have:
                js, due, state = srs.new_card()
                self.store.x("INSERT INTO cards(note_id, kind, fsrs, due, state, created) VALUES(?,?,?,?,?,?)",
                             (note["id"], k, js, due, state, time.time()))
            elif have[k]["suspended"] == 2:  # turned off earlier, now back on
                self.store.x("UPDATE cards SET suspended = 0 WHERE id = ?", (have[k]["id"],))
        for k, c in have.items():
            if k not in kinds and c["suspended"] == 0:
                self.store.x("UPDATE cards SET suspended = 2 WHERE id = ?", (c["id"],))

    def add_cards(self, song_id, items, deck_id=None):
        s = self.store.song(song_id)
        L = self.lang(s["lang"])
        deck_id = deck_id or self.deck_for(s["lang"])
        deck = self.store.one("SELECT * FROM decks WHERE id = ?", (deck_id,))
        # the deck used last becomes the default next time (per language)
        self.settings.update({"last_deck": {**(self.settings.get("last_deck") or {}), s["lang"]: deck_id}})
        kinds = json.loads(deck["kinds"] or "[]") or self.settings.get("kinds")
        lines = {l["idx"]: l for l in self.store.lines(song_id)}
        _, _, trs = self._line_translations(s, list(lines.values()))
        for l, t in zip(lines.values(), trs):
            l["tr"] = t
        added, skipped = 0, 0
        for it in items:
            if it.get("sentence"):
                line = lines.get(it.get("line_idx"))
                if not line:
                    continue
                if self.store.one("SELECT id FROM notes WHERE deck_id = ? AND kind = 'sentence' AND song_id = ? AND line_idx = ?",
                                  (deck_id, song_id, line["idx"])):
                    skipped += 1
                    continue
                clip = ""
                if line.get("start") is not None and s.get("audio"):
                    try:
                        clip = media.cut_clip(AUDIO / s["audio"], line["start"], line["end"], f"{song_id}-{line['idx']}.mp3")
                    except Exception:
                        clip = ""
                image = self.line_frame(song_id, line["idx"])
                nid = self.store.x(
                    "INSERT INTO notes(deck_id, lang, lemma, reading, meaning, pos, example, example_reading, song_id, line_idx, "
                    "audio, tags, created, modified, kind, image, translation) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (deck_id, s["lang"], line["text"], L.romanize(line["text"]), it.get("meaning") or line.get("tr", ""),
                     "sentence", line["text"], L.romanize(line["text"]), song_id, line["idx"], clip, "", time.time(),
                     time.time(), "sentence", image, line.get("tr", "")))
                self._sync_cards(self.store.one("SELECT * FROM notes WHERE id = ?", (nid,)), kinds)
                added += 1
                continue
            lemma = it["lemma"]
            if self.store.one("SELECT id FROM notes WHERE deck_id = ? AND lemma = ?", (deck_id, lemma)):
                skipped += 1
                continue
            entries = self._in_base(s["lang"], lemma, L.lookup(lemma, 3, it.get("hint") or None))
            meaning = it.get("meaning") or ("; ".join(entries[0]["glosses"][:3]) if entries else "")
            reading = it.get("reading") if it.get("reading") is not None else L.word_reading(lemma, entries[0] if entries else None, it.get("hint"))
            line = lines.get(it.get("line_idx"))
            if line is None:
                line = next((l for l in lines.values() if any(w["k"] == lemma for sg in l["segs"] for w in sg.get("w", []))), None)
            surface = it.get("surface") or ""
            if line and not surface:
                surface = next((sg["t"] for sg in line["segs"] for w in sg.get("w", []) if w["k"] == lemma), lemma)
            clip = ""
            if line and line.get("start") is not None and s.get("audio"):
                try:
                    clip = media.cut_clip(AUDIO / s["audio"], line["start"], line["end"], f"{song_id}-{line['idx']}.mp3")
                except Exception:
                    clip = ""
            form, fpos, how, parts = (L.word_forms(line["text"]).get(lemma) if line else None) or (surface or lemma, "", "", "")
            pos = pos_kind(it.get("pos") or fpos or (entries[0]["pos"] if entries else ""))
            image = self.line_frame(song_id, line["idx"]) if line and s.get("video") else ""
            nid = self.store.x(
                "INSERT INTO notes(deck_id, lang, lemma, reading, meaning, pos, example, example_reading, song_id, line_idx, "
                "audio, tags, created, modified, kind, image, translation, form, form_how, form_parts, fmt) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,2)",
                (deck_id, s["lang"], lemma, reading, meaning, pos, line["text"] if line else "",
                 L.romanize(line["text"]) if line else "", song_id, line["idx"] if line else None, clip,
                 surface_tag(surface), time.time(), time.time(), "word", image, line.get("tr", "") if line else "", form, how, parts))
            self._sync_cards(self.store.one("SELECT * FROM notes WHERE id = ?", (nid,)), kinds)
            added += 1
        self.events.emit("decks")
        self.events.emit("vocab", lang=s["lang"])
        return {"added": added, "skipped": skipped, "deck_id": deck_id}

    def deck_notes(self, id):
        rows = self.store.q("SELECT n.*, s.title song_title, s.artist song_artist FROM notes n "
                            "LEFT JOIN songs s ON s.id = n.song_id WHERE n.deck_id = ? ORDER BY n.created DESC", (id,))
        for n in rows:
            cards = self.store.q("SELECT id, kind, due, reps, suspended, fsrs FROM cards WHERE note_id = ?", (n["id"],))
            for c in cards:
                c["stability"] = round(srs.stability(c.pop("fsrs")), 1)
            n["cards"] = cards
            n["surface"] = tag_surface(n.get("tags"))
        return rows

    def update_note(self, id, **fields):
        allowed = {k: v for k, v in fields.items() if k in ("lemma", "reading", "meaning", "pos", "example", "example_reading")}
        if allowed:
            cols = ", ".join(f"{k} = ?" for k in allowed)
            self.store.x(f"UPDATE notes SET {cols}, modified = ? WHERE id = ?", (*allowed.values(), time.time(), id))
        if "deck_id" in fields:
            self.store.x("UPDATE notes SET deck_id = ?, modified = ? WHERE id = ?", (fields["deck_id"], time.time(), id))
        self.events.emit("decks")
        return self.store.one("SELECT * FROM notes WHERE id = ?", (id,))

    def delete_notes(self, ids):
        for i in ids:
            self.store.x("DELETE FROM cards WHERE note_id = ?", (i,))
            self.store.x("DELETE FROM notes WHERE id = ?", (i,))
        self.events.emit("decks")
        return True

    def suspend_cards(self, ids, on=True):
        for i in ids:
            self.store.x("UPDATE cards SET suspended = ? WHERE id = ?", (1 if on else 0, i))
        self.events.emit("decks")
        return True

    def reset_cards(self, note_ids):
        for nid in note_ids:
            for c in self.store.q("SELECT id FROM cards WHERE note_id = ?", (nid,)):
                js, due, state = srs.new_card()
                self.store.x("UPDATE cards SET fsrs = ?, due = ?, state = ?, reps = 0, first_review = NULL WHERE id = ?",
                             (js, due, state, c["id"]))
        self.events.emit("decks")
        return True

    # ------------------------------------------------------------------ review
    def _new_today(self):
        start = srs.iso(srs.today_start_utc())
        return self.store.one("SELECT COUNT(*) n FROM cards WHERE first_review >= ?", (start,))["n"]

    def word_form(self, song_id, line_idx, lemma):
        """How a word appears in a line (for the Add cards window): its form there, part of speech, and how."""
        s = self.store.song(song_id)
        line = self.store.one("SELECT text FROM lines WHERE song_id = ? AND idx = ?", (song_id, line_idx)) if line_idx is not None else None
        if not s or not line:
            return {"form": lemma, "pos": "", "how": "", "parts": ""}
        form, pos, how, parts = self.lang(s["lang"]).word_forms(line["text"]).get(lemma) or (lemma, "", "", "")
        return {"form": form, "pos": pos, "how": how, "parts": parts}

    # ------------------------------------------------------------------ the card format: word as in the lyrics + dictionary form + type
    def format_status(self):
        old = self.store.one("SELECT COUNT(*) n FROM notes WHERE kind = 'word' AND COALESCE(fmt, 1) < 2 AND COALESCE(example, '') != '' "
                             "AND lang IN ('ko', 'ja')")["n"]
        pending = self.store.one("SELECT COUNT(*) n FROM notes WHERE fmt_pending = 1")["n"]
        return {"old": old, "pending": pending}

    def _form_for(self, n):
        try:
            got = self.lang(n["lang"]).word_forms(n["example"]).get(n["lemma"])
        except Exception:
            got = None
        if got:
            return got
        surf = tag_surface(n.get("tags")) or n["lemma"]
        return (surf, "", "", "")

    def format_preview(self, limit=4):
        """A few older cards as they are, and as they'd look in the new format."""
        rows = self.store.q("SELECT * FROM notes WHERE kind = 'word' AND COALESCE(fmt, 1) < 2 AND COALESCE(example, '') != '' "
                            "AND lang IN ('ko', 'ja') ORDER BY created DESC LIMIT ?", (limit,))
        out = []
        for n in rows:
            form, pos, how, parts = self._form_for(n)
            out.append({"lang": n["lang"], "lemma": n["lemma"], "meaning": n["meaning"], "form": form, "pos": pos or pos_kind(n["pos"]), "how": how, "parts": parts})
        return out

    def format_update(self):
        """Older Korean and Japanese cards -> the new format. Kept as 'pending' until format_keep or format_revert."""
        rows = self.store.q("SELECT * FROM notes WHERE kind = 'word' AND COALESCE(fmt, 1) < 2 AND COALESCE(example, '') != '' "
                            "AND lang IN ('ko', 'ja')")
        for n in rows:
            form, pos, how, parts = self._form_for(n)
            # the kind of word as used in the line, else the dictionary's, made plain; the old one is kept for Revert
            self.store.x("UPDATE notes SET form = ?, form_how = ?, form_parts = ?, fmt = 2, fmt_pending = 1, pos_old = pos, pos = ?, pos_auto = 1 WHERE id = ?",
                         (form, how, parts, pos or pos_kind(n["pos"]), n["id"]))
        self.events.emit("decks")
        return {"updated": len(rows)}

    def format_keep(self):
        self.store.x("UPDATE notes SET fmt_pending = NULL, pos_auto = NULL, pos_old = NULL WHERE fmt_pending = 1")
        return True

    def format_revert(self):
        self.store.x("UPDATE notes SET pos = COALESCE(pos_old, '') WHERE fmt_pending = 1 AND pos_auto = 1")
        self.store.x("UPDATE notes SET fmt = 1, fmt_pending = NULL, pos_auto = NULL, pos_old = NULL WHERE fmt_pending = 1")
        self.events.emit("decks")
        return True

    def _review_where(self, deck_id=None, group=None, lang=None):
        where, args = ("AND n.deck_id = ?", [deck_id]) if deck_id else ("", [])
        if lang:
            where += " AND n.lang = ?"
            args.append(lang)
        if group == "sentences":
            where += " AND n.kind = 'sentence'"
        elif group in WORD_GROUPS:
            kinds = WORD_GROUPS[group]
            where += f" AND n.kind = 'word' AND pos_kind(n.pos) IN ({','.join('?' * len(kinds))})"
            args += kinds
        elif group == "other":
            known = [k for ks in WORD_GROUPS.values() for k in ks]
            where += f" AND n.kind = 'word' AND pos_kind(n.pos) NOT IN ({','.join('?' * len(known))})"
            args += known
        return where, args

    def review_groups(self, deck_id=None, lang=None):
        """How many cards are waiting today in each kind of word (for the Review filters)."""
        out = {}
        for g in [*WORD_GROUPS, "other", "sentences"]:
            c = self.queue_counts(deck_id, g, lang)
            out[g] = c["due"] + c["new"]
        return out

    def queue_counts(self, deck_id=None, group=None, lang=None):
        now = srs.iso(srs.now())
        where, args = self._review_where(deck_id, group, lang)
        args = tuple(args)
        due = self.store.one(f"SELECT COUNT(*) n FROM cards c JOIN notes n ON n.id = c.note_id WHERE c.suspended = 0 AND COALESCE(c.buried, '') <= datetime('now') "
                             f"AND c.reps > 0 AND c.due <= ? {where}", (now, *args))["n"]
        new_left = max(0, int(self.settings.get("new_per_day") or 20) - self._new_today())
        new = self.store.one(f"SELECT COUNT(*) n FROM cards c JOIN notes n ON n.id = c.note_id WHERE c.suspended = 0 AND COALESCE(c.buried, '') <= datetime('now') "
                             f"AND c.reps = 0 {where}", args)["n"]
        return {"due": due, "new": min(new, new_left), "new_total": new}

    def review_next(self, deck_id=None, skip=None, group=None, lang=None):
        now = srs.iso(srs.now())
        where, args = self._review_where(deck_id, group, lang)
        skip_sql = f"AND c.id NOT IN ({','.join('?' * len(skip))})" if skip else ""
        skip_args = list(skip or [])
        cands = self.store.q(f"SELECT c.*, n.lang || ':' || n.lemma wkey FROM cards c JOIN notes n ON n.id = c.note_id WHERE c.suspended = 0 AND COALESCE(c.buried, '') <= datetime('now') AND c.reps > 0 "
                             f"AND c.due <= ? {where} {skip_sql} ORDER BY c.due LIMIT 8", (now, *args, *skip_args))
        last = getattr(self, "_last_lemma", None)
        card = next((x for x in cands if x["wkey"] != last), cands[0] if cands else None)
        counts = self.queue_counts(deck_id, group, lang)
        if not card and counts["new"] > 0:
            # new cards: one word at a time, in the order they were added (recognition before cloze)
            order = "CASE c.kind WHEN 'recognition' THEN 0 WHEN 'listening' THEN 1 WHEN 'cloze' THEN 2 ELSE 3 END"
            card = self.store.one(f"SELECT c.* FROM cards c JOIN notes n ON n.id = c.note_id WHERE c.suspended = 0 AND COALESCE(c.buried, '') <= datetime('now') "
                                  f"AND c.reps = 0 {where} {skip_sql} ORDER BY n.created, n.id, {order} LIMIT 1",
                                  (*args, *skip_args))
        if not card:
            # learning steps due in the next 20 minutes: show them now rather than end the session
            soon = srs.iso(srs.now() + timedelta(minutes=20))
            card = self.store.one(f"SELECT c.* FROM cards c JOIN notes n ON n.id = c.note_id WHERE c.suspended = 0 AND COALESCE(c.buried, '') <= datetime('now') AND "
                                  f"c.reps > 0 AND c.state != 2 AND c.due <= ? {where} {skip_sql} ORDER BY c.due LIMIT 1",
                                  (soon, *args, *skip_args))
        if not card:
            return {"card": None, "counts": counts}
        note = self.store.one("SELECT n.*, s.title song_title, s.artist song_artist FROM notes n LEFT JOIN songs s "
                              "ON s.id = n.song_id WHERE n.id = ?", (card["note_id"],))
        note["surface"] = tag_surface(note.get("tags"))
        note["audio_url"] = f"/media/clips/{urllib.parse.quote(note['audio'])}" if note.get("audio") else ""
        note["image_url"] = f"/media/frames/{urllib.parse.quote(note['image'])}" if note.get("image") else ""
        if (note.get("audio") or "").startswith("anki_"):
            note["audio_url"] = f"/media/clips/{urllib.parse.quote(note['audio'])}"
        # the card's own line, as it was when the card was made (the song's lyrics may have been redone since,
        # and the line at the same position can then be a different one)
        note["segs"] = []
        if note.get("example"):
            try:
                note["segs"] = self.lang(note["lang"]).analyze(note["example"])
            except Exception:
                note["segs"] = []
        if card["kind"] == "cloze":
            note["choices"] = self._cloze_choices(note)
        return {"card": {"id": card["id"], "kind": card["kind"], "new": card["reps"] == 0,
                         "preview": srs.preview(card["fsrs"], self.settings.get("retention") or 0.9)},
                "note": note, "counts": counts}

    def _cloze_choices(self, note):
        """Four words for a fill-in card: the one in the line, and three others of the same language to pick from."""
        import random
        answer = note.get("surface") or next((sg["t"] for sg in note["segs"] for w in sg.get("w") or [] if w.get("k") == note["lemma"]), note["lemma"])
        seen = {answer, note["lemma"]}
        in_line = lambda w: w in (note.get("example") or "")  # noqa: E731  words seen in the line are too easy to rule out
        pool = []
        rows = self.store.q("SELECT lemma, tags, pos FROM notes WHERE lang = ? AND kind = 'word' AND id != ? ORDER BY RANDOM() LIMIT 60",
                            (note["lang"], note["id"]))
        same_pos = [r for r in rows if note.get("pos") and r["pos"] == note["pos"]]
        for r in same_pos + rows:  # words of the same kind first, so the wrong answers aren't obviously wrong
            w = tag_surface(r["tags"]) or r["lemma"]
            if w and w not in seen and not in_line(w):
                seen.add(w)
                pool.append(w)
        if len(pool) < 3 and note.get("song_id") is not None:  # few cards yet: words from the same song
            for l in self.store.lines(note["song_id"]):
                for sg in l["segs"]:
                    if sg.get("w") and len(sg["t"]) >= 2 and sg["t"] not in seen and not in_line(sg["t"]):
                        seen.add(sg["t"])
                        pool.append(sg["t"])
        picks = pool[:3] + [answer]
        random.shuffle(picks)
        return {"options": picks, "answer": answer}

    def answer(self, card_id, rating, ms=None):
        c = self.store.one("SELECT * FROM cards WHERE id = ?", (card_id,))
        js, due, state, _ = srs.review(c["fsrs"], rating, self.settings.get("retention") or 0.9, ms)
        at = srs.iso(srs.now())
        self.store.x("UPDATE cards SET fsrs = ?, due = ?, state = ?, reps = reps + 1, first_review = COALESCE(first_review, ?) "
                     "WHERE id = ?", (js, due, state, at, card_id))
        self.store.x("INSERT INTO reviews(card_id, rating, at, ms) VALUES(?,?,?,?)", (card_id, int(rating), at, ms))
        if self.settings.get("bury_siblings") is not False:
            # the same word's other cards (other card types, other lines it was saved from) wait until tomorrow,
            # so one word doesn't come back several times in a row; cards already being learned aren't touched
            until = srs.today_start_utc() + timedelta(days=1)
            self.store.x("UPDATE cards SET buried = ? WHERE id != ? AND (reps = 0 OR state = 2) AND due < ? AND note_id IN "
                         "(SELECT n2.id FROM notes n1 JOIN notes n2 ON n2.lang = n1.lang AND n2.lemma = n1.lemma "
                         "WHERE n1.id = ?)", (until.strftime("%Y-%m-%d %H:%M:%S"), card_id, srs.iso(until), c["note_id"]))
        self._last_lemma = self.store.one("SELECT lang || ':' || lemma k FROM notes WHERE id = ?", (c["note_id"],))["k"]
        return True

    def undo_answer(self, card_id, card_json, due, state, reps, first_review):
        c = self.store.one("SELECT note_id FROM cards WHERE id = ?", (card_id,))
        if c:
            self.store.x("UPDATE cards SET buried = NULL WHERE buried > datetime('now') AND note_id IN (SELECT n2.id FROM notes n1 "
                         "JOIN notes n2 ON n2.lang = n1.lang AND n2.lemma = n1.lemma WHERE n1.id = ?)", (c["note_id"],))
        self.store.x("UPDATE cards SET fsrs = ?, due = ?, state = ?, reps = ?, first_review = ? WHERE id = ?",
                     (card_json, due, state, reps, first_review, card_id))
        self.store.x("DELETE FROM reviews WHERE id = (SELECT MAX(id) FROM reviews WHERE card_id = ?)", (card_id,))
        return True

    def card_state(self, card_id):
        return self.store.one("SELECT fsrs, due, state, reps, first_review FROM cards WHERE id = ?", (card_id,))

    # ------------------------------------------------------------------ stats
    def summary(self):
        counts = self.queue_counts()
        return {**counts, "songs": self.store.one("SELECT COUNT(*) n FROM songs")["n"],
                "words": self.store.one("SELECT COUNT(*) n FROM notes")["n"], "streak": self.streak()}

    def streak(self):
        days = {datetime.fromisoformat(r["at"]).astimezone().date() for r in
                self.store.q("SELECT at FROM reviews WHERE at >= ?", (srs.iso(srs.now() - timedelta(days=400)),))}
        d = datetime.now().astimezone().date()
        if d not in days:
            d -= timedelta(days=1)
        n = 0
        while d in days:
            n += 1
            d -= timedelta(days=1)
        return n

    def stats(self):
        since = srs.now() - timedelta(days=29)
        per_day = {}
        for r in self.store.q("SELECT at, rating FROM reviews WHERE at >= ?", (srs.iso(since),)):
            day = datetime.fromisoformat(r["at"]).astimezone().date().isoformat()
            per_day.setdefault(day, [0, 0])
            per_day[day][0] += 1
            per_day[day][1] += r["rating"] > 1
        days = []
        for i in range(30):
            d = (datetime.now().astimezone().date() - timedelta(days=29 - i)).isoformat()
            n, ok = per_day.get(d, [0, 0])
            days.append({"day": d, "reviews": n, "correct": ok})
        by_lang = []
        for c in languages.LANGUAGES:
            known = self.store.one("SELECT COUNT(*) n FROM vocab WHERE lang = ? AND status = 'known'", (c,))["n"]
            learning = self.store.one("SELECT COUNT(*) n FROM notes WHERE lang = ?", (c,))["n"]
            mature = 0
            for row in self.store.q("SELECT c.fsrs FROM cards c JOIN notes n ON n.id = c.note_id WHERE n.lang = ? "
                                    "AND c.kind IN ('recognition') AND c.reps > 0", (c,)):
                if srs.stability(row["fsrs"]) >= 21:
                    mature += 1
            songs = self.store.one("SELECT COUNT(*) n FROM songs WHERE lang = ?", (c,))["n"]
            by_lang.append({"lang": c, "known": known, "learning": learning, "mature": mature, "songs": songs})
        total = self.store.one("SELECT COUNT(*) n FROM reviews")["n"]
        right = self.store.one("SELECT COUNT(*) n FROM reviews WHERE rating > 1")["n"]
        # a calendar of the last 20 weeks, best streak, today
        all_days = {}
        for r in self.store.q("SELECT at, ms FROM reviews WHERE at >= ?", (srs.iso(srs.now() - timedelta(days=400)),)):
            d = datetime.fromisoformat(r["at"]).astimezone().date()
            v = all_days.setdefault(d, [0, 0])
            v[0] += 1
            v[1] += min(r["ms"] or 0, 60000)
        today = datetime.now().astimezone().date()
        heat = [{"day": (today - timedelta(days=139 - i)).isoformat(), "n": all_days.get(today - timedelta(days=139 - i), [0])[0]}
                for i in range(140)]
        best, run = 0, 0
        for i in range(400, -1, -1):
            run = run + 1 if (today - timedelta(days=i)) in all_days else 0
            best = max(best, run)
        start = srs.iso(srs.today_start_utc())
        today_n = self.store.one("SELECT COUNT(*) n, COALESCE(SUM(MIN(COALESCE(ms, 0), 60000)), 0) t FROM reviews WHERE at >= ?", (start,))
        # words per song: how many of a song's saved words are well learned
        songs = []
        for r in self.store.q("SELECT n.song_id, s.title, s.artist, s.thumb, s.lang, COUNT(DISTINCT n.lemma) words FROM notes n "
                              "JOIN songs s ON s.id = n.song_id GROUP BY n.song_id ORDER BY words DESC LIMIT 12"):
            mature = 0
            for c in self.store.q("SELECT n.lemma, MAX(COALESCE(json_extract(c.fsrs, '$.stability'), 0)) st FROM notes n JOIN cards c "
                                  "ON c.note_id = n.id WHERE n.song_id = ? AND c.reps > 0 GROUP BY n.lemma", (r["song_id"],)):
                mature += (c["st"] or 0) >= 21
            songs.append({**r, "mature": mature, "cover": f"/media/covers/{r['thumb']}" if r.get("thumb") else ""})
        hard = self.store.q("SELECT n.lang, n.lemma, n.reading, n.meaning, COUNT(*) misses FROM reviews r JOIN cards c ON c.id = r.card_id "
                            "JOIN notes n ON n.id = c.note_id WHERE r.rating = 1 AND r.at >= ? GROUP BY n.lang, n.lemma "
                            "ORDER BY misses DESC LIMIT 8", (srs.iso(srs.now() - timedelta(days=60)),))
        return {"days": days, "langs": by_lang, "streak": self.streak(), "best_streak": best, "reviews": total,
                "accuracy": round(right / total, 3) if total else None, "summary": self.summary(),
                "forecast": self.forecast(), "heat": heat, "today": {"reviews": today_n["n"], "minutes": round(today_n["t"] / 60000)},
                "songs": songs, "hard": hard}

    def forecast(self):
        out = []
        today = srs.today_start_utc()
        for i in range(14):
            a, b = today + timedelta(days=i), today + timedelta(days=i + 1)
            n = self.store.one("SELECT COUNT(*) n FROM cards WHERE suspended = 0 AND reps > 0 AND due < ? AND due >= ?",
                               (srs.iso(b), srs.iso(a) if i else "0"))["n"]
            out.append({"day": a.astimezone().date().isoformat(), "due": n})
        return out

    # ------------------------------------------------------------------ Anki files
    def export_deck(self, id, folder="", with_progress=True):
        deck = self.store.one("SELECT * FROM decks WHERE id = ?", (id,))
        notes = self.deck_notes(id)
        for n in notes:
            n["song"] = " — ".join(x for x in (n.get("song_title"), n.get("song_artist")) if x)
        folder = Path(folder or self.settings.get("export_folder") or Path.home() / "Downloads")
        folder.mkdir(parents=True, exist_ok=True)
        safe = re.sub(r'[<>:"/\\|?*]', "_", deck["name"])
        path = folder / f"{safe}.apkg"
        kinds = json.loads(deck["kinds"] or "[]")
        progress = {(str(c["note_id"]), c["kind"]): c for c in self.store.q(
            "SELECT c.note_id, c.kind, c.fsrs, c.reps, c.suspended FROM cards c JOIN notes n ON n.id = c.note_id WHERE n.deck_id = ?", (id,))}
        export_apkg(deck["name"], id, notes, path, CLIPS,
                    lambda n: [c["kind"] for c in n["cards"] if c["suspended"] != 2] or kinds, vid.FRAMES,
                    progress=progress if with_progress else None)
        return {"path": str(path), "count": len(notes)}

    def import_preview(self, token):
        up = self.uploads.get(token)
        if not up:
            raise UserError("The file is gone. Pick it again.")
        try:
            data = read_apkg(up["path"], CLIPS)
        except ValueError as e:
            raise UserError(str(e))
        except Exception as e:
            raise UserError(f"Couldn't read this deck ({e}).")
        up["data"] = data
        models = []
        for mid, m in data["models"].items():
            notes = [n for n in data["notes"] if n["mid"] == mid]
            if not notes:
                continue
            models.append({"id": mid, "name": m["name"], "fields": m["fields"], "count": len(notes),
                           "sample": [[strip_html(f)[:80] for f in n["fields"]] for n in notes[:3]],
                           "mapping": guess_mapping(m["fields"])})
        text = " ".join(" ".join(n["fields"]) for n in data["notes"][:200])
        return {"name": up["name"], "models": models, "lang": languages.detect(text)}

    def import_commit(self, token, model_id, mapping, lang, deck_id=None, deck_name="", mark_known=False):
        up = self.uploads.get(token)
        if not up or "data" not in up:
            raise UserError("The file is gone. Pick it again.")
        if not deck_id:
            deck_id = self.create_deck(deck_name or Path(up["name"]).stem, lang)["id"]
        deck = self.store.one("SELECT * FROM decks WHERE id = ?", (deck_id,))
        kinds = json.loads(deck["kinds"] or "[]")
        media_map = up["data"]["media"]

        def field(n, role):
            i = mapping.get(role)
            return strip_html(n["fields"][int(i)]) if i not in (None, "", -1) and int(i) < len(n["fields"]) else ""

        added, lemmas = 0, []
        for n in up["data"]["notes"]:
            if n["mid"] != str(model_id):
                continue
            word = field(n, "word")
            if not word or self.store.one("SELECT id FROM notes WHERE deck_id = ? AND lemma = ?", (deck_id, word)):
                continue
            audio = ""
            for f in n["fields"]:
                snd = sound_of(f)
                if snd and snd in media_map:
                    audio = media_map[snd]
                    break
            nid = self.store.x("INSERT INTO notes(deck_id, lang, lemma, reading, meaning, pos, example, example_reading, "
                               "audio, tags, created, modified) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                               (deck_id, lang, word, field(n, "reading"), field(n, "meaning"), "", field(n, "example"), "",
                                audio, n["tags"], time.time(), time.time()))
            self._sync_cards(self.store.one("SELECT * FROM notes WHERE id = ?", (nid,)), kinds)
            lemmas.append(word)
            added += 1
        if mark_known and lemmas:
            self.store.set_vocab(lang, lemmas, "known")
        self.events.emit("decks")
        return {"added": added, "deck_id": deck_id}

    # ------------------------------------------------------------------ AnkiConnect
    def anki(self):
        return AnkiConnect(self.settings.get("anki_url") or "http://127.0.0.1:8765")

    def anki_status(self):
        try:
            v = self.anki()("version", _timeout=3)
            return {"ok": True, "version": v, "decks": self.anki()("deckNames")}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def anki_sync(self, id):
        """Sends new and changed words to Anki, brings back meanings edited in Anki, and marks words
        Anki already knows well (interval of N days or more) as known here."""
        a = self.anki()
        deck = self.store.one("SELECT * FROM decks WHERE id = ?", (id,))
        try:
            a.ensure_model()
            target = deck.get("anki_deck") or anki_deck_name(deck["name"])
            if target.startswith("Lyricards::"):
                target = self._anki_rename_deck(a, target, "Kashimochi::" + target[len("Lyricards::"):])
            a("createDeck", deck=target)
            self.store.x("UPDATE decks SET anki_deck = ? WHERE id = ?", (target, id))
            notes = self.deck_notes(id)
            sent = updated = pulled = 0
            # Anki side first: edits made there win when our copy didn't change since the last sync
            linked = [n for n in notes if n.get("anki_id")]
            info = {i["noteId"]: i for i in (a("notesInfo", notes=[n["anki_id"] for n in linked]) if linked else []) if i}
            for n in linked:
                i = info.get(n["anki_id"])
                if not i:
                    self.store.x("UPDATE notes SET anki_id = NULL WHERE id = ?", (n["id"],))
                    n["anki_id"] = None
                    continue
                f = {k: v["value"] for k, v in i["fields"].items()}
                anki_mod = i.get("mod", 0)
                if n["modified"] <= (n["anki_mod"] or 0) and anki_mod > (n["anki_mod"] or 0):
                    self.store.x("UPDATE notes SET meaning = ?, reading = ?, anki_mod = ?, modified = ? WHERE id = ?",
                                 (strip_html(f.get("Meaning", n["meaning"])), strip_html(f.get("Reading", n["reading"])),
                                  anki_mod, anki_mod, n["id"]))
                    pulled += 1
                elif n["modified"] > (n["anki_mod"] or 0):
                    audio = a.store_media(CLIPS / n["audio"]) if n.get("audio") and (CLIPS / n["audio"]).exists() else ""
                    image = a.store_media(vid.FRAMES / n["image"]) if n.get("image") and (vid.FRAMES / n["image"]).exists() else ""
                    a("updateNoteFields", note={"id": n["anki_id"], "fields": note_fields(
                        n, [c["kind"] for c in n["cards"] if c["suspended"] != 2], audio, song_label(n), image)})
                    self.store.x("UPDATE notes SET anki_mod = ? WHERE id = ?", (time.time() + 1, n["id"]))
                    updated += 1
            for n in notes:
                if n.get("anki_id"):
                    continue
                audio = a.store_media(CLIPS / n["audio"]) if n.get("audio") and (CLIPS / n["audio"]).exists() else ""
                image = a.store_media(vid.FRAMES / n["image"]) if n.get("image") and (vid.FRAMES / n["image"]).exists() else ""
                fields = note_fields(n, [c["kind"] for c in n["cards"] if c["suspended"] != 2], audio, song_label(n), image)
                try:
                    nid = a("addNote", note={"deckName": target, "modelName": a.model, "fields": fields,
                                             "tags": ["kashimochi"] + (n.get("tags") or "").split(),
                                             "options": {"allowDuplicate": False}})
                except RuntimeError as e:
                    if "duplicate" not in str(e).lower():
                        raise
                    found = a("findNotes", query=f'"deck:{target}" "LyricardsId:{n["id"]}"')
                    nid = found[0] if found else None
                if nid:
                    self.store.x("UPDATE notes SET anki_id = ?, anki_mod = ? WHERE id = ?", (nid, time.time() + 1, n["id"]))
                    sent += 1
            known = self._anki_known(a, f'"deck:{target}"', deck["lang"], field="Word")
            return {"sent": sent, "updated": updated, "pulled": pulled, "known": known, "deck": target}
        except (ConnectionError, RuntimeError) as e:
            raise UserError(str(e))

    def _anki_rename_deck(self, a, old, new):
        """A deck synced under the former name (Lyricards::…) moved to Kashimochi::…, with its cards and their
        reviews; the old deck (and the Lyricards parent, once empty) removed. On any trouble, the old one stays used."""
        try:
            a("createDeck", deck=new)
            cids = a("findCards", query=f'"deck:{old}" -"deck:{old}::*"')
            if cids:
                a("changeDeck", cards=cids, deck=new)
                nids = list({c["note"] for c in a("cardsInfo", cards=cids)})
                try:
                    a("replaceTags", notes=nids, tag_to_replace="lyricards", replace_with_tag="kashimochi")
                except RuntimeError:
                    pass
            names = a("deckNames")
            if not a("findCards", query=f'"deck:{old}"') and not any(d.startswith(old + "::") for d in names):
                a("deleteDecks", decks=[old], cardsToo=True)
            names = a("deckNames")
            if "Lyricards" in names and not any(d.startswith("Lyricards::") for d in names) and not a("findCards", query='"deck:Lyricards"'):
                a("deleteDecks", decks=["Lyricards"], cardsToo=True)
            return new
        except RuntimeError as e:
            print("anki: couldn't move the deck to its new name:", e)
            return old

    def _anki_known(self, a, query, lang, field):
        days = int(self.settings.get("anki_known_days") or 21)
        cids = a("findCards", query=f"{query} prop:ivl>={days}")
        if not cids:
            return 0
        nids = list({c["note"] for c in a("cardsInfo", cards=cids)})
        words = []
        for i in a("notesInfo", notes=nids):
            f = i.get("fields", {})
            name = field if field in f else (list(f)[0] if f else None)
            if name:
                words.append(strip_html(f[name]["value"]))
        words = [w for w in words if w]
        self.store.set_vocab(lang, words, "known")
        return len(words)

    def anki_deck_fields(self, deck):
        a = self.anki()
        try:
            nids = a("findNotes", query=f'"deck:{deck}"')
            if not nids:
                return {"count": 0, "models": []}
            infos = a("notesInfo", notes=nids[:2000])
        except (ConnectionError, RuntimeError) as e:
            raise UserError(str(e))
        models = {}
        for i in infos:
            m = models.setdefault(i["modelName"], {"name": i["modelName"], "fields": list(i["fields"]), "count": 0, "sample": []})
            m["count"] += 1
            if len(m["sample"]) < 3:
                m["sample"].append([strip_html(i["fields"][f]["value"])[:80] for f in m["fields"]])
        for m in models.values():
            m["mapping"] = guess_mapping(m["fields"])
            m["id"] = m["name"]
        text = " ".join(strip_html(v["value"]) for i in infos[:100] for v in i["fields"].values())
        return {"count": len(nids), "models": list(models.values()), "lang": languages.detect(text)}

    def anki_import(self, deck, model, mapping, lang, mode="known", target_deck_id=None):
        """mode 'known': only mark the words as known here. mode 'cards': also copy them into a deck."""
        a = self.anki()
        try:
            nids = a("findNotes", query=f'"deck:{deck}" "note:{model}"')
            infos = a("notesInfo", notes=nids)
        except (ConnectionError, RuntimeError) as e:
            raise UserError(str(e))
        names = None
        words, added = [], 0
        if mode == "cards" and not target_deck_id:
            target_deck_id = self.create_deck(deck.split("::")[-1], lang)["id"]
        kinds = json.loads((self.store.one("SELECT kinds FROM decks WHERE id = ?", (target_deck_id,)) or {"kinds": "[]"})["kinds"] or "[]")
        for i in infos:
            names = names or list(i["fields"])

            def get(role):
                idx = mapping.get(role)
                return strip_html(i["fields"][names[int(idx)]]["value"]) if idx not in (None, "", -1) and int(idx) < len(names) else ""
            w = get("word")
            if not w:
                continue
            words.append(w)
            if mode == "cards" and not self.store.one("SELECT id FROM notes WHERE deck_id = ? AND lemma = ?", (target_deck_id, w)):
                nid = self.store.x("INSERT INTO notes(deck_id, lang, lemma, reading, meaning, example, created, modified) "
                                   "VALUES(?,?,?,?,?,?,?,?)", (target_deck_id, lang, w, get("reading"), get("meaning"),
                                                              get("example"), time.time(), time.time()))
                self._sync_cards(self.store.one("SELECT * FROM notes WHERE id = ?", (nid,)), kinds)
                added += 1
        if mode == "known":
            self.store.set_vocab(lang, words, "known")
        self.events.emit("decks")
        self.events.emit("vocab", lang=lang)
        return {"words": len(words), "added": added}

    # ------------------------------------------------------------------ extra dictionaries
    def dict_download(self, lang):
        """Downloads the Wiktionary dictionary for a language (kaikki-to-yomitan) and builds it."""
        import yomitan
        if getattr(self, "_dict_busy", False):
            raise UserError("A dictionary is already being set up.")
        self._dict_busy = True

        def work():
            zpath = Path(tempfile.gettempdir()) / f"lyricards-{lang}-dict.zip"
            try:
                rep = lambda f, t: self.events.emit("dict", lang=lang, progress=f, step=t)  # noqa: E731
                t0 = time.time()
                def dl(f, t):
                    spent = time.time() - t0
                    left = spent * (1 - f) / f if f > 0.03 and spent > 2 else -1
                    rep(f * 0.6, t + (f" — about {eta_words(left)} left" if left >= 0 else ""))
                yomitan.download(yomitan.WIKTIONARY.format(code=lang), zpath, dl)
                EXTRA_DICTS.mkdir(parents=True, exist_ok=True)
                n = yomitan.build(zpath, EXTRA_DICTS / f"{lang}-extra.db", lambda f, t: rep(0.6 + f * 0.4, t))
                self.events.emit("dict", lang=lang, done=True, step=f"Wiktionary dictionary ready: {n:,} entries.")
            except Exception as e:
                self.events.emit("dict", lang=lang, error=True, step=f"Couldn't set up the dictionary: {e}")
            finally:
                zpath.unlink(missing_ok=True)
                self._dict_busy = False
        threading.Thread(target=work, daemon=True).start()
        return True

    def dict_import(self, token, lang):
        import yomitan
        up = self.uploads.get(token)
        if not up:
            raise UserError("The file is gone. Pick it again.")
        EXTRA_DICTS.mkdir(parents=True, exist_ok=True)
        try:
            n = yomitan.build(up["path"], EXTRA_DICTS / f"{lang}-extra.db")
        except (ValueError, KeyError) as e:
            raise UserError(f"Couldn't read this dictionary: {e}")
        except Exception as e:
            raise UserError(f"Couldn't read this dictionary (is it a Yomitan .zip?): {e}")
        return {"entries": n}

    def dict_remove(self, lang):
        p = EXTRA_DICTS / f"{lang}-extra.db"
        L = languages.get(lang, DICTS)
        ex = getattr(L._local, "extra", None)
        if ex is not None:
            ex.close()
            L._local.extra = None
            L._local.extra_stamp = None
        p.unlink(missing_ok=True)
        return True

    # ------------------------------------------------------------------ video clips
    def _source(self, sid):
        r = self.store.one("SELECT * FROM sources WHERE id = ?", (sid,))
        if not r:
            raise UserError("This video source is gone. Open it again.")
        for k in ("subs", "audio", "extra"):
            r[k] = json.loads(r[k] or "[]" if k != "extra" else r[k] or "{}")
        return r

    def _save_source(self, sid, **f):
        for k in ("subs", "audio", "extra"):
            if k in f and not isinstance(f[k], str):
                f[k] = json.dumps(f[k], ensure_ascii=False)
        if not self.store.one("SELECT id FROM sources WHERE id = ?", (sid,)):
            self.store.x("INSERT INTO sources(id, created) VALUES(?, ?)", (sid, time.time()))
        cols = ", ".join(f"{k} = ?" for k in f)
        self.store.x(f"UPDATE sources SET {cols} WHERE id = ?", (*f.values(), sid))

    def _src_progress(self, sid, step, frac=None, eta=None):
        live = self.live.setdefault("src:" + sid, {"started": time.time()})
        live.update(step=step, progress=frac, eta=eta if eta is not None and eta >= 0 else None, at=time.time())
        self._save_source(sid, step=step)
        self.events.emit("source", id=sid, status="working", **live)

    def source_open(self, kind, ref):
        """Starts getting a video ready to cut clips from. kind: link or file."""
        ref = (ref or "").strip().strip('"')
        if kind == "link" and not re.match(r"^https?://", ref):
            raise UserError("Paste a link that starts with http:// or https://")
        if kind == "file" and not Path(ref).is_file():
            raise UserError("That file doesn't exist.")
        sid = "src-" + secrets.token_hex(5)
        self._save_source(sid, kind=kind, ref=ref, title=Path(ref).stem if kind == "file" else ref, status="working",
                          step="Starting...", subs=[], audio=[], extra={})
        self.jobs.put(("source", sid, {}))
        return {"id": sid}

    def source(self, id):
        r = self._source(id)
        r["live"] = self.live.get("src:" + id)
        if r.get("preview"):
            r["preview_url"] = self._media_url(r["preview"])
        return r

    def _media_url(self, path):
        p = Path(path)
        if p.parent == vid.SOURCES:
            return f"/media/sources/{urllib.parse.quote(p.name)}"
        tok = self.local_tokens.get(str(p))
        if not tok:
            tok = secrets.token_hex(8)
            self.local_tokens[str(p)] = tok
            self.local_files[tok] = str(p)
        return f"/media/local/{tok}{p.suffix.lower()}"

    def _job_source(self, sid):
        r = self._source(sid)
        try:
            if r["kind"] == "link":
                self._src_progress(sid, "Reading the link...")
                info = vid.link_info(r["ref"])
                subs = vid.link_sub_choices(info)
                self._save_source(sid, title=info.get("title") or r["ref"], duration=info.get("duration") or 0, subs=subs,
                                  extra={"url": info.get("webpage_url") or r["ref"], "thumb": info.get("thumbnail", ""),
                                         "language": info.get("language") or ""})
                self._src_progress(sid, "Downloading a preview to pick from...", 0)
                try:
                    path = vid.download_link_preview(r["ref"], sid, lambda f, eta: self._src_progress(
                        sid, "Downloading a preview to pick from...", f, eta), lambda p: self.active.__setitem__("src:" + sid, p))
                finally:
                    self.active.pop("src:" + sid, None)
                p = Path(path) if Path(path).is_absolute() else vid.SOURCES / Path(path).name
                self._save_source(sid, preview=str(p), playable=1)
            elif r["kind"] == "file":
                self._src_progress(sid, "Reading the file...")
                info = vid.probe(r["ref"])
                subs = vid.sidecar_subs(r["ref"]) + [
                    {"kind": "embedded", "n": x["n"], "lang": x["lang"], "label": f"Built in: {x['lang'] or 'unknown'} ({x['codec']})",
                     "auto": False} for x in info["subs"] if x["text"]]
                ext = Path(r["ref"]).suffix.lower()
                playable = ext in vid.PLAYABLE and info["video"] and info["video"][0]["codec"] in ("h264", "vp9", "av1", "vp8")
                self._save_source(sid, duration=info["duration"], subs=subs, audio=info["audio"],
                                  preview=r["ref"] if playable else "", playable=1 if playable else 0)
            self._save_source(sid, status="ready", step="")
            self.live.pop("src:" + sid, None)
            self.events.emit("source", id=sid, status="ready")
        except (UserError, media.MediaError) as e:
            self._save_source(sid, status="failed", error=str(e), step="")
            self.events.emit("source", id=sid, status="failed", error=str(e))
        except Exception as e:
            traceback.print_exc()
            self._save_source(sid, status="failed", error=f"Something went wrong: {e}", step="")
            self.events.emit("source", id=sid, status="failed", error=str(e))

    def source_proxy(self, id):
        """The window can't play this file as it is: make a light copy to pick the parts from."""
        self._save_source(id, status="working", step="Making a preview...")
        self.jobs.put(("proxy", id, {}))
        return True

    def _job_proxy(self, sid):
        r = self._source(sid)
        src = r["ref"]
        vid.SOURCES.mkdir(parents=True, exist_ok=True)
        dest = vid.SOURCES / f"{sid}-preview.mp4"
        try:
            vid.make_preview(src, dest, lambda f, eta: self._src_progress(sid, "Making a preview to pick from...", f, eta),
                             lambda p: self.active.__setitem__("src:" + sid, p))
            self._save_source(sid, preview=str(dest), playable=1, status="ready", step="")
            self.events.emit("source", id=sid, status="ready")
        except Exception as e:
            self._save_source(sid, status="failed", error=str(e), step="")
            self.events.emit("source", id=sid, status="failed", error=str(e))
        finally:
            self.active.pop("src:" + sid, None)
            self.live.pop("src:" + sid, None)

    def source_cancel(self, id):
        p = self.active.get("src:" + id)
        if p:
            p.kill()
        return True

    def make_clips(self, source_id, clips, lang="auto", target_sub="auto", english_sub="auto", audio_track=0):
        """One library entry per clip; each is cut, then gets subtitles or a transcription."""
        r = self._source(source_id)
        if not clips:
            raise UserError("Mark at least one part with In and Out first.")
        ids = []
        for i, c in enumerate(clips):
            a, b = float(c["start"]), float(c["end"])
            if b - a < 1:
                raise UserError("A clip needs to be at least a second long.")
            cid = f"clip-{secrets.token_hex(5)}"
            title = (c.get("title") or "").strip() or f"{r['title']} ({fmt_clock(a)}–{fmt_clock(b)})"
            self.store.save_song(cid, url=r["ref"] if r["kind"] != "file" else "", title=title, artist=r["title"],
                                 lang=lang, duration=b - a, status="queued", step="Waiting to be cut...", kind="video",
                                 source_id=source_id, clip_start=a, clip_end=b, source_title=r["title"])
            self.jobs.put(("clip", cid, {"target_sub": target_sub, "english_sub": english_sub, "audio_track": audio_track}))
            ids.append(cid)
        self.events.emit("songs")
        return {"ids": ids}

    def _choose_sub(self, subs, lang, choice, english=False):
        if choice == "none":
            return None
        if choice not in (None, "", "auto"):
            return next((x for i, x in enumerate(subs) if str(i) == str(choice)), None)
        want = "en" if english else lang
        found = [x for x in subs if x["lang"] == want]
        human = [x for x in found if not x.get("auto")]
        if human:
            return human[0]
        # automatic English is the site's translation (useful); automatic target-language captions are skipped
        return found[0] if found and english else None

    def _sub_cues(self, r, sub):
        tmp = vid.SOURCES / f"{r['id']}-sub-{secrets.token_hex(3)}.srt"
        vid.SOURCES.mkdir(parents=True, exist_ok=True)
        try:
            if sub["kind"] == "link":
                got = vid.download_link_subs(r["extra"].get("url") or r["ref"], r["id"], [sub])
                if not got:
                    return []
                return vid.parse_subs(Path(got[0]["path"]).read_text(encoding="utf-8", errors="replace"))
            if sub["kind"] == "file":
                raw = Path(sub["path"]).read_bytes()
                for enc in ("utf-8-sig", "utf-16", "cp949", "shift_jis", "gb18030"):
                    try:
                        return vid.parse_subs(raw.decode(enc))
                    except UnicodeDecodeError:
                        continue
                return vid.parse_subs(raw.decode("utf-8", "replace"))
            if sub["kind"] == "embedded":
                vid.extract_embedded(r["ref"], sub["n"], tmp)
                return vid.parse_subs(tmp.read_text(encoding="utf-8", errors="replace"))
        except Exception:
            traceback.print_exc()
            return []
        finally:
            tmp.unlink(missing_ok=True)
        return []

    def _job_clip(self, cid, opts):
        s = self.store.song(cid)
        if not s or s.get("status") == "stopped":
            return
        r = self._source(s["source_id"])
        a, b = s["clip_start"], s["clip_end"]
        vid.VIDEOS.mkdir(parents=True, exist_ok=True)
        AUDIO.mkdir(parents=True, exist_ok=True)
        dest = vid.VIDEOS / f"{cid}.mp4"
        height = int(self.settings.get("video_quality") or 720)
        self.store.save_song(cid, status="working")
        prog = lambda f, eta: self.progress(cid, "Cutting the clip...", 0.02 + 0.18 * f, eta)  # noqa: E731
        reg = lambda p: self.active.__setitem__(cid, p)  # noqa: E731
        self.progress(cid, "Cutting the clip...", 0.02)
        try:
            if r["kind"] == "link":
                vid.cut_link(r["extra"].get("url") or r["ref"], a, b, dest, height, prog, reg)
            else:
                vid.cut_file(r["ref"], a, b, dest, height, prog, reg, int(opts.get("audio_track") or 0))
        finally:
            self.active.pop(cid, None)
        if cid in self.stopped:
            return
        audio = AUDIO / f"{cid}.m4a"
        vid.extract_audio(dest, audio)
        COVERS.mkdir(parents=True, exist_ok=True)
        thumb = vid.frame(dest, (b - a) * 0.3, COVERS / f"{cid}.jpg")
        self.store.save_song(cid, video=dest.name, audio=audio.name, thumb=Path(thumb).name if thumb else "")
        lang = s.get("lang")
        if lang not in languages.LANGUAGES:
            lang = vid.norm_lang(r["extra"].get("language", "")) if r["kind"] == "link" else ""
            if lang not in languages.LANGUAGES:
                aud = next((x["lang"] for x in r.get("audio") or [] if x["lang"] in languages.LANGUAGES), "")
                lang = aud or "auto"
            self.store.save_song(cid, lang=lang)
        # English line by line (from subtitles), when there are some
        en = self._choose_sub(r["subs"], lang, opts.get("english_sub"), english=True)
        if en:
            self.progress(cid, "Getting the English subtitles...", 0.2)
            cues = vid.window(self._sub_cues(r, en), a, b)
            if cues:
                label = "English subtitles" + (" (machine translation)" if en.get("auto") else "")
                self.store.x("INSERT OR REPLACE INTO translations VALUES(?,?,?)", (cid, json.dumps(cues, ensure_ascii=False), label))
        # the words: people-made subtitles in the language if there are some, else Whisper
        target = self._choose_sub(r["subs"], lang, opts.get("target_sub")) if self.settings.get("prefer_subs") or \
            opts.get("target_sub") not in (None, "", "auto") else None
        if target and lang in languages.LANGUAGES:
            self.progress(cid, "Reading the subtitles...", 0.22)
            cues = vid.window(self._sub_cues(r, target), a, b)
            if cues:
                self.store.save_lines(cid, [{"start": c["start"], "end": c["end"], "text": c["text"]} for c in cues])
                self.store.save_song(cid, lyrics_source=f"Subtitles ({target['label']})")
                self.analyze(cid)
                self.store.save_song(cid, status="ready", step="", error="")
                self._done(cid)
                threading.Thread(target=self._auto_translate, args=(cid,), daemon=True).start()
                self.events.emit("song", id=cid, status="ready")
                self.events.emit("songs")
                return
        self._queue_transcription(cid, None)

    def recent_sources(self):
        rows = self.store.q("SELECT id, kind, ref, title, duration, status FROM sources WHERE status = 'ready' "
                            "ORDER BY created DESC LIMIT 12")
        return rows

    def pick_file(self):
        f = self.hooks.get("pick_file")
        return f() if f else ""

    def line_frame(self, song_id, idx):
        """Still picture from the middle of a line (for cards)."""
        s = self.store.song(song_id)
        line = self.store.one("SELECT start, end FROM lines WHERE song_id = ? AND idx = ?", (song_id, idx))
        if not s or not s.get("video") or not line or line["start"] is None:
            return ""
        name = f"{song_id}-{idx}.jpg"
        if not (vid.FRAMES / name).exists():
            vid.frame(vid.VIDEOS / s["video"], (line["start"] + line["end"]) / 2, vid.FRAMES / name)
        return name if (vid.FRAMES / name).exists() else ""

    # ------------------------------------------------------------------ translations
    # choices: "subs" (the clip's own English subtitles), "deepl:EN-US|EN-GB|FR", "ms:en|fr", "llm:en|fr", "off"
    PROVIDERS = {"deepl": "DeepL", "ms": "Microsoft", "llm": "Local AI"}

    def _mt_key(self, choice):
        """How a translation is filed in the saved translations (the local AI's model is part of it)."""
        if choice.startswith("deepl:"):
            return choice[6:]
        if choice.startswith("llm:"):
            return f"{choice}:{self.settings.get('llm_model') or 'qwen3:8b'}"
        return choice

    def _choice_label(self, choice):
        if choice.startswith("deepl:"):
            return f"DeepL → {DEEPL_TARGETS.get(choice[6:], choice[6:])}"
        p, _, t = choice.partition(":")
        name = bases.BASES.get(t, t)
        if p == "llm":
            return f"Local AI → {name}"
        return f"{self.PROVIDERS.get(p, p)} → {name}"

    def _default_target(self):
        prov, base = self.settings.get("tr_default") or "deepl", bases.base_of(self.settings)
        if prov == "deepl":
            uk = base == "en" and self.settings.get("deepl_target") == "EN-GB"
            return f"deepl:{'EN-GB' if uk else bases.DEEPL[base]}"
        return f"{prov}:{base}"

    def _default_choice(self, s):
        if self.store.one("SELECT 1 FROM translations WHERE song_id = ?", (s["id"],)):
            return "subs"
        texts = [l["text"] for l in self.store.lines(s["id"])]
        if texts:
            row = self.store.one("SELECT target FROM mt WHERE src = ? LIMIT 1", (texts[0],))
            if row:  # translated earlier with some service: show that
                t = row["target"]
                return f"deepl:{t}" if t in DEEPL_TARGETS else (t.rsplit(":", 2)[0] if t.startswith("llm:") and t.count(":") >= 2 else t)
        return "off"

    def _shown(self, s):
        """The translations shown for a song (one or two choices), from tr_shown, or the older single tr_choice."""
        try:
            got = [c for c in json.loads(s.get("tr_shown") or "[]") if c and c != "off"][:2]
        except ValueError:
            got = []
        if got:
            return got
        c = s.get("tr_choice") or self._default_choice(s)
        return [] if c == "off" else [c]

    def _tr_providers(self):
        """The translation services set up here (the others aren't offered)."""
        st, out = self.settings, []
        if oe.installed() or st.get("llm_url") or self._ai_available():
            out.append({"id": "llm", "label": "Local AI"})
        if st.get("deepl_key"):
            out.append({"id": "deepl", "label": "DeepL"})
        if st.get("ms_key"):
            out.append({"id": "ms", "label": "Microsoft"})
        return out

    def _choice_for(self, prov, lang):
        if prov == "deepl":
            uk = lang == "en" and self.settings.get("deepl_target") == "EN-GB"
            return f"deepl:{'EN-GB' if uk else bases.DEEPL[lang]}"
        return f"{prov}:{lang}"

    def _tr_available(self, s, lines):
        """The translations this song has in full: [{id, label, lang}] (its subtitles' too)."""
        out = []
        tr = self.store.one("SELECT label FROM translations WHERE song_id = ?", (s["id"],))
        if tr:
            out.append({"id": "subs", "label": tr["label"], "lang": ""})
        texts = list(dict.fromkeys(l["text"] for l in lines if l["text"].strip()))
        if not texts:
            return out
        rows = self.store.q(f"SELECT target, COUNT(DISTINCT src) AS n FROM mt WHERE src IN ({','.join('?' * len(texts))}) "
                            "GROUP BY target", tuple(texts))
        model = self.settings.get("llm_model") or "qwen3:8b"
        for r in rows:
            if r["n"] < len(texts) * 0.9:
                continue
            t = r["target"]
            if t in DEEPL_TARGETS:
                choice = f"deepl:{t}"
            elif t.startswith("llm:"):
                if not t.endswith(":" + model):
                    continue
                choice = ":".join(t.split(":")[:2])
            else:
                choice = t
            out.append({"id": choice, "label": self._choice_label(choice), "lang": bases.target_code(choice)})
        return out

    def translate_song(self, id, langs, provider=None):
        """Translates the song into each of these languages (the base ones) with one service, then shows the first
        one or two of them."""
        s = self.store.song(id)
        if not s:
            raise UserError("This song isn't in the library anymore.")
        provs = [p["id"] for p in self._tr_providers()]
        prov = provider if provider in provs else (provs[0] if provs else None)
        if not prov:
            raise UserError("Set up a translation service first (Settings › Translations).")
        langs = [l for l in langs if l in bases.BASES]
        if not langs:
            raise UserError("Pick a language to translate into.")
        done = []
        for lang in langs:
            choice = self._choice_for(prov, lang)
            self._fill(s, choice)
            done.append(choice)
        shown = (done + [c for c in self._shown(s) if c not in done])[:2]
        self.store.save_song(id, tr_shown=json.dumps(shown), tr_choice=shown[0])
        return self.song(id)

    def set_shown(self, id, choices):
        """The translations shown under the lyrics: none, one or two of those the song has."""
        s = self.store.song(id)
        if not s:
            raise UserError("This song isn't in the library anymore.")
        have = {x["id"] for x in self._tr_available(s, self.store.lines(id))}
        shown = [c for c in choices if c in have][:2]
        self.store.save_song(id, tr_shown=json.dumps(shown), tr_choice=shown[0] if shown else "off")
        return self.song(id)

    def _line_translations(self, s, lines):
        """(choice, label, one translation per line) for the song's chosen translation."""
        choice = s.get("tr_choice") or self._default_choice(s)
        if choice == "subs":
            tr = self.store.one("SELECT cues, label FROM translations WHERE song_id = ?", (s["id"],))
            if tr:
                return choice, tr["label"], vid.translations_for(lines, json.loads(tr["cues"]))
            choice = "off"
        if choice != "off":
            key = self._mt_key(choice)
            got = {r["src"]: r["text"] for r in self.store.q(
                f"SELECT src, text FROM mt WHERE target = ? AND src IN ({','.join('?' * len(lines))})",
                (key, *[l["text"] for l in lines]))} if lines else {}
            return choice, self._choice_label(choice), [got.get(l["text"], "") for l in lines]
        return "off", "", ["" for _ in lines]

    def set_translation(self, id, choice):
        """Picks the song's translation; lines not translated yet are translated now."""
        s = self.store.song(id)
        if choice not in ("subs", "off"):
            self._fill(s, choice)
        self.store.save_song(id, tr_choice=choice, tr_shown=json.dumps([] if choice == "off" else [choice]))
        return self.song(id)

    def _fill(self, s, choice):
        lines = [l["text"] for l in self.store.lines(s["id"])]
        key = self._mt_key(choice)
        have = {r["src"] for r in self.store.q(f"SELECT src FROM mt WHERE target = ? AND src IN ({','.join('?' * len(lines))})",
                                               (key, *lines))} if lines else set()
        todo = list(dict.fromkeys(t for t in lines if t not in have))
        if not todo:
            return 0
        prov, _, target = choice.partition(":")
        st = self.settings
        try:
            if prov == "deepl":
                out = DeepL(st.get("deepl_key")).translate(todo, s.get("lang"), target, context="\n".join(lines))
            elif prov == "ms":
                out = Microsoft(st.get("ms_key"), st.get("ms_region")).translate(todo, s.get("lang"), target)
            elif prov == "llm":
                self.events.emit("song", id=s["id"], status="translating", step="The local AI is translating...")
                # every line in order (not only the new ones): sentences run over lines, and the AI needs them whole
                full = self._llm().translate(
                    lines, s.get("lang"), target, context="\n".join(lines), kind="video" if s.get("kind") == "video" else "song")
                first = {}
                for a, b in zip(lines, full):
                    first.setdefault(a, b)
                out = [first.get(t, "") for t in todo]
            else:
                raise UserError("Unknown translation service.")
        except (DeepLError, TranslateError) as e:
            raise UserError(str(e))
        self.store.many("INSERT OR REPLACE INTO mt VALUES(?,?,?)", [(key, a, b) for a, b in zip(todo, out) if b])
        return sum(len(t) for t in todo)

    def deepl_usage(self):
        try:
            return {"ok": True, **DeepL(self.settings.get("deepl_key")).usage()}
        except DeepLError as e:
            return {"ok": False, "error": str(e)}

    def ms_test(self):
        try:
            text = Microsoft(self.settings.get("ms_key"), self.settings.get("ms_region")).test()
            return {"ok": True, "sample": text}
        except TranslateError as e:
            return {"ok": False, "error": str(e)}

    def _llm(self, start=True):
        """The local AI to translate with: the built-in one (started if needed) when it's installed, otherwise an
        Ollama installed on this computer (or the address set in the settings)."""
        url = self.settings.get("llm_url") or "http://127.0.0.1:11434"
        if oe.installed() and url == "http://127.0.0.1:11434":
            if start:
                try:
                    url = self.engine.start()
                except oe.EngineError as e:
                    raise TranslateError(str(e))
            else:
                url = oe.URL
        return LocalLLM(url, self.settings.get("llm_model"))

    def llm_status(self):
        try:
            st = self._llm().status()
        except TranslateError as e:
            st = {"running": False, "error": str(e), "models": []}
        st["busy"] = getattr(self, "_llm_busy", False)
        st["builtin"] = oe.installed()
        st["can_builtin"] = self._builtin_ok()
        return st

    @staticmethod
    def _builtin_ok():
        """Windows, and the main Mac build (Ollama's Mac engine needs a recent macOS: older Macs install it themselves)."""
        return oe.supported() and _FLAVOUR not in ("mac-intel", "mac-legacy")

    def llm_install(self):
        """Sets up the built-in local AI in the background: the engine (about 1.7 GB on Windows), then the model."""
        if getattr(self, "_llm_busy", False):
            return True
        if not self._builtin_ok():
            raise UserError("The built-in local AI isn't available on this computer: install Ollama from ollama.com instead.")
        self._llm_busy = True

        def work():
            emit = lambda f, text, eta=-1: self.events.emit("llm", progress=f, step=text, eta=eta)  # noqa: E731
            try:
                if not oe.installed():
                    self.engine.install(lambda f, text, eta: emit(0.5 * f, text, eta))
                emit(0.5, "Starting the local AI…")
                url = self.engine.start()
                llm = LocalLLM(url, self.settings.get("llm_model"))
                if not llm.status().get("has_model"):
                    llm.pull(lambda f, text, eta: emit(0.5 + 0.5 * f, text, eta))
                self.events.emit("llm", done=True, step="The local AI is ready: translations work offline now.")
            except (oe.EngineError, TranslateError) as e:
                self.events.emit("llm", error=True, step=str(e))
            except Exception as e:
                traceback.print_exc()
                self.events.emit("llm", error=True, step=f"Couldn't set up the local AI: {e}")
            finally:
                self._llm_busy = False
        threading.Thread(target=work, daemon=True).start()
        return True

    def llm_remove(self):
        """Removes the built-in local AI and its models (an Ollama installed separately stays)."""
        if getattr(self, "_llm_busy", False):
            raise UserError("Wait until the download is done.")
        self.engine.remove()
        return True

    def llm_pull(self):
        if getattr(self, "_llm_busy", False):
            return True
        self._llm_busy = True

        def work():
            try:
                self._llm().pull(
                    lambda f, text, eta: self.events.emit("llm", progress=f, step=text, eta=eta))
                self.events.emit("llm", done=True, step="The model is ready.")
            except TranslateError as e:
                self.events.emit("llm", error=True, step=str(e))
            except Exception as e:
                self.events.emit("llm", error=True, step=f"Couldn't download the model: {e}")
            finally:
                self._llm_busy = False
        threading.Thread(target=work, daemon=True).start()
        return True

    def _auto_translate(self, sid):
        """New songs and clips get translated right away when that's turned on."""
        st = self.settings
        prov = st.get("tr_default") or "deepl"
        if not st.get("deepl_auto") or (prov == "deepl" and not st.get("deepl_key")) or (prov == "ms" and not st.get("ms_key")):
            return
        s = self.store.song(sid)
        if not s or self.store.one("SELECT 1 FROM translations WHERE song_id = ?", (sid,)):
            return
        if bases.SAME.get(bases.base_of(st)) == s.get("lang"):  # already in the language learnt from
            return
        choice = self._default_target()
        try:
            self._fill(s, choice)
            self.store.save_song(sid, tr_choice=choice)
            self.events.emit("song", id=sid, status="translated")
        except UserError:
            traceback.print_exc()

    # ------------------------------------------------------------------ graphics card
    def gpu_status(self):
        ready = any(GPU_LIBS.glob("nvidia/cublas/bin/*.dll")) and any(GPU_LIBS.glob("nvidia/cudnn/bin/*.dll"))
        vocals = ready and (GPU_LIBS / "ort" / "onnxruntime").exists() and any(GPU_LIBS.glob("nvidia/cufft/bin/*.dll"))
        nvidia = os.name == "nt" and (bool(shutil.which("nvidia-smi")) or Path(r"C:\Windows\System32\nvidia-smi.exe").exists())
        return {"nvidia": nvidia, "ready": ready, "vocals_gpu": vocals, "busy": getattr(self, "_gpu_busy", False)}

    def install_gpu(self):
        if getattr(self, "_gpu_busy", False):
            return True
        self._gpu_busy = True
        threading.Thread(target=self._job_gpu, daemon=True).start()
        return True

    def _job_gpu(self):
        try:
            GPU_LIBS.mkdir(parents=True, exist_ok=True)
            self.events.emit("gpu", step="Downloading graphics card support (about 1 GB)...")
            pip = [python(), "-m", "pip", "install", "--no-input", "--disable-pip-version-check"]
            # transcription (CTranslate2): cuBLAS and cuDNN; clean vocals (onnxruntime, CUDA 12 build) adds the
            # CUDA runtime and cuFFT, and its own onnxruntime kept apart from the app's
            for args in (pip + ["--target", str(GPU_LIBS), "--upgrade", "nvidia-cublas-cu12", "nvidia-cudnn-cu12==9.*",
                                "nvidia-cuda-runtime-cu12", "nvidia-cufft-cu12"],
                         pip + ["--target", str(GPU_LIBS / "ort"), "--upgrade", "--no-deps", ORT_GPU]):
                p = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                                     errors="replace", env=env(), creationflags=NO_WINDOW)
                tail = []
                for line in p.stdout:
                    line = line.strip()
                    if line:
                        tail.append(line)
                        if line.startswith(("Collecting", "Downloading", "Installing")):
                            self.events.emit("gpu", step=line[:120])
                if p.wait() != 0:
                    raise RuntimeError(tail[-1] if tail else "pip failed")
            self.events.emit("gpu", step="Graphics card support is ready.", done=True)
        except Exception as e:
            self.events.emit("gpu", step=f"Couldn't set up the graphics card: {e}", error=True)
        finally:
            self._gpu_busy = False

    # ------------------------------------------------------------------ first run, updates, problem reports
    def _first_run(self):
        """Choices made in the installer (app language, speech model) arrive in data/install.json."""
        f = DATA / "install.json"
        if f.exists():
            try:
                got = json.loads(f.read_text(encoding="utf-8"))
                self.settings.update({k: v for k, v in got.items() if k in ("ui_lang", "model") and v})
            except Exception:
                traceback.print_exc()
            f.unlink(missing_ok=True)
        if sys.platform == "darwin" and not self.settings.get("setup_done") and not self.settings.get("ui_lang_set"):
            self.settings.update({"ui_lang": mac_ui_lang(), "ui_lang_set": True})  # there's no installer to ask on a Mac
        def fill_parts():  # cards already in the new format: note contractions (날 = 나 + 를, 忘れちゃう = 忘れてしまう) once
            for n in self.store.q("SELECT id, lang, lemma, example FROM notes WHERE fmt >= 2 AND lang IN ('ko', 'ja', 'zh') AND form_parts IS NULL AND COALESCE(example, '') != ''"):
                try:
                    got = self.lang(n["lang"]).word_forms(n["example"]).get(n["lemma"])
                    self.store.x("UPDATE notes SET form_parts = ? WHERE id = ?", (got[3] if got else "", n["id"]))
                except Exception:
                    traceback.print_exc()
        threading.Thread(target=fill_parts, daemon=True).start()
        if not self.settings.get("ja_readings_v2"):  # Japanese readings were improved (私 → わたし…): redo them once
            def redo():
                for row in self.store.q("SELECT id FROM songs WHERE lang = 'ja' AND status = 'ready'"):
                    try:
                        self.analyze(row["id"])
                    except Exception:
                        traceback.print_exc()
                self.settings.update({"ja_readings_v2": True})
            threading.Thread(target=redo, daemon=True).start()
        if not self.settings.get("setup_done") and self.store.one("SELECT COUNT(*) n FROM songs")["n"]:
            self.settings.update({"setup_done": True})  # someone updating from an older version

    def vocals_status(self):
        g = self.gpu_status()
        return {"have": VOCAL_MODEL.exists(), "busy": bool(getattr(self, "_vocals_busy", False)), "on": bool(self.settings.get("clean_vocals")),
                "size": VOCAL_MODEL_SIZE, "gpu": g["vocals_gpu"], "nvidia": g["nvidia"]}

    def download_vocal_model(self):
        if VOCAL_MODEL.exists() or getattr(self, "_vocals_busy", False):
            return True
        self._vocals_busy = True

        def work():
            import hashlib
            part = VOCAL_MODEL.with_suffix(".part")
            try:
                VOCAL_MODEL.parent.mkdir(parents=True, exist_ok=True)
                req = urllib.request.Request(VOCAL_MODEL_URL, headers={"User-Agent": "Kashimochi"})
                h, got, t0 = hashlib.sha256(), 0, time.time()
                with urllib.request.urlopen(req, timeout=60) as r, open(part, "wb") as f:
                    total = int(r.headers.get("Content-Length") or VOCAL_MODEL_SIZE)
                    while True:
                        b = r.read(1 << 20)
                        if not b:
                            break
                        f.write(b)
                        h.update(b)
                        got += len(b)
                        el = time.time() - t0
                        self.events.emit("vocals", progress=got / total, eta=el / got * (total - got) if got else -1,
                                         step=f"Downloading the vocals model: {got >> 20} of {total >> 20} MB")
                if h.hexdigest() != VOCAL_MODEL_SHA256:
                    raise RuntimeError("the download was damaged, try again")
                part.replace(VOCAL_MODEL)
                self.events.emit("vocals", done=True, step="The vocals model is ready.")
                for r in self.store.q("SELECT id FROM songs WHERE auto_kara = 1 AND status = 'ready'"):
                    self._auto_karaoke(r["id"])  # songs added from Karaoke that were waiting for the model
            except Exception as e:
                part.unlink(missing_ok=True)
                self.events.emit("vocals", error=True, step=f"Couldn't download the vocals model: {e}")
            finally:
                self._vocals_busy = False
        threading.Thread(target=work, daemon=True).start()
        return True

    def model_status(self):
        have = {m["id"] for m in self.models_on_disk()}
        return {"have": sorted(have), "busy": getattr(self, "_model_busy", None), "chosen": self.settings.get("model")}

    def download_model(self, name):
        import transcribe
        if name not in transcribe.REPOS:
            raise UserError("Unknown speech model.")
        if getattr(self, "_model_busy", None):
            return True
        self._model_busy = name

        def work():
            try:
                transcribe.model_path(name, lambda f, text, eta=-1: self.events.emit(
                    "model", name=name, progress=min(1.0, f / 0.3), step=text, eta=eta))
                self.events.emit("model", name=name, done=True, step="The speech model is ready.")
            except Exception as e:
                self.events.emit("model", name=name, error=True, step=f"Couldn't download the speech model: {e}")
            finally:
                self._model_busy = None
        threading.Thread(target=work, daemon=True).start()
        return True

    def check_update(self):
        """The newest release on GitHub, compared with this version, with the file for this computer."""
        if not GITHUB_REPO:
            return {"newer": False, "latest": VERSION, "url": ""}
        try:
            req = urllib.request.Request(f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest",
                                         headers={"User-Agent": "Kashimochi", "Accept": "application/vnd.github+json"})
            with urllib.request.urlopen(req, timeout=15) as r:
                rel = json.loads(r.read())
        except Exception as e:
            raise UserError(f"Couldn't check for updates ({e}).")
        latest = (rel.get("tag_name") or "").lstrip("vV")
        num = lambda v: tuple(int(x) for x in re.findall(r"\d+", v)[:3])  # noqa: E731
        want = UPDATE_FILES.get(sys.platform)
        assets = {a.get("name"): a for a in rel.get("assets") or []}
        asset = next((assets[n] for n in want or () if n in assets), None)
        return {"newer": bool(latest) and num(latest) > num(VERSION), "latest": latest or VERSION, "current": VERSION,
                "url": rel.get("html_url") or f"https://github.com/{GITHUB_REPO}/releases", "notes": (rel.get("body") or "")[:4000],
                "file": asset and {"name": asset["name"], "url": asset["browser_download_url"], "size": asset.get("size") or 0},
                "can_install": bool(asset) and self._can_self_update()}

    def _can_self_update(self):
        if os.name == "nt":
            return (ROOT / "Kashimochi.exe").exists() or (ROOT / "Lyricards.exe").exists()  # an installed copy (not from the source code)
        if sys.platform == "darwin":
            return ROOT.parent.parent.suffix == ".app"
        return False

    def download_update(self):
        """Downloads the new version's installer (Windows) or disk image (Mac) in the background."""
        info = self.check_update()
        if not info["newer"] or not info["file"]:
            raise UserError("There's no update to download.")
        if getattr(self, "_upd_busy", False):
            return True
        self._upd_busy = True
        f = info["file"]
        folder = DATA / "updates"

        def work():
            try:
                shutil.rmtree(folder, ignore_errors=True)
                folder.mkdir(parents=True, exist_ok=True)
                part, done_path = folder / (f["name"] + ".part"), folder / f["name"]
                req = urllib.request.Request(f["url"], headers={"User-Agent": "Kashimochi"})
                t0, got, last = time.time(), 0, 0
                with urllib.request.urlopen(req, timeout=60) as r, open(part, "wb") as out:
                    total = int(r.headers.get("Content-Length") or f["size"] or 0)
                    while True:
                        chunk = r.read(1 << 20)
                        if not chunk:
                            break
                        out.write(chunk)
                        got += len(chunk)
                        if time.time() - last > 0.4:
                            last = time.time()
                            speed = got / max(0.1, last - t0)
                            frac = got / total if total else 0
                            self.events.emit("upd", progress=frac, eta=(total - got) / speed if total and speed else -1,
                                             step=f"Downloading Kashimochi {info['latest']}… {got / 1e6:.0f} of {total / 1e6:.0f} MB")
                if total and got < total:
                    raise RuntimeError("the download stopped early")
                part.replace(done_path)
                self._upd_file = done_path
                self.events.emit("upd", progress=1, done=True, step="Downloaded. Ready to install.")
            except Exception as e:
                self.events.emit("upd", error=True, step=f"Couldn't download the update: {e}")
            finally:
                self._upd_busy = False
        threading.Thread(target=work, daemon=True).start()
        return True

    def install_update(self):
        """Closes the app, installs the downloaded version and opens it again."""
        path = getattr(self, "_upd_file", None)
        if not path or not Path(path).exists():
            raise UserError("Download the update first.")
        if os.name == "nt":
            # the installer replaces the program (your songs, decks and models stay), then opens Kashimochi again
            subprocess.Popen([str(path), "/S", "/UPDATE", f"/D={ROOT}"], close_fds=True,  # /D: update the copy that's running, wherever it is
                             creationflags=getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))
        elif sys.platform == "darwin":
            app = ROOT.parent.parent
            script = Path(path).with_name("install.sh")
            script.write_text(MAC_UPDATE_SCRIPT, encoding="utf-8")
            subprocess.Popen(["/bin/bash", str(script), str(os.getpid()), str(app), str(path)], start_new_session=True, close_fds=True)
        else:
            raise UserError("Install the update from the download page.")
        quit_app = self.hooks.get("quit")
        if quit_app:
            threading.Timer(1.0, quit_app).start()
        return True

    def ytdlp_version(self):
        try:
            code, out, err = media.run([media.tool("yt-dlp"), "--version"], timeout=30)
            return {"version": out.strip() if code == 0 else ""}
        except Exception:
            return {"version": ""}

    def font_ensure(self, key):
        """A lyrics font ready to use: downloaded once from Google Fonts' repository (OFL) into the fonts folder.
        -> {"url": "/media/fonts/<key>.ttf"} (None for the computer's own fonts)."""
        f = next((x for fs in LYRIC_FONTS.values() for x in fs if x["key"] == key), None)
        if not f:
            raise UserError("That font isn't in the list.")
        if not f.get("file"):
            return {"url": None}
        dest = FONTS_DIR / f"{key}.ttf"
        if not dest.exists():
            FONTS_DIR.mkdir(parents=True, exist_ok=True)
            tmp = dest.with_suffix(".part")
            try:
                req = urllib.request.Request("https://raw.githubusercontent.com/google/fonts/main/" + f["file"], headers={"User-Agent": "Kashimochi"})
                with urllib.request.urlopen(req, timeout=60) as r, open(tmp, "wb") as out:
                    shutil.copyfileobj(r, out)
                tmp.replace(dest)
            except Exception as e:
                tmp.unlink(missing_ok=True)
                raise UserError(f"Couldn't download the font ({e}).")
        return {"url": f"/media/fonts/{key}.ttf"}

    def ytdlp_check(self):
        """The downloader's version and the newest one on GitHub (latest: "" when GitHub can't be reached)."""
        have = self.ytdlp_version()["version"]
        latest = ""
        try:
            req = urllib.request.Request("https://api.github.com/repos/yt-dlp/yt-dlp/releases/latest",
                                         headers={"User-Agent": "Kashimochi", "Accept": "application/vnd.github+json"})
            with urllib.request.urlopen(req, timeout=10) as r:
                latest = (json.loads(r.read()).get("tag_name") or "").strip()
        except Exception:
            pass
        norm = lambda v: tuple(int(x) for x in re.findall(r"\d+", v or ""))  # noqa: E731
        return {"version": have, "latest": latest, "newer": bool(have and latest and norm(latest) > norm(have))}

    def update_ytdlp(self):
        """Sites change often, and the downloader gets fixes for them every few weeks."""
        try:
            code, out, err = media.run([media.tool("yt-dlp"), "-U"], timeout=300)
        except subprocess.TimeoutExpired:
            raise UserError("The update took too long. Try again later.")
        text = (out + "\n" + err).strip().splitlines()
        if code != 0:
            raise UserError("Couldn't update the downloader: " + (text[-1] if text else "unknown error"))
        return {"message": text[-1] if text else "Up to date.", **self.ytdlp_version()}

    def problem_report(self):
        """Text to paste into a bug report: versions and the end of the log, without keys or personal paths."""
        import platform
        lines = []
        for name in ("log.txt",):
            f = DATA / name
            if f.exists():
                lines = f.read_text(encoding="utf-8", errors="replace").splitlines()[-150:]
        home = str(Path.home())
        safe = {k: v for k, v in self.settings.data.items() if k in (
            "model", "gpu", "parallel", "video_quality", "song_video", "prefer_subs", "tr_default", "ui_lang", "level")}
        body = "\n".join([f"Kashimochi {VERSION}", f"System: {platform.platform()}", f"Python: {platform.python_version()}",
                          f"yt-dlp: {self.ytdlp_version()['version']}", f"Graphics card: {self.gpu_status()}",
                          f"Models: {[m['id'] for m in self.models_on_disk()]}", f"Settings: {json.dumps(safe)}",
                          "", "--- end of the log ---", *lines])
        body = body.replace(home, "~")
        for k in ("deepl_key", "ms_key"):
            if self.settings.get(k):
                body = body.replace(self.settings.get(k), "[key]")
        return {"text": body}

    def notices(self):
        from paths import ROOT
        for f in (ROOT / "THIRD_PARTY_NOTICES.md", APP.parent / "THIRD_PARTY_NOTICES.md"):
            if f.exists():
                return {"text": f.read_text(encoding="utf-8")}
        return {"text": ""}

    def window_fullscreen(self, on):
        f = self.hooks.get("fullscreen")
        if f:
            f(bool(on))
        return True

    def open_logs(self):
        return self.show_in_folder(DATA / "log.txt")

    # ------------------------------------------------------------------ misc
    def models_on_disk(self):
        out = []
        for d in MODELS.glob("*"):
            if (d / "model.bin").exists():
                out.append({"id": d.name, "size": sum(f.stat().st_size for f in d.rglob("*") if f.is_file())})
        return out

    def show_in_folder(self, path):
        if os.name == "nt":
            subprocess.Popen(["explorer.exe", "/select,", str(Path(path))])
        elif sys.platform == "darwin":
            subprocess.Popen(["open", "-R", str(Path(path))])
        else:
            subprocess.Popen(["xdg-open", str(Path(path).parent)])
        return True

    def open_url(self, url):
        if re.match(r"^https?://", url or ""):
            import webbrowser
            webbrowser.open(url)
        return True

    def pick_folder(self):
        f = self.hooks.get("pick_folder")
        return f() if f else ""


def fmt_clock(s):
    s = int(s or 0)
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


def eta_words(sec):
    if sec < 60:
        return "less than a minute"
    m = round(sec / 60)
    return f"{m} min" if m < 60 else f"{m // 60} h {m % 60:02d} min"


def surface_tag(surface):
    return f"surface:{surface}" if surface else ""


def tag_surface(tags):
    for t in (tags or "").split():
        if t.startswith("surface:"):
            return t[8:]
    return ""


def song_label(n):
    return " — ".join(x for x in (n.get("song_title"), n.get("song_artist")) if x)


# ====================================================================== HTTP
class Handler(BaseHTTPRequestHandler):
    api: Api = None
    token = ""
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json; charset=utf-8", extra=None):
        data = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def _authorized(self):
        return self.headers.get("X-Token") == self.token or \
            urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("t", [""])[0] == self.token

    def do_POST(self):
        path = urllib.parse.urlsplit(self.path).path
        if not self._authorized():
            return self._send(403, '{"error":"forbidden"}')
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b""
        if path == "/upload":
            name = urllib.parse.unquote(self.headers.get("X-Name") or "upload.apkg")
            tmp = Path(tempfile.gettempdir()) / f"lyricards-up-{secrets.token_hex(6)}{Path(name).suffix}"
            tmp.write_bytes(raw)
            tok = secrets.token_hex(8)
            self.api.uploads[tok] = {"path": str(tmp), "name": name}
            return self._send(200, json.dumps({"token": tok}))
        if not path.startswith("/api/"):
            return self._send(404, '{"error":"not found"}')
        name = path[5:]
        fn = getattr(self.api, name, None)
        if name.startswith("_") or not callable(fn):
            return self._send(404, json.dumps({"error": f"no method {name}"}))
        try:
            args = json.loads(raw or b"{}")
            t0 = time.time()
            result = fn(**args)
            if time.time() - t0 > 0.5:  # in the log, to find what makes a page slow to open
                print(f"slow: {name} {time.time() - t0:.2f}s")
            self._send(200, json.dumps({"ok": True, "result": result}, ensure_ascii=False, default=str))
        except UserError as e:
            self._send(200, json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False))
        except Exception as e:
            traceback.print_exc()
            self._send(200, json.dumps({"ok": False, "error": f"Something went wrong: {e}"}, ensure_ascii=False))

    def do_GET(self):
        parts = urllib.parse.urlsplit(self.path)
        path = urllib.parse.unquote(parts.path)
        if path == "/events":
            if not self._authorized():
                return self._send(403, "forbidden", "text/plain")
            return self._events()
        if path.startswith("/media/"):
            kind, _, name = path[7:].partition("/")
            if kind == "local":
                path = self.api.local_files.get(name.split(".")[0])
                return self._file(Path(path)) if path else self._send(404, "not found", "text/plain")
            base = {"audio": AUDIO, "clips": CLIPS, "covers": COVERS, "videos": vid.VIDEOS, "sources": vid.SOURCES, "fonts": FONTS_DIR,
                    "frames": vid.FRAMES, "karaoke": KARAOKE_DIR, "takes": TAKES_DIR}.get(kind)
            if not base or "/" in name or "\\" in name or name.startswith("."):
                return self._send(404, "not found", "text/plain")
            return self._file(base / name)
        if path in ("", "/"):
            path = "/index.html"
        target = (WEB / path.lstrip("/")).resolve()
        if WEB.resolve() not in target.parents or not target.is_file():
            return self._send(404, "not found", "text/plain")
        return self._file(target)

    def _file(self, p):
        if not p.is_file():
            return self._send(404, "not found", "text/plain")
        size = p.stat().st_size
        ctype = {".svg": "image/svg+xml"}.get(p.suffix) or mimetypes.guess_type(str(p))[0] or "application/octet-stream"  # Windows may not know .svg
        if p.suffix in (".js", ".css", ".html"):
            ctype += "; charset=utf-8"
        if p.suffix == ".webm":
            ctype = "video/webm" if "/sources/" in self.path or "/local/" in self.path else "audio/webm"
        if p.suffix.lower() in (".mp4", ".m4v"):
            ctype = "video/mp4"
        rng = self.headers.get("Range")
        start, end = 0, size - 1
        if rng:
            m = re.match(r"bytes=(\d*)-(\d*)", rng)
            if m:
                if m.group(1):
                    start = int(m.group(1))
                    end = int(m.group(2)) if m.group(2) else size - 1
                else:
                    start = max(0, size - int(m.group(2)))
                end = min(end, size - 1)
        length = max(0, end - start + 1)
        self.send_response(206 if rng else 200)
        self.send_header("Content-Type", ctype)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(length))
        if rng:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        try:
            with open(p, "rb") as f:
                f.seek(start)
                left = length
                while left > 0:
                    chunk = f.read(min(1 << 16, left))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    left -= len(chunk)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _events(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "keep-alive")
        self.end_headers()
        q = self.api.events.subscribe()
        try:
            self.wfile.write(b": hi\n\n")
            self.wfile.flush()
            while True:
                try:
                    msg = q.get(timeout=15)
                    self.wfile.write(f"data: {msg}\n\n".encode("utf-8"))
                except queue.Empty:
                    self.wfile.write(b": ping\n\n")
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass
        finally:
            self.api.events.unsubscribe(q)


class LocalServer(ThreadingHTTPServer):
    def server_bind(self):
        # the standard one looks up the computer's network name, which on a Mac can ask to search the local network
        import socketserver
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]


RESTORE = DATA / "restore-pending"


def apply_restore():
    """A backup chosen in Settings is put in place when the app starts, before the library opens. What was there
    is kept aside in data/before-restore-<date>, in case."""
    if not (RESTORE / "library.db").exists():
        return
    aside = DATA / f"before-restore-{time.strftime('%Y%m%d-%H%M%S')}"
    aside.mkdir(parents=True, exist_ok=True)
    for name in ("library.db", "library.db-wal", "library.db-shm", "settings.json"):
        if (DATA / name).exists():
            shutil.move(str(DATA / name), str(aside / name))
    for src in RESTORE.rglob("*"):
        if src.is_file() and src.name != "manifest.json":
            dst = DATA / src.relative_to(RESTORE)
            dst.parent.mkdir(parents=True, exist_ok=True)
            os.replace(src, dst)
    shutil.rmtree(RESTORE, ignore_errors=True)
    print("restored a backup; the previous library is in", aside)


UNINSTALL_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall"


def fix_install():
    """Windows: the uninstall entry and the shortcuts follow the app's folder and name. After the folder was moved or
    renamed (or the app took its new name), they're pointed at where it is now; shortcuts the person deleted stay deleted."""
    if sys.platform != "win32":
        return
    exe = next((ROOT / n for n in ("Kashimochi.exe", "Lyricards.exe") if (ROOT / n).exists()), None)
    if not exe:
        return  # not an installed copy
    import winreg
    try:
        k = winreg.CreateKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY + r"\Kashimochi")
        try:
            where = winreg.QueryValueEx(k, "InstallLocation")[0]
        except OSError:
            where = ""
        if os.path.normcase(where.rstrip("\\")) != os.path.normcase(str(ROOT)):
            for name, value in (("DisplayName", "Kashimochi"), ("DisplayVersion", VERSION), ("Publisher", "Skyl3t-tech"),
                                ("URLInfoAbout", f"https://github.com/{GITHUB_REPO}"), ("DisplayIcon", str(ROOT / "icon.ico")),
                                ("InstallLocation", str(ROOT)), ("UninstallString", f'"{ROOT / "Uninstall.exe"}"')):
                winreg.SetValueEx(k, name, 0, winreg.REG_SZ, value)
            for name in ("NoModify", "NoRepair"):
                winreg.SetValueEx(k, name, 0, winreg.REG_DWORD, 1)
            print("install: uninstall entry now points at", ROOT)
        winreg.CloseKey(k)
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY + r"\Lyricards")  # the former name's entry
        except OSError:
            pass
    except Exception:
        traceback.print_exc()
    # shortcuts (Desktop and Start menu, wherever Windows keeps them): Lyricards.lnk becomes Kashimochi.lnk, and one
    # pointing at the old place points here
    ps = r"""
$root = $env:K_ROOT; $exe = $env:K_EXE; $sh = New-Object -ComObject WScript.Shell
foreach ($dir in @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs'))) {
  $old = Join-Path $dir 'Lyricards.lnk'; $new = Join-Path $dir 'Kashimochi.lnk'
  if (-not ((Test-Path $old) -or (Test-Path $new))) { continue }
  if ((Test-Path $new) -and -not (Test-Path $old) -and ($sh.CreateShortcut($new).TargetPath -eq $exe)) { continue }
  Remove-Item $old -ErrorAction SilentlyContinue
  $l = $sh.CreateShortcut($new); $l.TargetPath = $exe; $l.WorkingDirectory = $root; $l.IconLocation = "$root\icon.ico,0"; $l.Save()
  Write-Output "shortcut: $new"
}
"""
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps], capture_output=True,
                           text=True, timeout=60, creationflags=NO_WINDOW, stdin=subprocess.DEVNULL,
                           env={**os.environ, "K_ROOT": str(ROOT), "K_EXE": str(exe)})
        if r.stdout.strip():
            print("install:", r.stdout.strip())
    except Exception:
        traceback.print_exc()


def start(port=0, hooks=None, token=None):
    try:
        apply_restore()
    except Exception:
        traceback.print_exc()
    threading.Thread(target=fix_install, daemon=True).start()
    api = Api(hooks)
    Handler.api = api
    Handler.token = token or secrets.token_urlsafe(16)
    server = LocalServer(("127.0.0.1", port), Handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    threading.Thread(target=api._natural_undo, daemon=True).start()
    threading.Thread(target=api._repair_missing, daemon=True).start()
    t = threading.Timer(20, api.meanings_get)  # meaning dictionaries missing for the language learnt from
    t.daemon = True
    t.start()
    return server, api, Handler.token


if __name__ == "__main__":  # development: python server.py [port]
    srv, api, tok = start(int(sys.argv[1]) if len(sys.argv) > 1 else 8790, token="dev")
    print(f"http://127.0.0.1:{srv.server_address[1]}/?t={tok}", flush=True)
    while True:
        time.sleep(3600)
