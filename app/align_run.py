"""Lyric timing in a process of its own (F10, F15): heavy work runs apart from the app, can be stopped, and a crash or
running out of memory doesn't take the window down. Started by features/processing/align.py:

    python align_run.py <job.json> <out.json> <app pid>

job.json: {"voice", "model", "labels", "min_conf", "lang", "lines": [{"idx", "text", "start", "end", "segs"}],
"options": {line idx: {seg idx: [readings]}}, "latin"?: {"model", "labels", "min_conf"}} (Japanese reading options
come from the app's analyzer, F16; "latin": a model that reads letters, for lines the song's model can't read at all,
e.g. an English line in a Korean song).
"shiftable": true lets it move every line by one offset when the lyrics were timed on another recording (find_shift).
out.json: {"v": 1, "lines": {line idx: {"text", "t", "c", "r"?}}, "shift": seconds} (as KARAOKE_DIR/<sid>.align.json). Progress lines on
the output: "@@ fraction seconds-left text"; an error: "!! text".

Provenance: tobi-engine 0.72.0, tobi_engine/align_run.py lines 1–74, written by V; published under this repo's GPL-3.0 on 2026-12-19 (F15 "publish")
Adapted: this app's ffmpeg call, file writes and paths; min_conf passed with each model (MMS keeps 1.10's 0.12).
"""
import json
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import aligner  # noqa: E402
from core.timing import KEEP  # noqa: E402
from infra import fs  # noqa: E402
from infra.proc import watch_parent  # noqa: E402
from paths import NO_WINDOW, tool  # noqa: E402


def say(frac, eta, text):
    print(f"@@ {frac:.4f} {eta:.0f} {text}", flush=True)


def decode(path, sr=16000):
    import numpy as np
    p = subprocess.run([tool("ffmpeg"), "-v", "error", "-nostdin", "-i", str(path), "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"],
                       capture_output=True, timeout=600, creationflags=NO_WINDOW, stdin=subprocess.DEVNULL)
    if p.returncode != 0:
        raise RuntimeError("couldn't read the voice")
    return np.frombuffer(p.stdout, np.float32)


FEW, MIN_LINES = 0.4, 8  # under this share of lines landing where they should, the whole song may be off
SAMPLE, FARTHEST = 8, 90.0  # lines tried at each offset; the farthest offset looked for, in seconds


def offsets(wave, lines, hop=0.1, sr=16000, many=6):
    """How far the whole lyrics may be from the singing: the offsets (seconds) where the times the lines are meant to be
    sung match best the times someone sings, the likeliest first. Rough, and a chorus can look like another one:
    find_shift tries them."""
    import numpy as np
    n = int(sr * hop)
    k = len(wave) // n
    if k < 100:
        return []
    rms = np.sqrt(np.mean(np.asarray(wave[:k * n], np.float64).reshape(k, n) ** 2, axis=1)) + 1e-9
    db = 20 * np.log10(rms)
    top = float(np.percentile(db, 95))
    sung = np.clip((db - (top - 30)) / 20, 0, 1)
    far = int(FARTHEST / hop)
    meant = np.zeros(k + 2 * far)  # the lines' own clock, with room on both sides
    for i, l in enumerate(lines):
        end = min(l["end"], lines[i + 1]["start"]) if i + 1 < len(lines) else l["end"]
        a, b = far + int(l["start"] / hop), far + int(end / hop)
        meant[max(0, a):max(0, b)] = 1
    sung = sung - sung.mean()
    score = np.correlate(meant - meant[far:far + k].mean(), sung, "valid")[::-1]  # [i]: lyrics moved by (i - far) * hop
    got = []
    for i in np.argsort(score)[::-1]:
        at = (int(i) - far) * hop
        if all(abs(at - g) >= 1.5 for g in got):
            got.append(round(at, 2))
        if len(got) == many:
            break
    return got


