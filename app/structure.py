"""A song's parts (intro, verse, pre-chorus, chorus, bridge, instrumental, outro) from its sound and its timed lyrics
(V, 22 Dec: practice needs Verse 1, Chorus, Verse 2… in order, a first pass the person can correct).

Why the sound: a chorus often comes back with other words (YOASOBI's アイドル), so the lyrics alone (sections.py)
can't find it; the chords and the sound of the band do come back.

How:
1. The song in bars (the beat model's downbeats, beats.py). For each beat, its chroma (how much of each of the 12
   notes is heard) and its loudness; a bar is its beats' chroma one after the other, so a bar is its chords in order.
2. Where the song changes: the "novelty" of a bar-by-bar similarity matrix (a checkerboard kernel slid along the
   diagonal, Foote 2000), plus every place the singing starts or stops (lyric lines). Boundaries are kept 4 bars or
   more apart, and a part never starts in the middle of a line.
3. Which parts are the same: two parts are the same when their bars, side by side from the start, are similar
   (the best of a few small shifts), with the threshold set from this song's own similarities. Groups join only
   when their parts are alike on average (one part that looks like both a verse and the chorus no longer chains
   them together), and two sung parts that share most of their words are the same part (version 2, deep work
   22 Dec: Idol's rap verse and Monster's second verse had been called choruses).
4. Names: parts without singing are the intro, an instrumental or the outro. Of the sung groups, the chorus is the
   one heard most often and loudest; the group sung most often right before a chorus is the pre-chorus; the first
   other group is the verse; a sung part heard once, late in the song, is the bridge. Verses and choruses are
   numbered in order.

    find(audio, sr, beats, downbeats, lines, duration) -> [{"kind", "n", "start", "end"}]

Written for 2.0 (V, 22 Dec); numpy only, no engine code.
"""
import re

import numpy as np

VERSION = 2           # bump when the way parts are found changes: kept answers are found again
KINDS = ("intro", "verse", "prechorus", "chorus", "bridge", "instrumental", "outro", "part")
MIN_BARS = 4          # a part is at least this many bars long
KERNEL = 8            # bars on each side of the novelty kernel
FFT, HOP = 4096, 1024
LYRIC_SAME = 0.5      # two sung parts sharing this much of their words are the same part
_CJK = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uf900-\ufaff]")
LYRIC_MIN = 8         # letter pairs a part needs before its words are compared
NBANDS = 16           # the sound's colour: loudness in 16 bands from 60 Hz to 10 kHz


def chroma(audio, sr):
    """(frames x 12) chroma and (frames,) loudness, HOP samples per frame."""
    a = np.asarray(audio, np.float32)
    if len(a) < FFT:
        a = np.pad(a, (0, FFT - len(a)))
    n = 1 + (len(a) - FFT) // HOP
    win = np.hanning(FFT).astype(np.float32)
    freqs = np.fft.rfftfreq(FFT, 1 / sr)
    keep = (freqs > 60) & (freqs < 4200)
    pc = (np.round(12 * np.log2(freqs[keep] / 440.0)) + 9) % 12  # pitch class of each kept bin (A = 9)
    m = np.zeros((keep.sum(), 12), np.float32)
    m[np.arange(keep.sum()), pc.astype(int)] = 1
    edges = np.geomspace(60, 10000, NBANDS + 1)
    bands = [(freqs >= lo) & (freqs < hi) for lo, hi in zip(edges, edges[1:])]
    out, loud = np.zeros((n, 12), np.float32), np.zeros(n, np.float32)
    tim = np.zeros((n, NBANDS), np.float32)
    step = 512  # frames at a time (memory)
    for s in range(0, n, step):
        idx = np.arange(s, min(n, s + step))
        frames = np.stack([a[i * HOP:i * HOP + FFT] for i in idx]) * win
        mag = np.abs(np.fft.rfft(frames, axis=1))
        out[idx] = np.log1p(10 * mag[:, keep]) @ m
        loud[idx] = np.sqrt((frames ** 2).mean(axis=1))
        tim[idx] = np.stack([np.log1p(100 * mag[:, b].mean(axis=1)) for b in bands], axis=1)
    return out, loud, tim


