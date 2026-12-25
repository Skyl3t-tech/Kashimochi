"""When each line, word and character is sung: from the transcription, the melody, or word timings set by hand.

karaoke_times(): Provenance: tobi-engine 0.72.0, tobi_engine/timing.py lines 9–79, written by V; published under this repo's GPL-3.0 on 2026-12-19 (F23 "publish")
(the heard characters near a line found by halving when they're in song order, not by going through all of them).
voice_gaps(), snap_to_voice(): Provenance: tobi-engine 0.72.0, tobi_engine/timing.py lines 189–258, written by V; published under this repo's GPL-3.0 on 2026-12-19 (F17 "publish")
(code unchanged).
"""
import bisect
import difflib
import re

KEEP = re.compile(r"[^\s\.,!?、。！？…~〜・\-—'\"“”‘’()（）「」『』\[\]]")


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
    starts = [h[1] for h in heard]
    ordered = all(a <= b for a, b in zip(starts, starts[1:]))  # (in song order: each line's part found by halving)
    for l in lines:
        st, en, segs = l.get("start"), l.get("end"), l.get("segs") or []
        if st is None or en is None or en <= st or not segs:
            continue
        chars = [(si, c.lower()) for si, sg in enumerate(segs) for c in sg.get("t", "") if KEEP.match(c)]
        if not chars:
            continue
        if ordered:  # the same as below, without going through every heard character for every line
            near = heard[bisect.bisect_left(starts, st - 1.0):bisect.bisect_right(starts, en + 0.5)]
        else:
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


SPREAD_P = 0.9  # the probability plat/android_ml.py spread_words gives each word


def spread(words):
    """True for a transcription made on a phone: its speech model times whole phrases, and each phrase's time was shared
    out over its words by their length (a computer's model times every word, each with its own probability)."""
    return bool(words) and all(w.get("p") == SPREAD_P for w in words)


def mark_guessed(lines):
    """Lines whose words were only given a share of the phrase (not lined up with the voice, nor timed by hand): the
    window lights each word whole, as an even fill along the line looked wrong (V, 24 Dec)."""
    for l in lines:
        if l.get("kt") and not l.get("kt_fa") and not l.get("kt_hand"):
            l["kt_guess"] = True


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


# ---------- where nobody sings (V, 2026-12-14: "timing is still off when there's no vocals, like in interludes or
# breaks"): lyrics never start in an instrumental part; the line after one starts where the singing comes back
def voice_gaps(frames, hop, min_gap=1.5, min_voiced=0.3):
    """[(start, end)] of the stretches with no singing, from the sung pitch (frames: 0 = no voice; the melody
    worked out from the separated voice). Bits of voice shorter than min_voiced (a breath, a click) don't count."""
    runs, i, n = [], 0, len(frames)
    while i < n:  # voiced runs
        if frames[i]:
            j = i
            while j < n and frames[j]:
                j += 1
            if (j - i) * hop >= min_voiced:
                runs.append((i * hop, j * hop))
            i = j
        else:
            i += 1
    gaps, last = [], 0.0
    for a, b in runs:
        if a - last >= min_gap:
            gaps.append((round(last, 2), round(a, 2)))
        last = b
    if n * hop - last >= min_gap:
        gaps.append((round(last, 2), round(n * hop, 2)))
    return gaps


def snap_to_voice(lines, gaps, slack=0.3):
    """A line (or the rest of it) timed inside a stretch with no singing is moved to where the singing comes back;
    what follows in the line keeps its spacing, squeezed if it would run into the next line."""
    if not gaps:
        return lines
    starts = [g[0] for g in gaps]

    def gap_at(t):
        k = bisect.bisect_right(starts, t) - 1
        if k >= 0 and gaps[k][0] <= t < gaps[k][1] - slack:
            return gaps[k]
        return None

    timed = [l for l in lines if l.get("start") is not None]
    for n, l in enumerate(timed):
        nxt = next((x for x in timed[n + 1:] if x.get("start") is not None), None)
        limit = nxt["start"] if nxt else float("inf")
        cells = [c for seg in (l.get("kt") or []) for c in seg]
        if not cells:
            g = gap_at(l["start"])
            if g:
                d = g[1] - l["start"]
                l["start"], l["end"] = round(l["start"] + d, 2), round(min((l.get("end") or l["start"]) + d, limit), 2)
            continue
        for _ in range(4):  # (a line can cross more than one break)
            k = next((i for i, c in enumerate(cells) if gap_at(c[0])), None)
            if k is None:
                break
            g = gap_at(cells[k][0])
            d = g[1] - cells[k][0]
            if g[1] >= limit - 0.1:
                break  # nowhere to go before the next line
            rest = cells[k:]
            end = rest[-1][1] + d
            room = limit - 0.05
            f = (room - g[1]) / (end - g[1]) if end > room and end > g[1] else 1.0
            for c in rest:
                a0, b0 = c[0] + d, c[1] + d
                c[0], c[1] = round(g[1] + (a0 - g[1]) * f, 3), round(g[1] + (b0 - g[1]) * f, 3)
            l["snapped"] = True
        if cells:
            l["start"] = round(min(l["start"], cells[0][0]) if not gap_at(l["start"]) else cells[0][0], 2)
            l["end"] = round(max(cells[-1][1], min(l.get("end") or 0, limit)), 2)
    return lines
