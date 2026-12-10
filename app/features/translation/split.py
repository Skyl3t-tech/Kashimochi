"""One sentence, several lyric lines: each line shows its own part of the translation, in order (DW-15).

Lyrics often run a sentence over two or three lines. Translated line by line, the parts can come out choppy; worse,
a service (or the local AI) can return the whole sentence's translation under each of its lines. Three pieces fix it:

- sentence_groups(): which lines belong together, from clear signs only (a line ending on a comma or a continuation
  mark, or an English line ending without a full stop before a line that starts in lower case). Lyrics in Korean,
  Japanese and Chinese seldom carry punctuation, so unmarked lines stay on their own there.
- split_text(): a sentence's translation cut into one part per line, in order, at natural breaks (after punctuation,
  then between words; by characters for Japanese and Chinese), in proportion to each source line's length.
- fix_repeats(): the symptom check, for every service: neighbouring lines whose translations are the same, or where
  one contains the other, are taken as one sentence and re-split from the longest translation.

Cache (table mt, keyed by the line's text): a line that comes back (a chorus) keeps the part from its first place in
the song, like the local AI's path already did. Plain logic, no imports from the app: tested by
build/checks/test_translation_split.py."""
import re

END = set(".!?。！？…‥」』)）\"'”’~～♪")
GO_ON = set(",，、;；:：-–—")
CJK_TARGETS = ("ja", "zh")  # targets cut by characters (no spaces between words)


def _norm(t):
    return re.sub(r"[\s\W_]+", "", (t or "").lower())


def sentence_groups(lines, lang):
    """[(first, last)] line spans, in order, covering every line once."""
    groups, start = [], 0
    for i, line in enumerate(lines):
        t = (line or "").rstrip()
        nxt = lines[i + 1].lstrip() if i + 1 < len(lines) else ""
        go_on = bool(t) and bool(nxt) and (
            t[-1] in GO_ON
            or (lang == "en" and t[-1] not in END and nxt[:1].islower()))
        if not go_on:
            groups.append((start, i))
            start = i + 1
    return groups


def joiner(lang):
    return "" if lang in ("ja", "zh") else " "


def _cjk(target):
    return (target or "").lower()[:2] in CJK_TARGETS


def split_text(text, weights, target=""):
    """text cut into len(weights) parts, in order, each about its weight's share; no part left empty when avoidable."""
    n = len(weights)
    text = (text or "").strip()
    if n <= 1 or not text:
        return [text] + [""] * (n - 1) if n else []
    cjk = _cjk(target)
    if cjk:
        # every position between characters may be cut; after punctuation is better
        cuts = [(i, 2 if text[i - 1] in GO_ON | END else 0) for i in range(1, len(text))]
    else:
        cuts = [(m.end(), 2 if text[m.start() - 1:m.start()] in GO_ON | END else 0) for m in re.finditer(r"\s+", text)]
    if len(cuts) < n - 1:  # too few places to cut: whole words first, the rest empty
        parts = text.split() if not cjk else list(text)
        return (parts + [""] * n)[:n - 1] + [" ".join(parts[n - 1:]) if not cjk else "".join(parts[n - 1:])]
    total = float(sum(max(w, 1) for w in weights))
    chosen, acc, last = [], 0.0, 0
    for k in range(n - 1):
        acc += max(weights[k], 1)
        want = len(text) * acc / total
        left = n - 1 - k - 1  # cuts still needed after this one
        options = [(p, b) for p, b in cuts if p > last and sum(1 for q, _ in cuts if q > p) >= left]
        # nearest to the wanted place, a punctuation break preferred within ~15 % of the text
        p, _ = min(options, key=lambda c: abs(c[0] - want) - (0.15 * len(text) if c[1] else 0))
        chosen.append(p)
        last = p
    bounds = [0] + chosen + [len(text)]
    return [text[a:b].strip() for a, b in zip(bounds, bounds[1:])]


def _same_sentence(a, b):
    na, nb = _norm(a), _norm(b)
    if len(na) < 4 or len(nb) < 4:
        return False
    return na == nb or na in nb or nb in na


def fix_repeats(src, out, target=""):
    """out with every run of neighbouring repeated translations re-split across its lines. -> (new out, changed indexes)."""
    out = list(out)
    changed, i = set(), 0
    while i < len(out):
        j = i
        while j + 1 < len(out) and out[j + 1] and out[i] and _same_sentence(out[i], out[j + 1]) \
                and _norm(src[j + 1]) != _norm(src[i]):  # a line sung twice in a row may well translate the same
            j += 1
        if j > i:
            whole = max(out[i:j + 1], key=len)
            parts = split_text(whole, [len(s or "") for s in src[i:j + 1]], target)
            for k, p in enumerate(parts):
                if out[i + k] != p:
                    out[i + k] = p
                    changed.add(i + k)
        i = j + 1
    return out, changed


def split_groups(lines, lang, group_out, target=""):
    """Per-line translations from one translation per sentence group (sentence_groups' order)."""
    res = []
    for (a, b), t in zip(sentence_groups(lines, lang), group_out):
        res += split_text(t, [len(lines[k] or "") for k in range(a, b + 1)], target) if b > a else [t]
    return res
