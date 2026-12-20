"""Where the beats and the bars' first beats fall in a song (report C item 5), with Beat This! (Foscarin, Schlüter,
Widmer, CPJKU; code and weights MIT), its small model exported to ONNX by build/models/export_beat_this.py with the
spectrogram inside (the app gives mono audio at 22050 Hz, it answers a beat and a downbeat score 50 times a second).

The model is published by this project's "Beat model" workflow in the release tagged "models" (not an app release)
and downloaded the first time it's needed (F45: https, GitHub's SHA-256 of the file required, size checked, .part
name until complete), into the models folder. Nothing runs until something asks for a song's beats.

Reading the scores is Beat This!'s "minimal" way, written again here: the song in pieces of 1500 frames (30 s) whose
6 frames at each edge are left to the neighbouring pieces, a beat wherever the score is above 0 and the highest within
3 frames each side, beats one frame apart taken as one, and each downbeat moved onto the nearest beat.

Written for 2.0 (report C item 5); no engine code.
"""
import threading
from pathlib import Path

import numpy as np

SR = 22050
HOP = 441
FPS = SR / HOP  # 50
CHUNK, BORDER = 1500, 6
MODEL_FILE = "beat_this_small.onnx"
RELEASE_TAG = "models"
_LOCK = threading.Lock()  # one download at a time: two asks at once wrote the same .part file (V, 20 Dec)


# shipped with the app by the installers (V, 19 Dec: no download at first use): app/models/beats/, put there by the
# build workflows (beat-model-export.yml)
BUNDLED = Path(__file__).resolve().parent / "models" / "beats" / MODEL_FILE


def model_path():
    from plat import P
    return Path(P.paths.models()) / "beats" / MODEL_FILE


def ensure(progress=None):
    """The model file, downloaded (checked) when it isn't there. NotAvailable when it isn't published yet or the
    release gives no SHA-256 for it."""
    if BUNDLED.is_file():
        return BUNDLED
    with _LOCK:
        p = model_path()
        if p.is_file():
            return p
        return _download(p, progress)


def _download(p, progress):
    from appname import REPO
    from infra import net
    from plat import NotAvailable
    try:
        url, sha, size = net.github_asset(REPO, RELEASE_TAG, MODEL_FILE)
    except net.BadDownload:
        raise NotAvailable("The beat model isn't published yet.")
    except OSError as e:
        raise NotAvailable(f"Couldn't reach GitHub to get the beat model ({e}).")
    if not sha:
        raise NotAvailable("The beat model's download has no SHA-256 to check it with, so it wasn't used.")
    return net.download(url, p, sha256=sha, size=size, progress=progress, max_size=64 << 20)


def logits(audio, sess):
    """(beat, downbeat) scores for every frame of audio (mono float32 at SR), the song read in pieces."""
    audio = np.asarray(audio, np.float32)
    total = 1 + len(audio) // HOP
    beat, down = np.full(total, -1000.0, np.float32), np.full(total, -1000.0, np.float32)
    step = CHUNK - 2 * BORDER
    start = 0
    while start < total:
        a = max(0, start - BORDER)
        seg = audio[a * HOP:(a + CHUNK - 1) * HOP + 1]
        b, d = sess.run({"audio": seg[None, :]}, ["beat", "downbeat"])
        b, d = np.asarray(b).reshape(-1), np.asarray(d).reshape(-1)
        keep_from = start - a
        keep_to = min(len(b), keep_from + step) if a + len(b) < total else len(b)
        n = min(keep_to, total - a) - keep_from
        if n <= 0:
            break
        beat[start:start + n] = b[keep_from:keep_from + n]
        down[start:start + n] = d[keep_from:keep_from + n]
        start += n
    return beat, down


def peaks(score):
    """Frames where the score is above 0 and the highest within 3 frames each side; neighbours merged."""
    s = np.asarray(score, np.float32)
    if not len(s):
        return np.zeros(0)
    pad = np.pad(s, 3, constant_values=-np.inf)
    mx = np.max(np.lib.stride_tricks.sliding_window_view(pad, 7), axis=1)
    idx = np.where((s == mx) & (s > 0))[0]
    out, group = [], []
    for i in idx:  # peaks next to each other (a flat top): their middle
        if group and i - group[-1] > 1:
            out.append(np.mean(group))
            group = []
        group.append(i)
    if group:
        out.append(np.mean(group))
    return np.asarray(out, np.float64)


def beats_of(audio, sess):
    """-> (beat times, downbeat times) in seconds; every downbeat is one of the beats."""
    b, d = logits(audio, sess)
    bt = peaks(b) / FPS
    dt = peaks(d) / FPS
    if len(bt) and len(dt):
        dt = np.unique(bt[np.abs(bt[None, :] - dt[:, None]).argmin(axis=1)])
    return [round(float(x), 3) for x in bt], [round(float(x), 3) for x in dt]


def tempo(beat_times):
    """Beats a minute from the median gap, or 0."""
    g = np.diff(np.asarray(beat_times, np.float64))
    g = g[(g > 0.2) & (g < 2.0)]
    return round(60.0 / float(np.median(g)), 1) if len(g) else 0.0