def find_shift(wave, lines, land):
    """One offset for the whole song, measured on the voice: LRCLIB's times (or a subtitle's) can belong to a recording
    with another intro, and then hardly a line lands where it should. land(line, offset) -> {char: [start, end]} or None
    aligns one line moved by an offset. A few lines spread over the song are tried at each likely offset; the one where
    most land wins, if it's most of them and clearly more than where they are now. -> seconds, 0.0 when unsure."""
    pool = [l for l in lines if len(l["text"]) >= 6] or lines
    step = max(1, len(pool) // SAMPLE)
    sample = pool[step // 2::step][:SAMPLE]
    now = sum(1 for l in sample if land(l, 0.0))
    best = (now, 0.0)
    for off in offsets(wave, lines):
        if abs(off) < 0.5:
            continue
        got = [(l, land(l, off)) for l in sample]
        gaps = sorted(min(t[0] for t in g.values()) - l["start"] for l, g in got if g)
        if len(gaps) > best[0]:
            best = (len(gaps), gaps[len(gaps) // 2])
        if len(gaps) >= 0.9 * len(sample):
            break
    n, shift = best
    return round(shift, 2) if n >= max(4, 0.6 * len(sample)) and n >= now + 3 else 0.0


def run(job, wave=None, report=say):
    """-> {"lines": {line idx: ...}, "shift": seconds every line was moved by (0.0: none)}."""
    model = aligner.Aligner(job["model"], job["labels"], job.get("min_conf", 0.0))
    wave = decode(job["voice"]) if wave is None else wave
    lines, latin = job["lines"], []
    out, shift = _lines(job, model, latin, wave, lines, report), 0.0
    if job.get("shiftable") and len(lines) >= MIN_LINES and len(out) < FEW * len(lines):
        def land(l, off):
            got = _lines(job, model, latin, wave, [{**l, "start": l["start"] + off, "end": l["end"] + off}], None)
            t = got.get(str(l["idx"]))
            return {i: x for i, x in enumerate(t["t"]) if x} if t else None
        shift = find_shift(wave, lines, land)
        if shift:
            moved = [{**l, "start": max(0.0, l["start"] + shift), "end": max(0.1, l["end"] + shift)} for l in lines]
            out = _lines(job, model, latin, wave, moved, report)
    return {"lines": out, "shift": shift}


def _lines(job, model, latin, wave, lines, report):
    """latin: the model for letters, loaded into it the first time a line needs it."""
    lang, out = job["lang"], {}
    t0 = time.time()
    for k, l in enumerate(lines):
        segs = l["segs"]
        n = sum(1 for sg in segs for c in sg.get("t", "") if KEEP.match(c))
        a, b = max(0.0, l["start"] - 0.6), l["end"] + 0.8
        w = wave[int(a * 16000):int(b * 16000)]
        em, chosen = None, {}
        opts = {int(s): r for s, r in (job.get("options", {}).get(str(l["idx"])) or {}).items()}
        if model.script == "kana" and opts and len(w) >= 16000 * 0.3:  # F16: the reading the singer sings
            em = model.emissions(w)
            chosen = model.choose_readings(w, lang, segs, opts, KEEP, em=em)
            segs = aligner.with_readings(segs, chosen)
        units = aligner.units_of(lang, segs, KEEP, model.script)
        use = model
        if units and job.get("latin") and not aligner.knows(model, units):
            if not latin:
                j = job["latin"]
                latin.append(aligner.Aligner(j["model"], j["labels"], j.get("min_conf", 0.0)))
            use, em = latin[0], None
            units = aligner.units_of("en", segs, KEEP, use.script)
        if n and units and len(w):
            times, conf = use.align_units(w, units, offset=a, em=em)
            if conf >= use.min_conf and aligner.plausible(times, l["start"], l["end"]):
                out[str(l["idx"])] = {"text": l["text"], "t": [times.get(i) for i in range(n)], "c": round(conf, 3),
                                      **({"r": {str(s): r for s, r in chosen.items()}} if chosen else {})}
        done = (k + 1) / len(lines)
        spent = time.time() - t0
        if report:
            report(done, spent * (1 - done) / done if done > 0.05 else -1, f"Timing the lyrics: line {k + 1} of {len(lines)}")
    return out


def main(argv):
    job_path, out_path = argv[0], argv[1]
    if len(argv) > 2:
        watch_parent(int(argv[2]))
    try:
        job = json.loads(Path(job_path).read_text(encoding="utf-8"))
        fs.atomic_write(out_path, json.dumps({"v": 1, **run(job)}, ensure_ascii=False))
    except Exception as e:
        print(f"!! {type(e).__name__}: {e}", flush=True)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
