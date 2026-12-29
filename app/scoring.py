"""Picks the stand-out words of a song: words you don't know yet, common enough to be worth
learning at your level, with extra weight for words the song repeats."""

# how common (zipf) the words worth learning are at each level: 7 = the most common words, 3 = rare
BANDS = {"beginner": (4.8, 7.6), "intermediate": (3.8, 5.4), "advanced": (2.0, 4.4)}
LEVELS = [("beginner", "Beginner — the most common words"), ("intermediate", "Intermediate — everyday words"),
          ("advanced", "Advanced — less common words")]


def collect(lines):
    """lemma -> {pos, name, count, lines: [idx], surface}"""
    words = {}
    for line in lines:
        for seg in line["segs"]:
            for w in seg.get("w", []):
                e = words.setdefault(w["k"], {"pos": w.get("p", ""), "name": bool(w.get("n")), "count": 0, "lines": [],
                                              "surface": seg["t"], "r": w.get("r", ""), "h": w.get("h", "")})
                e["count"] += 1
                if line["idx"] not in e["lines"]:
                    e["lines"].append(line["idx"])
    return words


def band_fit(z, level):
    """1 inside the level's band. Words rarer than the band fade out slowly (still worth knowing);
    words more common than it fade out fast, and count against the word (too easy for the level)."""
    lo, hi = BANDS.get(level, BANDS["beginner"])
    if lo <= z <= hi:
        return 1.0
    if z < lo:
        return max(0.0, 1.0 - (lo - z) / 1.5)
    if level == "beginner":
        return max(0.0, 1.0 - (z - hi) / 1.5)
    return max(-1.5, 1.0 - (z - hi) / 0.4)


def pick(language, lines, vocab, in_decks, level="beginner", limit=12, include_names=False):
    level = level if level in BANDS else "beginner"
    """Every word of the song with its status and score; the best new ones have picked=True."""
    out, words = [], collect(lines)
    facts = language.facts(words)
    for lemma, e in words.items():
        if language.is_noise(lemma):
            continue
        status = "deck" if lemma in in_decks else vocab.get(lemma, "new")
        z, has_entry, _ = facts[lemma]
        score = 2.0 * band_fit(z, level) + 0.35 * min(e["count"], 6)
        if e["pos"] in ("verb", "adjective", "na-adjective"):
            score += 0.3
        if e["pos"] in ("pronoun", "determiner"):
            score -= 0.8
        if not has_entry:
            score -= 1.5
        if z == 0:
            score -= 1.0
        if e["name"] and not include_names:
            score -= 3.0
        out.append({"lemma": lemma, "pos": e["pos"], "name": e["name"], "count": e["count"], "lines": e["lines"],
                    "surface": e["surface"], "r": e["r"], "h": e["h"], "zipf": z, "status": status, "score": round(score, 2),
                    "has_entry": has_entry})
    out.sort(key=lambda w: (-w["score"], w["lines"][0]))
    n = 0
    for w in out:
        w["picked"] = False
        too_easy = level != "beginner" and w["zipf"] > BANDS[level][1] + 0.6
        if w["status"] == "new" and n < limit and w["score"] > 1.0 and w["has_entry"] and not too_easy and \
                (include_names or not w["name"]):
            w["picked"] = True
            n += 1
    return out


def known_share(language, lines, vocab, in_decks):
    words = collect(lines)
    language.facts(words)  # all at once: is_noise asks for them one by one
    lemmas = [l for l in words if not language.is_noise(l)]
    if not lemmas:
        return 0.0
    known = sum(1 for l in lemmas if l in in_decks or vocab.get(l) in ("known", "ignored"))
    return round(known / len(lemmas), 3)
