"""A song's tempo, beat grid and key, for the Studio's grid.

Tempo: how strongly the music's onsets (sudden rises in loudness, band by band) repeat at each possible beat length,
weighted gently towards common tempos; then where the beats fall (the phase that lands on the most onsets).
Key: the notes of the sung melody, counted by how long each is held, compared with the major and minor key profiles
of Krumhansl & Kessler (1982); the closest one wins."""
import numpy as np

SR = 11025
HOP = 256            # ~23 ms
NFFT = 1024
NAMES = ["C", "C♯", "D", "E♭", "E", "F", "F♯", "G", "A♭", "A", "B♭", "B"]
MAJOR = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
MINOR = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])


def onsets(x, low=False):
    """Onset strength per HOP of x (mono, SR); low: only the low bands (kick and bass: where the beats are)."""
    x = np.asarray(x, np.float32)
    if len(x) < NFFT * 4:
        return np.zeros(0, np.float32)
    n = 1 + (len(x) - NFFT) // HOP
    win = np.hanning(NFFT).astype(np.float32)
    env = np.zeros(n, np.float32)
    prev = None
    for a in range(0, n, 2048):  # in blocks, to keep memory small
        idx = np.arange(a, min(n, a + 2048))
        frames = np.lib.stride_tricks.sliding_window_view(x, NFFT)[::HOP][idx] * win
        mag = np.log1p(30 * np.abs(np.fft.rfft(frames, axis=1)))
        bands = mag[:, 1:191].reshape(len(idx), 19, 10).mean(2)  # 19 bands up to ~2 kHz
        if low:
            bands = mag[:, 1:13].reshape(len(idx), 3, 4).mean(2)  # up to ~140 Hz
        d = np.diff(np.vstack([bands[:1] if prev is None else prev[None], bands]), axis=0)
        env[idx] = np.maximum(d, 0).sum(1)
        prev = bands[-1]
    env -= np.convolve(env, np.ones(16) / 16, "same")  # keep the peaks above the local level
    return np.maximum(env, 0)


def tempo(x):
    """(bpm, time of the first beat in seconds), or (None, None) when there's no clear beat."""
    env = onsets(x)
    if len(env) < 400:
        return None, None
    fps = SR / HOP
    env = (env - env.mean()) / (env.std() + 1e-9)
    ac = np.correlate(env, env, "full")[len(env) - 1:]
    lags = np.arange(len(ac))
    bpms = 60 * fps / np.maximum(lags, 1)
    ok = (bpms >= 60) & (bpms <= 190)
    weight = np.exp(-0.5 * (np.log2(np.maximum(bpms, 1) / 115) / 0.9) ** 2)  # common tempos a little more likely
    score = np.where(ok, ac * weight, -np.inf)
    lag = int(np.argmax(score))
    if not np.isfinite(score[lag]) or ac[lag] <= 0:
        return None, None
    # refine between frames (parabola through the peak)
    if 1 <= lag < len(ac) - 1:
        a, b, c = ac[lag - 1], ac[lag], ac[lag + 1]
        den = a - 2 * b + c
        lagf = lag + (0.5 * (a - c) / den if den else 0)
    else:
        lagf = float(lag)
    lowenv = onsets(x, low=True)
    if lowenv.std() > 1e-6:
        env = 0.7 * (lowenv - lowenv.mean()) / (lowenv.std() + 1e-9) + 0.3 * env
    bpm, first = _fit(env, 60 * fps / lagf)
    return round(float(bpm), 2), round(float(first), 3)


def _fit(env, bpm, spread=0.012):
    """The tempo (within ±spread) and first beat whose beats land on the most onsets: a small error in the tempo
    adds up over a whole song, so tempo and phase are fitted together."""
    fps = SR / HOP
    best = (-np.inf, bpm, 0.0)
    for b in np.linspace(bpm * (1 - spread), bpm * (1 + spread), 49):
        per = 60 * fps / b
        k = np.arange(int((len(env) - 1) / per))
        for p in range(int(per)):
            idx = (p + k * per).astype(int)
            idx = idx[idx < len(env)]
            h = env[idx].sum()
            if h > best[0]:
                best = (h, b, p)
    # frames are dated by their start; an onset shows in the frame whose window it enters
    return best[1], best[2] / fps + 0.06


