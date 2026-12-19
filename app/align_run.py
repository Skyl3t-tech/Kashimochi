"""Lyric timing in a process of its own (F10, F15): heavy work runs apart from the app, can be stopped, and a crash or
running out of memory doesn't take the window down. Started by features/processing/align.py:

    python align_run.py <job.json> <out.json> <app pid>

job.json: {"voice", "model", "labels", "min_conf", "lang", "lines": [{"idx", "text", "start", "end", "segs"}],
"options": {line idx: {seg idx: [readings]}}, "latin"?: {"model", "labels", "min_conf"}} (Japanese reading options
come from the app's analyzer, F16; "latin": a model that reads letters, for lines the song's model can't read at all,
e.g. an English line in a Korean song).
out.json: {"v": 1, "lines": {line idx: {"text", "t", "c", "r"?}}} (as KARAOKE_DIR/<sid>.align.json). Progress lines on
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


def run(job, wave=None, report=say):
    model = aligner.Aligner(job["model"], job["labels"], job.get("min_conf", 0.0))
    latin = []  # the model for letters, loaded the first time a line needs it
    wave = decode(job["voice"]) if wave is None else wave
    lang, out, lines = job["lang"], {}, job["lines"]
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
        fs.atomic_write(out_path, json.dumps({"v": 1, "lines": run(job)}, ensure_ascii=False))
    except Exception as e:
        print(f"!! {type(e).__name__}: {e}", flush=True)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