def bars_from(beats, downbeats, duration):
    """[(start, end, [beat times])] for each bar; beats before the first downbeat make a bar of their own."""
    beats = sorted(beats)
    down = sorted(downbeats) or beats[::4]
    edges = list(down) + [duration]
    out = []
    if beats and down and beats[0] < down[0] - 0.05:
        out.append((beats[0], down[0], [b for b in beats if b < down[0]]))
    for a, b in zip(edges, edges[1:]):
        if b - a > 0.2:
            out.append((a, b, [x for x in beats if a - 0.02 <= x < b - 0.02] or [a]))
    return out


def bar_features(ch, loud, tim, bars, sr, per_bar=4):
    """(bars x 12*per_bar) chords-in-order features, L2-normalised; (bars x NBANDS) the sound's colour; each bar's
    loudness."""
    fps = sr / HOP
    feats, en, col = [], [], []
    for start, end, bts in bars:
        cuts = list(np.linspace(start, end, per_bar + 1))
        v = []
        for a, b in zip(cuts, cuts[1:]):
            i, j = int(a * fps), max(int(a * fps) + 1, int(b * fps))
            seg = ch[i:j]
            c = seg.mean(axis=0) if len(seg) else np.zeros(12, np.float32)
            c = c - c.mean()
            v.append(c / (np.linalg.norm(c) + 1e-6))
        f = np.concatenate(v)
        feats.append(f / (np.linalg.norm(f) + 1e-6))
        i, j = int(start * fps), max(int(start * fps) + 1, int(end * fps))
        en.append(float(loud[i:j].mean()) if i < len(loud) else 0.0)
        col.append(tim[i:j].mean(axis=0) if i < len(tim) else np.zeros(NBANDS, np.float32))
    col = np.array(col, np.float32)
    col = (col - col.mean(axis=0)) / (col.std(axis=0) + 1e-6)
    col = col / (np.linalg.norm(col, axis=1, keepdims=True) + 1e-6)
    return np.array(feats, np.float32), col, np.array(en, np.float32)


def zscore(S):
    off = S[~np.eye(len(S), dtype=bool)]
    return (S - off.mean()) / (off.std() + 1e-6)


def novelty(S, k=KERNEL):
    """Foote's checkerboard novelty along the diagonal of a similarity matrix."""
    n = len(S)
    g = np.outer(np.hanning(2 * k + 2)[1:-1], np.hanning(2 * k + 2)[1:-1])
    sign = np.ones((2 * k, 2 * k))
    sign[:k, k:] = sign[k:, :k] = -1
    kern = g * sign
    P = np.pad(S, k, mode="edge")  # (the song's ends continue as they are: no change seen there)
    nov = np.array([(P[i:i + 2 * k, i:i + 2 * k] * kern).sum() for i in range(n)])
    nov = np.maximum(nov, 0)
    return nov / (np.percentile(nov, 98) + 1e-9)


def _sung(bars, lines):
    """For each bar, the share of it covered by sung lines."""
    out = np.zeros(len(bars))
    for i, (a, b, _) in enumerate(bars):
        cov = sum(max(0.0, min(b, ln["end"]) - max(a, ln["start"])) for ln in lines)
        out[i] = min(1.0, cov / max(1e-6, b - a))
    return out