def tempo_map(x, bpm, beat0, win=20.0, hop=10.0):
    """Where a song's tempo changes: (bpm at the start, its first beat, [{t, bpm}] with t on the new tempo's beat).
    No changes when it stays within 2.5% of bpm all through. Each window's tempo is looked for near the song's (-25% to +33%: not a double or a half)."""
    if not bpm:
        return bpm, beat0, []
    fps = SR / HOP
    env = onsets(x)
    if len(env) < fps * win * 2:
        return bpm, beat0, []
    lo, hi = bpm * 0.75, bpm * 1.33
    wins = []
    n, step = int(win * fps), int(hop * fps)
    for a in range(0, len(env) - n + 1, step):
        e = env[a:a + n]
        if e.std() < 1e-6:
            wins.append(None)
            continue
        e = (e - e.mean()) / (e.std() + 1e-9)
        ac = np.correlate(e, e, "full")[n - 1:]
        lags = np.arange(int(60 * fps / hi), int(60 * fps / lo) + 2)
        lags = lags[lags < len(ac) - 1]
        k = int(lags[np.argmax(ac[lags])])
        a0, b0, c0 = ac[k - 1], ac[k], ac[k + 1]
        den = a0 - 2 * b0 + c0
        kf = k + (0.5 * (a0 - c0) / den if den else 0)
        wins.append((a / fps, 60 * fps / kf))
    got = [w for w in wins if w]
    if not got or all(abs(w[1] / bpm - 1) < 0.025 for w in got):
        return bpm, beat0, []
    # runs of windows at the same tempo (within 2%) make a segment; short runs join their neighbour
    segs = []
    for t, b in got:
        if segs and abs(b / segs[-1][1] - 1) < 0.02:
            segs[-1][2].append(b)
            segs[-1][1] = float(np.median(segs[-1][2]))
        else:
            segs.append([t, b, [b]])
    segs = [s for s in segs if len(s[2]) >= 2] or segs[:1]
    # each stretch's tempo and phase, fitted on its own onsets (up to where the next one starts)
    fitted = []
    for i, (t, b, _) in enumerate(segs):
        a = int(t * fps)
        e = int(segs[i + 1][0] * fps + win * fps * 0.5) if i + 1 < len(segs) else len(env)
        b2, ph = _fit(env[a:min(len(env), e)], b, 0.02)
        fitted.append((t + ph, b2))
    first0, bpm0 = fitted[0]
    if segs[0][0] > win:  # the start wasn't covered: keep the song's own
        bpm0, first0 = bpm, beat0
    beat0 = first0 % (60 / bpm0) if first0 > 60 / bpm0 else first0
    out, prev, pfirst = [], bpm0, beat0
    for t, b in fitted[1:]:
        if abs(b / prev - 1) < 0.02:
            continue
        # where the change really is: the beat of the new tempo before which the old beats fit best, and after
        # which the new ones do (looked for over the window before the new stretch was found)
        def hits(first, bb, a, e):
            per = 60 / bb
            k0 = int(np.ceil((a - first) / per))
            ts = first + per * np.arange(k0, k0 + max(0, int((e - a) / per) + 1))
            ts = ts[(ts >= a) & (ts < e)]
            i = ((ts - 0.06) * fps).astype(int)  # back to the onset's own frame (see _fit), ±2 frames
            return sum(env[np.clip(i + d, 0, len(env) - 1)] for d in range(-2, 3)).sum()
        per = 60 / b
        cands = t + per * np.arange(-int(win / per), int(win / per) + 1)
        cands = cands[cands > pfirst + 4 * 60 / prev]
        if len(cands):
            A0, B0 = cands.min() - 1, cands.max() + 1  # the same stretch for every candidate
            sc = [hits(pfirst, prev, A0, c) + hits(c, b, c, B0) for c in cands]
            t = float(cands[int(np.argmax(sc))])
        out.append({"t": round(float(t), 3), "bpm": round(float(b), 2)})
        prev, pfirst = b, t
    return round(float(bpm0), 2), round(float(beat0), 3), out


def key(frames):
    """The key of a melody given as MIDI x10 per frame (0 = none): ("A minor", 9, "minor") or (None, None, None)."""
    m = np.asarray([f / 10 for f in frames if f], np.float64)
    if len(m) < 100:
        return None, None, None
    hist = np.bincount(np.round(m).astype(int) % 12, minlength=12).astype(np.float64)
    best = None
    for tonic in range(12):
        for mode, prof in (("major", MAJOR), ("minor", MINOR)):
            r = np.corrcoef(hist, np.roll(prof, tonic))[0, 1]
            if best is None or r > best[0]:
                best = (r, tonic, mode)
    _, tonic, mode = best
    return f"{NAMES[tonic]} {mode}", tonic, mode


