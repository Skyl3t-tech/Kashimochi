"""A song's sections (intro, verse, chorus, break, outro) found from its timed lyrics (F14). Only the lyrics are used:
no music-structure model.

How: the lines are grouped into blocks (a new block after a pause in the singing); a block whose lines come back in
another block (most of its lines, same words) is a chorus when it's the group sung most often; the other blocks are
verses, numbered. Long stretches without singing become the intro, breaks and the outro. Nothing repeats: "Part 1,
2, ...". Sections marked by hand in the Studio (songs.sections) always come first; these are only the suggestion.

    find(lines, duration) -> [{"kind": "intro"|"verse"|"chorus"|"break"|"outro"|"part", "n": number or None,
                               "start", "end", "lines": [first idx, last idx] or None}]

Provenance: tobi-engine 0.72.0, tobi_engine/sections.py lines 1–85, written by V; published under this repo's GPL-3.0 on 2026-12-19 (F14 "publish")
(the docstring reworded for this app; the code unchanged).
"""
import re

GAP = 2.5        # a pause in the singing longer than this (s) starts a new block
LONG_GAP = 8.0   # ...and longer than this is a break of its own
EDGE = 5.0       # music before the first line / after the last one, longer than this: intro / outro
SAME = 0.6       # two blocks are the same part when this share of the shorter one's lines come back in the other
_WORD = re.compile(r"[^\w\s]+", re.UNICODE)


def _norm(text):
    return " ".join(_WORD.sub(" ", (text or "").lower()).split())


def _blocks(lines):
    out, cur = [], []
    for ln in lines:
        if cur and ln["start"] - cur[-1]["end"] > GAP:
            out.append(cur)
            cur = []
        cur.append(ln)
    if cur:
        out.append(cur)
    return out


def _same(a, b):
    """Whether two blocks are the same part: most lines of the shorter one are in the other."""
    na, nb = [_norm(x["text"]) for x in a], [_norm(x["text"]) for x in b]
    na, nb = [t for t in na if t], [t for t in nb if t]
    if not na or not nb:
        return False
    short, other = (na, set(nb)) if len(na) <= len(nb) else (nb, set(na))
    return sum(1 for t in short if t in other) / len(short) >= SAME


def find(lines, duration=None):
    lines = sorted((dict(x) for x in lines or [] if x.get("start") is not None and x.get("end") is not None
                    and (x.get("text") or "").strip()), key=lambda x: x["start"])
    if not lines:
        return []
    blocks = _blocks(lines)
    # group the blocks that are the same part; the group sung most often (at least twice) is the chorus
    group = list(range(len(blocks)))
    for i in range(len(blocks)):
        for j in range(i):
            if group[j] == j and _same(blocks[i], blocks[j]):
                group[i] = j
                break
    counts = {}
    for g in group:
        counts[g] = counts.get(g, 0) + 1
    best = max(counts.items(), key=lambda kv: (kv[1], -kv[0]))
    chorus = best[0] if best[1] >= 2 else None
    first = lines[0]["start"]
    out, n_verse, end = [], 0, first
    if first > EDGE:
        out.append({"kind": "intro", "n": None, "start": 0.0, "end": round(first, 2), "lines": None})
    for b, g in zip(blocks, group):
        start, stop = b[0]["start"], b[-1]["end"]
        if out and start - end > LONG_GAP:
            out.append({"kind": "break", "n": None, "start": round(end, 2), "end": round(start, 2), "lines": None})
        if chorus is None:
            kind, n = "part", sum(1 for x in out if x["kind"] == "part") + 1
        elif g == chorus:
            kind, n = "chorus", sum(1 for x in out if x["kind"] == "chorus") + 1
        else:
            n_verse += 1
            kind, n = "verse", n_verse
        out.append({"kind": kind, "n": n, "start": round(start, 2), "end": round(stop, 2),
                    "lines": [b[0].get("idx"), b[-1].get("idx")]})
        end = stop
    if duration and duration - end > EDGE:
        out.append({"kind": "outro", "n": None, "start": round(end, 2), "end": round(float(duration), 2), "lines": None})
    return out
