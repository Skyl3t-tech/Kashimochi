"""The same song twice in the library: found by its sound, or by its title, artist and length (F06).

A song's id says where it came from (a video's id, or a file's content), so the same song from YouTube and from your
own MP3, or from two files, gets two ids. This finds them:
- by sound: a fingerprint of each song (12 pitch classes, 5 times a second, on ffmpeg's samples) and the best match
  over every offset (a music video's intro doesn't hide the song). Same recording: score near 1; other songs near 0.
  Not for a live version or a cover (another recording: that's what the title match is for);
- by title: the names cleaned ("(Official MV)", "[4K]", "feat. …", case, punctuation) and the lengths within 5 s or 4 %
  (a music video: up to 45 s longer, for its intro and ending).

Nothing is merged or deleted here: you decide. An answer is kept (song_pairs), so the same pair isn't asked again;
"same" links the newer song to the older one (songs.same_as), and the library shows them as one.

    songmatch.ensure_print(store, sid)            # the song's fingerprint (made once, kept in song_prints)
    songmatch.lookalikes(store, sid)              # -> [{"id", "title", "artist", "how": "sound"|"title", "score", "offset"}]
    songmatch.answer(store, a, b, same=True)      # your answer
    songmatch.scan(store, progress, stop)         # every song: fingerprints, then the groups found
    python songmatch.py <items.json> <out.jsonl> <parent pid>   # many fingerprints in a process of their own (F10)

Provenance: tobi-engine 0.72.0, tobi_engine/songmatch.py lines 1–324, written by V; published under this repo's GPL-3.0 on 2026-12-19 (F06 "publish")
Adapted: this app's store (library.db) and ffmpeg; only songs (not clips) are compared; the work process is this
script itself (the app's worker lines "@@ fraction eta text") in place of the engine's work.run, and the scan makes
the fingerprints in-process when no worker can run (the phone).
"""
import json
import os
import re
import subprocess
import sys
import time
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import AUDIO, NO_WINDOW, tool  # noqa: E402
from infra import log  # noqa: E402

SR = 11025            # Hz: enough for pitch classes, small to read
WIN, HOP = 4096, 2205  # 0.37 s windows, 5 a second
MAX_SECONDS = 600
MIN_OVERLAP = 25 * SR // HOP  # frames: at least 25 s heard together
SAME = 0.55           # sound score from which two songs are the same recording (measured on V's songs)
VERSION = 1           # of the fingerprint (a new method makes new ones)
BATCH = 20            # missing fingerprints from which scan makes them in a process of their own


# ------------------------------------------------------------------ the fingerprint
def _chroma_matrix():
    import numpy as np
    freqs = np.fft.rfftfreq(WIN, 1 / SR)
    m = np.zeros((12, len(freqs)), np.float32)
    ok = (freqs >= 80) & (freqs <= 5000)
    pc = np.round(12 * np.log2(freqs[ok] / 440.0)).astype(int) % 12
    m[pc, np.flatnonzero(ok)] = 1.0
    return m


_CHROMA = None