def boundaries(S, sung, lines, bars):
    """Bar indexes where parts start."""
    n = len(S)
    nov = novelty(S, min(KERNEL, max(2, n // 8)))
    score = nov.copy()
    # the singing starting or stopping is a strong hint
    for i in range(1, n):
        if (sung[i] > 0.3) != (sung[i - 1] > 0.3):
            score[i] += 0.6
    # a pause between lines (a breath of a bar or more) is a hint too
    starts = [ln["start"] for ln in lines]
    for i in range(1, n):
        a = bars[i][0]
        before = [ln for ln in lines if ln["end"] <= a + 0.3]
        if before and any(abs(s - a) < 0.6 for s in starts) and a - max(x["end"] for x in before) > 0.8:
            score[i] += 0.3
    cand = sorted(range(1, n), key=lambda i: -score[i])
    keep = [0]
    for i in cand:
        if score[i] < 0.35:
            break
        if all(abs(i - j) >= MIN_BARS for j in keep) and n - i >= 2:
            keep.append(i)
    return sorted(keep)


def _seg_sim(S, a, b):
    """How alike two parts (bar ranges) are: bars side by side from their starts, best of small shifts."""
    (a0, a1), (b0, b1) = a, b
    best = -1.0
    for sh in (-2, -1, 0, 1, 2):
        L = min(a1 - a0, b1 - b0 - sh) if sh >= 0 else min(a1 - a0 + sh, b1 - b0)
        if L < 2:
            continue
        ia = np.arange(a0 + max(0, -sh), a0 + max(0, -sh) + L)
        ib = np.arange(b0 + max(0, sh), b0 + max(0, sh) + L)
        ia, ib = ia[(ia < a1) & (ib < b1)], ib[(ia < a1) & (ib < b1)]
        if len(ia) >= 2:
            best = max(best, float(S[ia, ib].mean()))
    return best


def _grams(text):
    """A part's words as a set, for comparing lyrics: whole words where words are spaced (English, Korean…), pairs of
    letters in Japanese and Chinese (no spaces). Letter pairs in English would make any two verses look alike."""
    out = set()
    for w in re.findall(r"\w+", (text or "").lower()):
        if _CJK.search(w):
            out.update(w[k:k + 2] for k in range(len(w) - 1))
        elif len(w) > 1:
            out.add(w)
    return out


def lyric_sim(a, b):
    """How much of the shorter part's words the other one sings too (0 to 1); None when either has too few words."""
    if min(len(a), len(b)) < LYRIC_MIN:
        return None
    return len(a & b) / min(len(a), len(b))


def group(S, segs, sung_seg, words=None):
    """A group number per part: parts alike, and both sung or both not, share one. Two sung parts that share most of
    their words (a chorus sung again) are the same part whatever the sound says."""
    n = len(segs)
    off = S[~np.eye(len(S), dtype=bool)]
    thr = float(np.percentile(off, 80)) if off.size else 0.5
    sim = np.full((n, n), -1.0)
    for i in range(n):
        for j in range(i + 1, n):
            if sung_seg[i] == sung_seg[j]:
                sim[i, j] = sim[j, i] = _seg_sim(S, segs[i], segs[j])
                ls = lyric_sim(words[i], words[j]) if words and sung_seg[i] else None
                if ls is not None and ls >= LYRIC_SAME:
                    sim[i, j] = sim[j, i] = max(sim[i, j], thr + 2.0)
    # average linkage: two groups join only when their parts are alike on average (single linkage chained a verse
    # into the chorus through one part that looked like both)
    groups = [[i] for i in range(n)]
    while len(groups) > 1:
        best, pair = thr, None
        for x in range(len(groups)):
            for y in range(x + 1, len(groups)):
                v = [sim[i, j] for i in groups[x] for j in groups[y]]
                m = float(np.mean(v))
                if min(v) > -1.0 and m >= best:
                    best, pair = m, (x, y)
        if pair is None:
            break
        x, y = pair
        groups[x] += groups.pop(y)
    gid = {i: k for k, grp in enumerate(sorted(groups, key=min)) for i in grp}
    return [gid[i] for i in range(n)]


def name(segs, groups, sung_seg, energy):
    """kind per part."""
    n = len(segs)
    kinds = [None] * n
    sung_groups = {}
    for i in range(n):
        if sung_seg[i]:
            sung_groups.setdefault(groups[i], []).append(i)
    chorus = None
    if sung_groups:
        def strength(gid):
            idx = sung_groups[gid]
            return (len(idx) >= 2, len(idx) * float(np.mean([energy[i] for i in idx])))
        best = max(sung_groups, key=strength)
        if len(sung_groups[best]) >= 2:
            chorus = best
    pre = None
    if chorus is not None:
        before = {}
        for i in range(1, n):
            # verse, then pre-chorus, then chorus: a group is only the pre-chorus when another sung part comes before it
            if groups[i] == chorus and sung_seg[i - 1] and groups[i - 1] != chorus and i >= 2 and sung_seg[i - 2] \
                    and groups[i - 2] not in (chorus, groups[i - 1]):
                before[groups[i - 1]] = before.get(groups[i - 1], 0) + 1
        if before:
            gid, k = max(before.items(), key=lambda x: x[1])
            if k >= 2:
                pre = gid
    first_chorus = next((i for i in range(n) if groups[i] == chorus), n)
    second_chorus = next((i for i in range(first_chorus + 1, n) if groups[i] == chorus), n)
    for i in range(n):
        if not sung_seg[i]:
            kinds[i] = "intro" if i == 0 else "outro" if all(not sung_seg[j] for j in range(i, n)) else "instrumental"
        elif groups[i] == chorus:
            kinds[i] = "chorus"
        elif groups[i] == pre:
            kinds[i] = "prechorus"
        elif len(sung_groups.get(groups[i], [])) == 1 and i > second_chorus and "bridge" not in kinds:
            kinds[i] = "bridge"  # one bridge per song; later one-off parts are verses
        else:
            kinds[i] = "verse"
    return kinds


def merge_same(parts):
    """Next to each other with the same kind (and not numbered apart): one part."""
    out = []
    for p in parts:
        if out and out[-1]["kind"] == p["kind"] and p["kind"] in ("intro", "instrumental", "outro", "prechorus", "bridge"):
            out[-1]["end"] = p["end"]
        else:
            out.append(dict(p))
    return out


def number(parts):
    """Verse 1, Verse 2…; Chorus 1, 2…; a verse right after a verse is the same verse going on."""
    nv = nc = 0
    for i, p in enumerate(parts):
        if p["kind"] == "verse":
            if not (i and parts[i - 1]["kind"] == "verse"):
                nv += 1
            p["n"] = nv
        elif p["kind"] == "chorus":
            if not (i and parts[i - 1]["kind"] == "chorus"):
                nc += 1
            p["n"] = nc
        else:
            p["n"] = None
    out = []
    for p in parts:  # two halves of one verse (or chorus) side by side: one part
        if out and p["kind"] in ("verse", "chorus") and out[-1]["kind"] == p["kind"] and out[-1]["n"] == p["n"]:
            out[-1]["end"] = p["end"]
        else:
            out.append(p)
    return out


def snap(t, lines, window):
    """A part's start moved onto the line that starts nearest to it (within window seconds)."""
    near = [ln["start"] for ln in lines if abs(ln["start"] - t) <= window]
    return min(near, key=lambda s: abs(s - t)) if near else t


def find(audio, sr, beats, downbeats, lines, duration):
    lines = sorted([ln for ln in lines if ln.get("start") is not None and ln.get("end") is not None], key=lambda x: x["start"])
    bars = bars_from(beats, downbeats, duration)
    if len(bars) < 2 * MIN_BARS:
        return []
    ch, loud, tim = chroma(audio, sr)
    F, C, energy = bar_features(ch, loud, tim, bars, sr)
    S = zscore(F @ F.T) + zscore(C @ C.T)  # chords and the sound's colour, each on this song's own scale
    sung = _sung(bars, lines)
    starts = boundaries(S, sung, lines, bars)
    segs = [(a, b) for a, b in zip(starts, starts[1:] + [len(bars)])]
    sung_seg = [bool(sung[a:b].mean() > 0.25) for a, b in segs]
    seg_energy = [float(energy[a:b].mean()) for a, b in segs]
    words = [_grams(" ".join(ln.get("text") or "" for ln in lines
                              if bars[a][0] - 0.5 <= ln["start"] < bars[b - 1][1] - 0.5)) for a, b in segs]
    groups = group(S, segs, sung_seg, words)
    kinds = name(segs, groups, sung_seg, seg_energy)
    bar_len = float(np.median([b - a for a, b, _ in bars]))
    parts = []
    for (a, b), k in zip(segs, kinds):
        start = bars[a][0] if a else 0.0
        if k not in ("intro", "instrumental", "outro") and a:
            start = snap(start, lines, bar_len)
        parts.append({"kind": k, "start": round(start, 2), "end": round(bars[b - 1][1], 2)})
    for p, q in zip(parts, parts[1:]):
        p["end"] = q["start"]
    parts[-1]["end"] = round(float(duration), 2)
    return number(merge_same(parts))
