"""Where lyrics come from besides the transcription: LRCLIB (synced lyrics), a lyrics page you
link, or text you paste. Untimed lyrics get their timing from the transcription when there is one."""
import difflib
import html
import json
import re
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from appname import USER_AGENT

AGENT = f"{USER_AGENT}/1.0 (personal language-learning app)"
BROWSER = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
           "Chrome/131.0 Safari/537.36")
TIME = re.compile(r"\[(\d+):(\d+(?:[.:]\d+)?)\]")
JUNK_LINE = re.compile(r"^\s*(?:\[[^\]]*\]|\([^)]*\)|\d+ Contributors?.*|.*Lyrics$|Embed|You might also like)\s*$", re.I)


# ---------- text ----------
def clean_lines(text):
    out = []
    for raw in (text or "").replace("\r", "").split("\n"):
        line = html.unescape(raw).strip()
        if not line:
            if out and out[-1] != "":
                out.append("")
            continue
        if JUNK_LINE.match(line):
            continue
        out.append(re.sub(r"\s+", " ", line))
    while out and out[-1] == "":
        out.pop()
    return [l for l in out if l]


def parse_lrc(text):
    """Synced lyrics ([mm:ss.xx] line) -> [{start, end, text}]; None if there are no time tags."""
    rows = []
    for raw in (text or "").splitlines():
        tags = TIME.findall(raw)
        body = TIME.sub("", raw).strip()
        for m, s in tags:
            rows.append((int(m) * 60 + float(s.replace(":", ".")), body))
    if not rows:
        return None
    rows.sort()
    lines = []
    for i, (t, body) in enumerate(rows):
        if not body:
            continue
        end = rows[i + 1][0] if i + 1 < len(rows) else t + 5
        lines.append({"start": round(t, 2), "end": round(end, 2), "text": body})
    return lines


def plain_to_lines(text):
    timed = parse_lrc(text)
    if timed:
        return timed
    return [{"start": None, "end": None, "text": l} for l in clean_lines(text)]