def fingerprint_audio(x):
    """Mono samples at SR -> the fingerprint: frames × 12, each frame centred and of unit length, as int8."""
    import numpy as np
    global _CHROMA
    if _CHROMA is None:
        _CHROMA = _chroma_matrix()
    if len(x) < WIN:
        return np.zeros((0, 12), np.int8)
    n = 1 + max(0, (len(x) - WIN) // HOP)
    win = np.hanning(WIN).astype(np.float32)
    out = np.zeros((n, 12), np.float32)
    for s in range(0, n, 256):  # in pieces: a 10-minute song stays small in memory
        idx = (np.arange(s, min(n, s + 256))[:, None] * HOP + np.arange(WIN)[None, :])
        spec = np.abs(np.fft.rfft(x[idx] * win, axis=1)).astype(np.float32)
        out[s:s + len(idx)] = np.log1p(spec @ _CHROMA.T * 10)
    out -= out.mean(axis=1, keepdims=True)
    norm = np.linalg.norm(out, axis=1, keepdims=True)
    quiet = norm[:, 0] < 1e-3
    out /= np.maximum(norm, 1e-6)
    out[quiet] = 0
    return np.round(out * 127).astype(np.int8)


def decode(path):
    """The first MAX_SECONDS of a sound or video file, mono at SR (float32). RuntimeError when ffmpeg can't read it."""
    import numpy as np
    p = subprocess.run([tool("ffmpeg"), "-v", "error", "-nostdin", "-t", str(MAX_SECONDS), "-i", str(path), "-vn",
                        "-f", "f32le", "-ac", "1", "-ar", str(SR), "-"],
                       capture_output=True, creationflags=NO_WINDOW, stdin=subprocess.DEVNULL)
    if p.returncode != 0:
        raise RuntimeError("couldn't read the sound: " + p.stderr.decode("utf-8", "replace")[-200:])
    return np.frombuffer(p.stdout, dtype=np.float32)


def fingerprint(path):
    return fingerprint_audio(decode(path))


def compare(a, b):
    """Two fingerprints -> (score, offset in seconds of b against a). score: the mean likeness of their frames at the
    best offset (1 = the same, about 0 = unrelated), over at least MIN_OVERLAP frames and half of the shorter song."""
    import numpy as np
    if len(a) < MIN_OVERLAP or len(b) < MIN_OVERLAP:
        return 0.0, 0.0
    A, B = a.astype(np.float32) / 127, b.astype(np.float32) / 127
    n = 1 << int(np.ceil(np.log2(len(A) + len(B))))
    corr = np.zeros(n, np.float32)
    for k in range(12):  # cross-correlation of each pitch class, all offsets at once
        corr += np.fft.irfft(np.fft.rfft(A[:, k], n) * np.conj(np.fft.rfft(B[:, k], n)), n).astype(np.float32)
    lags = np.concatenate([np.arange(0, len(A)), np.arange(-(len(B) - 1), 0)])
    vals = np.concatenate([corr[:len(A)], corr[n - (len(B) - 1):]])
    overlap = np.minimum(len(A), lags + len(B)) - np.maximum(0, lags)
    ok = overlap >= max(MIN_OVERLAP, min(len(A), len(B)) // 2)  # half of the shorter one at least (few frames: chance)
    if not ok.any():
        return 0.0, 0.0
    score = np.where(ok, vals / np.maximum(overlap, 1), -1)
    i = int(np.argmax(score))
    return float(score[i]), float(lags[i] * HOP / SR)


def _to_blob(fp):
    return bytes([VERSION]) + fp.tobytes()


def _from_blob(blob):
    import numpy as np
    if not blob or blob[0] != VERSION:
        return None
    return np.frombuffer(bytes(blob[1:]), np.int8).reshape(-1, 12)


# ------------------------------------------------------------------ names
_NOISE = re.compile(r"[\(\[【（「『][^\)\]】）」』]*(official|mv|m/v|video|lyric|audio|visuali[sz]er|4k|hd|hq|live|"
                    r"version|ver\.|remaster|teaser|performance|eng|sub|feat|ft\.|prod|가사|歌詞)[^\)\]】）」』]*[\)\]】）」』]", re.I)


def clean_name(s):
    """A title or artist reduced for comparing: no "(Official MV)"-like parts, no "feat. …", no case, accents or
    punctuation."""
    s = unicodedata.normalize("NFKC", s or "").lower()
    s = _NOISE.sub(" ", s)
    s = re.split(r"[\s(\[](?:feat\.?|ft\.|featuring)\s", s)[0]
    s = "".join(ch for ch in unicodedata.normalize("NFKD", s) if not unicodedata.combining(ch))
    return re.sub(r"[\W_]+", "", s)


def _names(song, key):
    return {clean_name(song.get(k)) for k in (key, key + "_latin", key + "_native") if song.get(k)} - {""}


def same_names(a, b):
    """Same title (and artist when both have one) and lengths within 5 s or 4 % (a music video up to 45 s longer)."""
    ta, tb = _names(a, "title"), _names(b, "title")
    if not ta or not tb or not any(x == y or (min(len(x), len(y)) >= 4 and (x in y or y in x)) for x in ta for y in tb):
        return False
    aa, ab = _names(a, "artist"), _names(b, "artist")
    if aa and ab and not any(x == y or (min(len(x), len(y)) >= 3 and (x in y or y in x)) for x in aa for y in ab):
        return False
    da, db = a.get("duration") or 0, b.get("duration") or 0
    if not (da and db) or abs(da - db) <= max(5.0, 0.04 * max(da, db)):
        return True
    longer = a if da > db else b  # a music video: an intro or an ending around the song (up to 45 s more)
    return _is_video(longer) and abs(da - db) <= 45


_MV = re.compile(r"(\bm/?v\b|music video|official video|뮤직비디오|ミュージックビデオ)", re.I)


def _is_video(song):
    return bool(song.get("video")) or bool(_MV.search(song.get("title") or "")) or bool(_MV.search(song.get("source_title") or ""))


# ------------------------------------------------------------------ the library
SONGS = "SELECT * FROM songs WHERE status = 'ready' AND COALESCE(kind, 'song') = 'song'"


def audio_path(song):
    """The song's sound (or video) file, or None. (A file left where it is has an absolute path, which wins the join.)"""
    import video as vid
    for key, folder in (("audio", AUDIO), ("video", vid.VIDEOS)):
        v = song.get(key)
        if v:
            p = Path(folder) / v
            if p.is_file():
                return p
    return None


def _keep(store, rows):
    store.many("INSERT OR REPLACE INTO song_prints(song_id, print, made) VALUES(?, ?, ?)", rows)


def ensure_print(store, sid, song=None):
    """The song's fingerprint, made once and kept (table song_prints). None when the song has no sound."""
    r = store.one("SELECT print FROM song_prints WHERE song_id = ?", (sid,))
    fp = _from_blob(r["print"]) if r else None
    if fp is not None:
        return fp
    song = song or store.song(sid)
    path = audio_path(song or {})
    if not path:
        return None
    try:
        fp = fingerprint(path)
    except Exception as e:
        log.say("library", "no fingerprint for", sid, e)
        return None
    _keep(store, [(sid, _to_blob(fp), time.time())])
    return fp


def _answered(store, sid):
    rows = store.q("SELECT a, b FROM song_pairs WHERE a = ? OR b = ?", (sid, sid))
    return {r["b"] if r["a"] == sid else r["a"] for r in rows}


def lookalikes(store, sid, sound=True):
    """Songs that look like this one, best first (the fingerprints still missing are made: about 0.3 s a song, once):
    [{"id", "title", "artist", "how", "score", "offset"}]. how: "sound" (the same recording; offset: where this song
    starts in the other, in s) or "title" (same names and length; score is the sound's likeness when both have a
    fingerprint). Pairs you've answered are left out."""
    me = store.song(sid)
    if not me:
        return []
    mine = ensure_print(store, sid, me) if sound else None
    skip = _answered(store, sid) | {sid}
    prints = {r["song_id"]: r["print"] for r in store.q("SELECT song_id, print FROM song_prints")} if mine is not None else {}
    out = []
    for s in store.q(SONGS):
        if s["id"] in skip or s.get("same_as") == sid or me.get("same_as") == s["id"]:
            continue
        score, offset, how = None, 0.0, None
        fp = _from_blob(prints[s["id"]]) if s["id"] in prints else None
        if mine is not None and fp is None:
            fp = ensure_print(store, s["id"], s)
        if mine is not None and fp is not None:
            score, offset = compare(fp, mine)
            if score >= SAME:
                how = "sound"
        if how is None and same_names(me, s):
            how = "title"
        if how:
            out.append({"id": s["id"], "title": s.get("title") or "", "artist": s.get("artist") or "", "how": how,
                        "score": None if score is None else round(score, 3), "offset": round(offset, 1)})
    out.sort(key=lambda r: (r["how"] != "sound", -(r["score"] or 0)))
    return out


def answer(store, a, b, same):
    """Your answer about two songs: kept, so the pair isn't asked again. same: the newer song is linked to the older
    (songs.same_as, the older's own link followed), and the library shows them as one."""
    x, y = sorted((a, b))
    store.x("INSERT OR REPLACE INTO song_pairs(a, b, same, at) VALUES(?, ?, ?, ?)", (x, y, 1 if same else 0, time.time()))
    if same:
        sa, sb = store.song(a) or {}, store.song(b) or {}
        old, new = (sa, sb) if (sa.get("created") or 0) <= (sb.get("created") or 0) else (sb, sa)
        root = old.get("same_as") or old.get("id")
        if new.get("id") and root != new.get("id"):
            store.save_song(new["id"], same_as=root)
    else:
        for s, other in ((a, b), (b, a)):
            if (store.song(s) or {}).get("same_as") == other:
                store.save_song(s, same_as=None)


def _missing(store):
    have = {r["song_id"] for r in store.q("SELECT song_id FROM song_prints")}
    return [s for s in store.q(SONGS) if s["id"] not in have]


def make_prints(store, progress=None, ctx=None):
    """The fingerprints still missing, made in a process of their own (a big library's first scan takes about 0.3 s a
    song; a crash there doesn't take the app down). What was made before a Stop is kept. -> how many were made."""
    import tempfile
    from infra import fs
    from infra.workers import WorkerFailed, run_worker
    from plat.base import NotAvailable
    items = [[s["id"], str(p)] for s in _missing(store) if (p := audio_path(s))]
    if not items:
        return 0
    fd, out = tempfile.mkstemp(prefix="km-prints-", suffix=".jsonl")
    os.close(fd)
    fd, todo = tempfile.mkstemp(prefix="km-prints-", suffix=".json")
    os.close(fd)
    Path(todo).write_text(json.dumps(items), encoding="utf-8")
    try:
        try:
            run_worker("prints", {"items": todo, "out": out}, ctx=ctx, silence=120,
                       on_progress=(lambda f, eta, text: progress(f)) if progress else None)
        except NotAvailable:  # (no own processes here: made in this one)
            prints_here(items, out, report=progress)
        except WorkerFailed as e:
            log.say("library", "fingerprints stopped:", e)
        rows = []
        with open(out, encoding="utf-8") as f:
            for line in f:
                try:
                    r = json.loads(line)
                    rows.append((r["id"], bytes.fromhex(r["print"]), time.time()))
                except (ValueError, KeyError):
                    continue  # (a line cut short by a Stop)
        _keep(store, rows)
        return len(rows)
    finally:
        fs.delete(out, queue=False)
        fs.delete(todo, queue=False)


def prints_here(items, out, report=None):
    """[[sid, path], ...] -> one JSON line a song in out: {"id", "print": hex}. -> how many."""
    made = 0
    with open(out, "a", encoding="utf-8") as f:
        for i, (sid, path) in enumerate(items):
            try:
                fp = fingerprint(path)
            except Exception as e:
                print("no fingerprint for", sid, e, flush=True)
                fp = None
            if fp is not None:
                f.write(json.dumps({"id": sid, "print": _to_blob(fp).hex()}) + "\n")
                f.flush()
                made += 1
            if report:
                report((i + 1) / len(items))
    return made


def scan(store, progress=None, stop=None, ctx=None):
    """Every ready song: its fingerprint (made once; from BATCH missing, in a process of their own), then the groups of
    the same recording or same names not yet answered. -> [[sid, sid, ...], ...]"""
    if len(_missing(store)) >= BATCH:
        make_prints(store, (lambda f: progress(f * 0.8)) if progress else None, ctx)
    songs = store.q("SELECT id FROM songs WHERE status = 'ready' AND COALESCE(kind, 'song') = 'song'")
    for i, s in enumerate(songs):
        if stop and stop():
            return []
        ensure_print(store, s["id"])
        if progress:
            progress((i + 1) / max(1, len(songs)) * 0.8)
    groups, seen = [], set()
    for i, s in enumerate(songs):
        if stop and stop():
            return []
        if s["id"] in seen:
            continue
        found = [r["id"] for r in lookalikes(store, s["id"]) if r["id"] not in seen]
        if found:
            groups.append([s["id"], *found])
            seen.update(groups[-1])
        if progress:
            progress(0.8 + 0.2 * (i + 1) / max(1, len(songs)))
    return groups


def main(argv):
    from infra.proc import watch_parent
    todo, out = argv[0], argv[1]
    if len(argv) > 2:
        watch_parent(int(argv[2]))
    try:
        items = json.loads(Path(todo).read_text(encoding="utf-8"))
        prints_here(items, out, report=lambda f: print(f"@@ {f:.4f} -1 fingerprints", flush=True))
    except Exception as e:
        print(f"!! {e}", flush=True)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