def notes(frames, hop, min_len=0.09):
    """The melody as notes: [[start, end, midi], …] from MIDI x10 frames: frames that stay within half a semitone
    make one note; very short ones (slides, consonants) are left out. A frame that jumps an octave (or more) away
    from the notes around it is taken back to their octave first: the pitch tracker's usual slip."""
    m = np.asarray([f / 10 if f else 0 for f in frames], np.float64)
    voiced = m > 0
    if voiced.sum() > 9:
        idx = np.flatnonzero(voiced)
        v = m[idx]
        k = 15
        pad = np.pad(v, k, mode="edge")
        med = np.median(np.lib.stride_tricks.sliding_window_view(pad, 2 * k + 1), axis=1)
        off = np.round((med - v) / 12)
        v = v + 12 * np.where(np.abs(med - v) > 8, off, 0)
        m[idx] = v
    frames = [int(round(x * 10)) for x in m]
    out, cur = [], None
    for i, f in enumerate(frames):
        v = f / 10 if f else 0
        if v and cur and abs(v - cur[2] / cur[3]) <= 0.5:
            cur[1] = i + 1
            cur[2] += v
            cur[3] += 1
            continue
        if cur and (cur[1] - cur[0]) * hop >= min_len:
            out.append([round(cur[0] * hop, 2), round(cur[1] * hop, 2), round(cur[2] / cur[3], 1)])
        cur = [i, i + 1, v, 1] if v else None
    if cur and (cur[1] - cur[0]) * hop >= min_len:
        out.append([round(cur[0] * hop, 2), round(cur[1] * hop, 2), round(cur[2] / cur[3], 1)])
    return out


def _xcorr(a, b):
    """For each lag k (in HOPs): how well b[i + k] follows a[i]. Returns (lags, scores)."""
    n = 1 << int(np.ceil(np.log2(len(a) + len(b))))
    c = np.fft.irfft(np.conj(np.fft.rfft(a - a.mean(), n)) * np.fft.rfft(b - b.mean(), n), n)
    lags = np.concatenate([np.arange(0, len(b)), np.arange(-len(a) + 1, 0)])
    return lags, np.concatenate([c[:len(b)], c[n - len(a) + 1:]])


def align_offset(song, other, part=10.0):
    """Where a song sits in another recording of it (a music video's sound): other's time = song's time + offset.
    Both mono at SR. Returns None when too short, else {"offset": s, "clear": how clear the match is, "map": [[t, offset],
    ...]}: clear is the best match against all the others in standard deviations (above ~10 is a sure match); map gives
    the offset from each song time t on, for a video edited differently (a scene or a pause added in the middle),
    worked out part by part (part seconds each); a single entry when the picture follows the whole song."""
    a, b = onsets(song), onsets(other)
    if len(a) < 200 or len(b) < 200:
        return None
    for e in (a, b):  # the clicks where a file starts or ends, and any lone huge onset, mustn't decide the match
        e[:25] = 0
        e[-25:] = 0
        np.minimum(e, np.percentile(e, 99), out=e)
    lags, c = _xcorr(a, b)
    k = int(np.argmax(c))
    off = float(lags[k] * HOP / SR)
    clear = float((c[k] - c.mean()) / (c.std() + 1e-9))
    win = int(part * SR / HOP)
    found = []  # (song time, offset) for each part that matches clearly
    for s0 in range(0, len(a) - win + 1, win):
        seg = a[s0:s0 + win]
        if seg.std() < 1e-6:
            continue
        lo = max(0, s0 + lags[k] - 6 * win)  # around where the whole song says it is
        hi = min(len(b), s0 + lags[k] + 7 * win)
        if hi - lo < win:
            continue
        l2, c2 = _xcorr(seg, b[lo:hi])
        j = int(np.argmax(c2))
        at = np.nonzero(l2 == s0 + lags[k] - lo)[0]  # this part where the whole song says it is
        here = c2[at[0]] if len(at) else -np.inf
        # a part moves only when it clearly matches elsewhere, much better than where the whole song puts it
        moved = (c2[j] - c2.mean()) / (c2.std() + 1e-9) > 8 and c2[j] > here + 0.5 * abs(here) + 1e-9
        found.append((s0 * HOP / SR, (l2[j] + lo - s0) * HOP / SR if moved else off))
    # each part's offset, steadied by its neighbours (a lone odd part is a mismatch, not an edit)
    offs = [o for _, o in found]
    steady = [float(np.median(offs[max(0, i - 1):i + 2])) for i in range(len(offs))]
    out = [[0.0, round(steady[0] if steady else off, 2)]]
    for (t, _), o in zip(found, steady):
        if abs(o - out[-1][1]) > 0.15:
            out.append([round(t, 2), round(o, 2)])
    return {"offset": round(off, 3), "clear": round(clear, 1), "map": out}