# ---------- LRCLIB ----------
def get_json(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


NATIVE = {"ja": r"[\u3040-\u30ff\u4e00-\u9fff]", "zh": r"[\u4e00-\u9fff]", "ko": r"[\uac00-\ud7af\u1100-\u11ff]"}


def native_share(text, lang):
    """How much of the lyrics is written in the language's own script (1.0 for languages written in the alphabet).
    LRCLIB often has a romanised copy of a Japanese or Korean song next to the real one."""
    pat = NATIVE.get((lang or "")[:2])
    letters = re.findall(r"[^\W\d_]", text or "")
    if not pat or not letters:
        return 1.0
    return len(re.findall(pat, text)) / len(letters)


def lrclib_search(title, artist="", duration=None, lang=None):
    """Candidates from lrclib.net, best first: in the song's own script (not a romanised copy), synced, and closest
    to the song's length."""
    params = {"track_name": title}
    if artist:
        params["artist_name"] = artist
    results = get_json("https://lrclib.net/api/search?" + urllib.parse.urlencode(params))
    if not results and artist:
        results = get_json("https://lrclib.net/api/search?" + urllib.parse.urlencode({"q": f"{artist} {title}"}))

    def rank(r):
        dur = abs((r.get("duration") or 0) - duration) if duration else 0
        native = native_share(r.get("syncedLyrics") or r.get("plainLyrics"), lang) >= 0.3
        return (not native, 0 if r.get("syncedLyrics") else 1, dur > 8, dur)

    out = [r for r in results or [] if not r.get("instrumental") and (r.get("syncedLyrics") or r.get("plainLyrics"))]
    out.sort(key=rank)
    return [{"id": r["id"], "title": r.get("trackName"), "artist": r.get("artistName"), "album": r.get("albumName"),
             "duration": r.get("duration"), "synced": bool(r.get("syncedLyrics")),
             "text": r.get("syncedLyrics") or r.get("plainLyrics")} for r in out[:8]]


EXTRAS = re.compile(r"""\s*(?:[(\[【（〔「『《<][^)\]】）〕」』》>]*[)\]】）〕」』》>]|\b(?:official\b.*|m/?v\b|music video\b.*|lyrics?( video)?\b
                        |audio\b|(?:feat|ft)\b.*)|뮤직비디오|가사)""", re.I | re.X)
OTHER_VERSION = re.compile(r"\b(?:live|remix|cover|karaoke|acoustic|inst(?:rumental)?|sped up|slowed|nightcore)\b|라이브|ライブ|カラオケ", re.I)


def bare_title(title):
    """A video's title without what isn't the song's name: 눈,코,입 (EYES, NOSE, LIPS) M/V -> 눈,코,입."""
    bare = re.sub(r"\s+", " ", EXTRAS.sub(" ", title or "")).strip(" -–|·~")
    return bare or (title or "").strip()


def _same_name(a, b):
    a, b = "".join(norm(a)), "".join(norm(b))
    return bool(a and b) and (a == b or (min(len(a), len(b)) >= 2 and (a in b or b in a)))


def _alphabet(text):
    return bool(re.search(r"[A-Za-z]", text or ""))


def lrclib_best(rows, titles, artists, duration=None, lang=None):
    """The LRCLIB entry that is surely this song, from lrclib_search's list. -> (entry, "synced"): its times fit this
    recording (same length); (entry, "text"): only its words can be used, timed from the transcription, which also
    checks them (heard_share); (None, "")."""
    titles, artists = [t for t in titles if t], [a for a in artists if a]
    text = None
    for r in rows or []:
        name, by = r.get("title") or "", r.get("artist") or ""
        if not any(_same_name(name, t) for t in titles):
            continue
        if OTHER_VERSION.search(name) and not any(OTHER_VERSION.search(t) for t in titles):
            continue
        # a romanised copy has none of the song's script; a Japanese song sung half in English has some
        if native_share(r["text"], lang) < 0.05 or len(plain_to_lines(r["text"])) < 4:
            continue
        same = any(_same_name(by, a) for a in artists)
        # 태양 and TAEYANG can't be compared: the length decides
        if not same and artists and by and any(_alphabet(by) == _alphabet(a) for a in artists):
            continue
        off = abs(r["duration"] - duration) if duration and r.get("duration") else None
        if r["synced"] and off is not None and off <= (3 if same else 2):
            return r, "synced"
        if text is None and (same or (off is not None and off <= 60)):
            text = r
    return (text, "text") if text else (None, "")


def heard_share(lines, words):
    """How much of the lyrics the transcription heard too (0-1), in pieces of two characters or more: another song's
    lyrics share very little, whatever the speech model misheard."""
    given = [c for l in lines for c in norm(l["text"])]
    heard = [c for w in words for c in norm(w["w"])]
    if not given or not heard:
        return 0.0
    sm = difflib.SequenceMatcher(None, given, heard, autojunk=False)
    return sum(b.size for b in sm.get_matching_blocks() if b.size >= 2) / min(len(given), len(heard))


def clock_shift(lines, words):
    """Seconds between synced lyrics and this recording (a longer intro...), from the lines the transcription heard
    too: 0.0 when they agree, or when the lines don't all differ alike."""
    sung = align([{**l, "start": None, "end": None} for l in lines], words, fill=False)
    off = sorted(a["start"] - l["start"] for l, a in zip(lines, sung) if a["start"] is not None)
    if len(off) < 5 or len(off) < 0.4 * len(lines):
        return 0.0
    mid = off[len(off) // 2]
    alike = sum(1 for x in off if abs(x - mid) <= 0.8) / len(off)
    return round(mid, 2) if abs(mid) >= 0.6 and alike >= 0.6 else 0.0


# ---------- lyrics page ----------
BLOCK = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "section", "article", "td", "pre", "table", "ul"}
SKIP = {"script", "style", "noscript", "head", "nav", "footer", "header", "form", "button", "select", "svg", "iframe"}
VOID = {"br", "img", "meta", "link", "input", "hr", "source", "wbr", "area", "base", "col", "embed", "param", "track"}


class Node:
    __slots__ = ("tag", "attrs", "kids", "parent")

    def __init__(self, tag, attrs, parent):
        self.tag, self.attrs, self.kids, self.parent = tag, dict(attrs), [], parent

    def text(self):
        out = []
        self._text(out)
        return "".join(out)

    def _text(self, out):
        for k in self.kids:
            if isinstance(k, str):
                out.append(k)
            elif k.tag not in SKIP:
                if k.tag in BLOCK:
                    out.append("\n")
                k._text(out)
                if k.tag in BLOCK and k.tag != "br":
                    out.append("\n")

    def walk(self):
        yield self
        for k in self.kids:
            if isinstance(k, Node):
                yield from k.walk()


class Tree(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node("root", [], None)
        self.cur = self.root

    def handle_starttag(self, tag, attrs):
        node = Node(tag, attrs, self.cur)
        self.cur.kids.append(node)
        if tag not in VOID:
            self.cur = node

    def handle_endtag(self, tag):
        n = self.cur
        while n is not None and n.tag != tag:
            n = n.parent
        if n is not None and n.parent is not None:
            self.cur = n.parent

    def handle_data(self, data):
        self.cur.kids.append(data)


def fetch_page(url, timeout=25):
    if not re.match(r"^https?://", url or "", re.I):  # never file:// or another scheme: only web pages (F39)
        raise ValueError("only http(s) addresses")
    req = urllib.request.Request(url, headers={"User-Agent": BROWSER, "Accept-Language": "ko,ja,zh,en;q=0.8"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read()
        charset = r.headers.get_content_charset() or ""
    if not charset:
        m = re.search(rb'charset=["\']?([\w-]+)', raw[:4000])
        charset = m.group(1).decode() if m else "utf-8"
    return raw.decode(charset, errors="replace")


def extract_lyrics(page_html, script):
    """The lyrics block of a page: the smallest element holding most of the page's text in the
    song's script. Lyrics sites with split containers (Genius) are joined first."""
    tree = Tree()
    tree.feed(page_html)
    tree.close()
    count = lambda s: len(script.findall(s))  # noqa: E731
    genius = [n for n in tree.root.walk() if "data-lyrics-container" in n.attrs]
    if genius:
        return "\n".join(n.text() for n in genius)
    nodes = [n for n in tree.root.walk() if n.tag not in SKIP and n.tag not in ("root", "html", "body")]
    scored = []
    for n in nodes:
        t = n.text()
        c = count(t)
        if c >= 20:
            scored.append((n, c, t))
    if not scored:
        return ""
    best = max(c for _, c, _ in scored)
    # deepest element still holding 75% of the densest block
    deep = [(n, c, t) for n, c, t in scored if c >= 0.75 * best]

    def depth(n):
        d = 0
        while n.parent is not None:
            d, n = d + 1, n.parent
        return d

    n, c, t = max(deep, key=lambda x: (depth(x[0]), -len(x[2])))
    return t


def from_page(url, script):
    text = extract_lyrics(fetch_page(url), script)
    return "\n".join(clean_lines(text))


# ---------- lyrics sites: search a site for the song, open the best match, read its lyrics ----------
# Suggestions only: lyrics sites change their pages and some turn away automatic visits, so each one can be
# switched off, and people can add the sites they use. A site is its search address, with {q} (title and
# artist), {title} or {artist} where the search words go.
DEFAULT_SITES = [
    {"name": "Bugs", "langs": ["ko"], "search": "https://music.bugs.co.kr/search/track?q={q}", "on": True},
    {"name": "Uta-Net", "langs": ["ja"], "search": "https://www.uta-net.com/search/?Keyword={title}&Aselect=2&Bselect=3", "on": True},
    {"name": "Mojim", "langs": ["zh", "ja"], "search": "https://mojim.com/{title}.html?t3", "on": True},
]
SITE_JUNK = re.compile(r"(?i)(mojim|魔鏡歌詞|歌詞網|www\.|https?://|\.com\b|\.net\b|\.co\.kr\b|copyright|©|作詞|作曲|編曲|작사|작곡|편곡)")


def _n(t):
    return "".join(c.lower() for c in (t or "") if c.isalnum())


def site_url(template, title, artist):
    q = urllib.parse.quote
    return (template.replace("{q}", q(f"{title} {artist}".strip())).replace("{title}", q(title or ""))
            .replace("{artist}", q(artist or "")))


def template_from_example(url, words):
    """'https://site/search?q=night+song' + 'night song' -> 'https://site/search?q={q}'."""
    for enc in (urllib.parse.quote(words), urllib.parse.quote_plus(words), urllib.parse.quote(words, safe=""), words):
        if enc and enc in url:
            return url.replace(enc, "{q}", 1)
    dec = urllib.parse.unquote_plus(url)
    if words and words in dec:
        return dec.replace(words, "{q}", 1)
    return ""


def site_links(page_html, base_url, title, artist):
    """Links on a search results page that look like the song, best first: [(score, url, text)]."""
    tree = Tree()
    tree.feed(page_html)
    tree.close()
    host = urllib.parse.urlparse(base_url).hostname or ""
    root_dom = ".".join(host.split(".")[-2:])
    nt, na = _n(title), _n(artist)
    found = {}
    for a in tree.root.walk():
        href = a.attrs.get("href") if a.tag == "a" else None
        if not href or href.startswith(("javascript:", "#", "mailto:")):
            continue
        url = urllib.parse.urljoin(base_url, href)
        h = urllib.parse.urlparse(url).hostname or ""
        if not h.endswith(root_dom) or url.split("#")[0] == base_url:
            continue
        text = _n(a.text()) or _n(a.attrs.get("title", ""))
        if not text or not nt:
            continue
        score = difflib.SequenceMatcher(None, nt, text).ratio()
        if nt in text or text in nt and len(text) >= max(2, len(nt) * 0.6):
            score = max(score, 0.85)
        row = a.parent.parent if a.parent is not None and a.parent.parent is not None else a.parent
        ctx = _n(row.text()) if row is not None else ""
        if na and na in ctx:
            score += 0.25
        if score >= 0.6 and score > found.get(url, (0,))[0]:
            found[url] = (score, a.text().strip())
    return sorted(((v[0], u, v[1]) for u, v in found.items()), reverse=True)[:3]


def site_text(page_html, script):
    lines = [l for l in clean_lines(extract_lyrics(page_html, script)) if not SITE_JUNK.search(l)]
    return "\n".join(lines)


# ---------- timing from the transcription ----------
def norm(text):
    return [c.lower() for c in text if c.isalnum()]


def align(lines, words, fill=True):
    """Gives untimed lines start and end times by matching their characters against the
    transcription's (words: [{w, s, e}]). Lines that can't be matched sit between their neighbours."""
    if not words:
        return lines
    t_chars, t_times = [], []
    for w in words:
        cs = norm(w["w"])
        for i, c in enumerate(cs):
            frac = i / max(len(cs), 1)
            t_chars.append(c)
            t_times.append(w["s"] + (w["e"] - w["s"]) * frac)
    l_chars, owner = [], []
    for li, line in enumerate(lines):
        for c in norm(line["text"]):
            l_chars.append(c)
            owner.append(li)
    sm = difflib.SequenceMatcher(None, l_chars, t_chars, autojunk=False)
    hits = {}
    for a, b, size in sm.get_matching_blocks():
        for k in range(size):
            hits.setdefault(owner[a + k], []).append(t_times[b + k])
    out = []
    for li, line in enumerate(lines):
        line = dict(line)
        times = hits.get(li, [])
        n_chars = sum(1 for o in owner if o == li)
        if times and len(times) >= max(1, n_chars * 0.25):
            line["start"], line["end"] = round(min(times), 2), round(max(times) + 0.4, 2)
        else:
            line["start"] = line["end"] = None
        out.append(line)
    # keep the order: drop matches that jump backwards, then fill the gaps
    last = -1.0
    for line in out:
        if line["start"] is not None and line["start"] < last - 1:
            line["start"] = line["end"] = None
        elif line["start"] is not None:
            last = line["start"]
    if fill:
        fill_gaps(out, words[-1]["e"] if words else None)
    return out


def fill_gaps(lines, total=None):
    i = 0
    while i < len(lines):
        if lines[i]["start"] is not None:
            i += 1
            continue
        j = i
        while j < len(lines) and lines[j]["start"] is None:
            j += 1
        a = lines[i - 1]["end"] if i > 0 else 0.0
        b = lines[j]["start"] if j < len(lines) else (total or a + 4 * (j - i))
        step = (b - a) / (j - i) if b > a else 2.0
        for k in range(i, j):
            lines[k]["start"] = round(a + step * (k - i), 2)
            lines[k]["end"] = round(a + step * (k - i + 1), 2)
        i = j
    for k, line in enumerate(lines):
        if k + 1 < len(lines) and lines[k + 1]["start"] is not None and line["end"] > lines[k + 1]["start"]:
            line["end"] = lines[k + 1]["start"]
    return lines


# Things the speech model "hears" in music where nobody sings them: video sign-offs and subtitle credits it learnt from
# YouTube captions ("歌詞です", "ご視聴ありがとうございました", "다음 영상에서 만나요", "Thanks for watching"...). A
# stretch of words between two of the model's pauses that is only one of these (a few characters either side) is dropped.
NOT_SUNG = [re.compile(p) for p in (
    r"^歌詞(です)?$", r"^(ご視聴|ご覧(いただき)?)(ありがとう|有難う)(ございました|ございます)?$", r"^チャンネル登録", r"^(字幕|作詞|作曲|編曲)[:：]",
    r"^다음영상에서만나요$", r"^(시청|구독)해?주셔서감사합니다$", r"^구독과좋아요", r"^자막[:：]?", r"^(한국어)?자막(제공|by)",
    r"^(谢谢|謝謝|感谢|感謝)(观看|觀看|收看)$", r"^字幕(由|提供|製作|制作|[:：])", r"请不吝点赞|請不吝點贊", r"明镜与点点|明鏡與點點",
    r"^(thanks|thank you)( so much)? for watching$", r"^(please )?(like and |don't forget to )?subscribe( to (my|our|the|this) channel| and like( the video)?| for more( videos)?)?$", r"^subtitles by", r"amara\.org",
    r"^subtítulos (realizados )?por", r"^gracias por ver$", r"^sous-titr", r"^merci d'avoir regardé$",
    # subtitle and translation credits kept as a cue in a video's subtitles ("한글자막 by 한효주")
    r"^(한국어|한글|영어|영문)?\s*자막\s*(제공|제작|번역|by\b)", r"^(자막\s*)?번역\s*(by\b|[:：])", r"^(翻訳|字幕翻訳|訳)[:：]",
    r"^(翻译|翻譯)[:：]", r"^(english |korean |japanese |chinese )?(subs|subtitles|captions)( provided)? by\b",
    r"^(translation|translated|translator)( by\b|:)",
)]


def is_credit(text):
    """A line that is only a sign-off or a credit (see NOT_SUNG), not something sung."""
    bare = _bare(text or "")
    return bool(bare) and len(bare) <= 40 and any(p.search(bare) for p in NOT_SUNG)


def _bare(text):
    return re.sub(r"[\s,.!?、。！？「」『』~…・\-]+", "", text.lower()) if not re.search(r"[a-z]", text.lower()) else \
        re.sub(r"\s+", " ", re.sub(r"[,.!?…\-]+", "", text.lower())).strip()


def drop_not_sung(words):
    """The words without the stretches that are only a sign-off or a credit (see NOT_SUNG)."""
    out, seg = [], []

    def flush():
        if seg and not is_credit("".join(w["w"] for w in seg)):
            out.extend(seg)
        seg.clear()
    for w in words:
        if w.get("seg_start"):
            flush()
        seg.append(w)
    flush()
    if out and words and out[0] is not words[0]:
        out[0] = {**out[0], "seg_start": True}
    return out


# a line that is only a held sound: one vowel (or interjection) drawn out, in any script
HELD = re.compile(r"^(?:[あぁ]+|[いぃ]+|[うぅ]+|[えぇ]+|[おぉ]+|[アァ]+|[イィ]+|[ウゥ]+|[エェ]+|[オォ]+|[아]+|[오]+|[우]+|[啊]+|[哦]+|"
                  r"(?:a+h*)+|(?:o+h*)+|(?:u+h*)+|(?:wo+h*)+|(?:la)+)$")


def held_sound(text):
    """The vowel a held-sound line is made of ("ああああ" -> "あ", "oh oh" -> "o"), or None when it's words."""
    bare = re.sub(r"[\s,.!?、。！？~〜～ー…・\-]+", "", (text or "").lower())
    return bare[0] if bare and HELD.match(bare) else None


def looped(text, times=5):
    """The speech model stuck in a loop: one short sound (1-3 characters or a short word) said again and again
    ("ララララ…" heard in a part with no singing, Make Me Wonder 2:07)."""
    bare = re.sub(r"[\s,.!?、。！？~〜～ー…・\-]+", "", (text or "").lower())
    return bool(re.fullmatch(r"(.{1,3}?)\1{%d,}" % (times - 1), bare))


def too_fast(line, per_second=12):
    """More characters than anyone sings in the line's time (a line squeezed into almost no time)."""
    n = len(re.sub(r"\s+", "", line.get("text") or ""))
    length = (line.get("end") or 0) - (line.get("start") or 0)
    return n >= 6 and n > max(length, 0.0) * per_second


def join_held(lines, gap=0.3):
    """Neighbouring lines that are only the same held sound with no real gap between them become one line: one long
    sung "ああ" cut in two by the transcription's segments (Same Blue 1:52)."""
    out = []
    for l in lines:
        p = out[-1] if out else None
        if p and l.get("start") is not None and p.get("end") is not None and l["start"] - p["end"] <= gap \
                and held_sound(p["text"]) and held_sound(p["text"]) == held_sound(l["text"]):
            sep = " " if re.search(r"[a-z]", l["text"].lower()) else ""
            out[-1] = {**p, "end": max(p["end"], l.get("end") or l["start"]), "text": p["text"] + sep + l["text"]}
            continue
        out.append(dict(l))
    return out


def _width(text):
    """How long a line looks: a Latin letter takes about 0.6 of a Chinese, Japanese or Korean character."""
    return sum(0.6 if ord(c) < 0x250 else 1 for c in text)


def drop_unsung_end(lines, words, duration=None):
    """Lyrics longer than this recording (a short version): the lines after the last one heard, when what's left of the
    recording has no room for them (under a second each). -> the lines without them."""
    if not words:
        return lines
    end = words[-1]["e"]
    n = len(lines)
    while n and (lines[n - 1]["start"] >= end - 0.3 or lines[n - 1]["end"] - lines[n - 1]["start"] < 0.3 and lines[n - 1]["start"] > end - 5):
        n -= 1
    left = len(lines) - n
    return lines[:n] if n and left > 2 and (duration or end) - end < left else lines  # (one or two: words the model missed)


def lines_from_transcript(words, max_chars=28, gap=0.8):
    """Whisper words -> lyric lines, broken at pauses, punctuation, or when a line gets long."""
    words = drop_not_sung(words)
    lines, cur = [], []

    def flush():
        if cur:
            text = "".join(w["w"] for w in cur).strip()
            if text:
                lines.append({"start": round(cur[0]["s"], 2), "end": round(cur[-1]["e"], 2), "text": text})
        cur.clear()

    for w in words:
        if cur:
            pause = w["s"] - cur[-1]["e"]
            length = _width("".join(x["w"] for x in cur).strip())
            if pause > gap or length >= max_chars or w.get("seg_start") or (length > 8 and cur[-1]["w"].strip()[-1:] in ",.!?、。！？"):
                flush()
        cur.append(w)
    flush()
    for l in lines:
        l["text"] = re.sub(r"[,.、。]+$", "", l["text"]).strip()
    return join_held([l for l in lines if l["text"]])
