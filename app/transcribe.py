"""Writes down the lyrics of a song with Whisper (faster-whisper). Runs in its own process so a
crash or a graphics-card problem can't take the window down.

usage: python transcribe.py AUDIO LANG MODEL DEVICE OUT_JSON
Prints progress lines "@@ <fraction> <text>"; writes {"words": [{w, s, e, seg_start}], "device": ...}.
"""
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import GPU_LIBS, MODELS, NO_WINDOW, env, tool  # noqa: E402
from infra import fs  # noqa: E402
from infra.proc import watch_parent  # noqa: E402  (ends this process when the app closes, F10)
from plat import P  # noqa: E402

REPOS = {"turbo": "mobiuslabsgmbh/faster-whisper-large-v3-turbo", "small": "Systran/faster-whisper-small",
         "medium": "Systran/faster-whisper-medium", "large-v3": "Systran/faster-whisper-large-v3"}
SIZES = {"turbo": "1.6 GB", "small": "480 MB", "medium": "1.5 GB", "large-v3": "3 GB"}
PROMPTS = {"ko": "노래 가사입니다.", "ja": "歌の歌詞です。", "zh": "这是歌词。", "en": "Song lyrics."}


def say(frac, text, eta=-1):
    """Progress line for the app: fraction done, seconds left (-1 = not known yet), text."""
    print(f"@@ {frac:.3f} {int(eta)} {text}", flush=True)


def add_gpu_dlls():
    """cuBLAS and cuDNN installed by 'Use my graphics card' live in GPU_LIBS/nvidia/*/bin."""
    found = False
    for bin_dir in GPU_LIBS.glob("nvidia/*/bin"):
        if hasattr(os, "add_dll_directory"):
            os.add_dll_directory(str(bin_dir))
        os.environ["PATH"] = str(bin_dir) + os.pathsep + os.environ.get("PATH", "")
        found = True
    return found


def has_cuda():
    try:
        import ctranslate2
        return ctranslate2.get_cuda_device_count() > 0
    except Exception:
        return False


def fetch(url, dest, report, label, sha256=None, git_sha1=None, size=None):
    """A model file, downloaded with resuming and checked (net.download, F45), with progress."""
    from infra import net
    t0 = time.time()
    last = [0.0]

    def progress(done, total):
        if total > 5e6 and time.time() - last[0] > 0.5:
            last[0] = time.time()
            rate = done / max(last[0] - t0, 0.001)
            eta = (total - done) / rate if rate > 0 and last[0] - t0 > 2 else -1
            report(done / total, f"{label}: {done / 1e6:.0f} of {total / 1e6:.0f} MB, {rate / 1e6:.1f} MB/s", eta)
    try:
        net.download(url, dest, sha256=sha256, git_sha1=git_sha1, size=size, retries=8, progress=progress)
    except net.BadDownload as e:
        raise RuntimeError(f"The model download didn't match what Hugging Face publishes ({e}). Try again later.")
    except OSError as e:
        raise RuntimeError(f"The model download kept failing ({e}). Check your internet connection.")


def model_path(name, report):
    """Downloads the model the first time (with progress), then uses the local copy. Every file is checked against
    the hash Hugging Face lists for it (SHA-256, or the git id of small files) at the listed commit (F45)."""
    from infra import net
    repo = REPOS.get(name, name)
    folder = MODELS / name
    if (folder / "model.bin").exists():
        return str(folder)
    folder.mkdir(parents=True, exist_ok=True)
    label = f"Downloading the {name} speech model (only the first time)"
    report(0.0, label + "...")
    commit, files = net.hf_files(repo)
    wanted = [f for f in files if f in ("config.json", "tokenizer.json", "preprocessor_config.json")
              or f.startswith("vocabulary.")]
    if "model.bin" not in files or not (files["model.bin"].get("sha256")):
        raise RuntimeError("The speech model's download can't be checked right now, so it wasn't downloaded.")
    for f in wanted + ["model.bin"]:  # model.bin last: its presence means the model is complete
        if not (folder / f).exists():
            x = files[f]
            fetch(f"https://huggingface.co/{repo}/resolve/{commit}/{f}", folder / f,
                  lambda frac, text, eta=-1: report(frac * 0.3, text, eta), label,
                  sha256=x.get("sha256"), git_sha1=x.get("git_sha1"), size=x.get("size"))
    return str(folder)


def load_audio(path):
    """The song as 16 kHz mono samples, decoded with ffmpeg (faster-whisper's own reader
    doesn't work with the PyAV version it gets)."""
    import subprocess
    import numpy as np
    p = subprocess.run([tool("ffmpeg"), "-v", "error", "-nostdin", "-i", str(path), "-f", "f32le", "-ac", "1", "-ar", "16000", "-"],
                       capture_output=True, env=env(), creationflags=NO_WINDOW)
    if p.returncode != 0 or not p.stdout:
        raise RuntimeError("couldn't read the audio: " + p.stderr.decode("utf-8", "replace").strip()[-300:])
    return np.frombuffer(p.stdout, np.float32).copy()


def detect_lang(model, samples, sr=16000, windows=4):
    """The song's language from several parts of it (not only its start: an intro, a scream or a spoken part can mislead
    one look). -> (language, sure, votes): sure when most parts agree, votes {language: mean probability}.

    Provenance: tobi-engine 0.72.0, tobi_engine/transcribe.py lines 107–127, written by V; published under this repo's GPL-3.0 on 2026-12-19 (F13 "publish")
    (adapted: model is the platform layer's Transcriber)."""
    n, win = len(samples), 30 * sr
    if n <= win * 1.5:
        starts = [0]
    else:
        starts = [int((n - win) * f) for f in (0.15, 0.4, 0.65, 0.9)][:windows]
    votes, tops = {}, []
    for a in starts:
        try:
            lang, prob, probs = model.detect_language(samples[a:a + win])
        except Exception as e:  # (a model without it: the transcription detects as before)
            print("language detection:", e, flush=True)
            return None, False, {}
        tops.append(lang)
        for code, p in probs[:5]:
            votes[code] = votes.get(code, 0.0) + p
    best = max(votes, key=votes.get)
    sure = tops.count(best) >= max(1, round(len(tops) * 0.75)) and votes[best] / len(starts) >= 0.5
    return best, sure, {k: round(v / len(starts), 3) for k, v in sorted(votes.items(), key=lambda x: -x[1])[:4]}


def clock(s):
    return f"{int(s // 60)}:{int(s % 60):02d}"


def main(argv=None):
    """argv: the command line without the script's name (on Android the step runs as a thread: plat/inproc.py)."""
    argv = sys.argv[1:] if argv is None else list(argv)
    audio, lang, model_name, device, out = argv[0:5]
    asked = lang  # the language the app asked for ("auto" too): what a resumed run is matched on
    watch_parent(int(argv[5]) if len(argv) > 5 else 0)
    partial = Path(argv[6]) if len(argv) > 6 else None
    # a song interrupted earlier (app closed) carries on from where it stopped
    words, offset, saved = [], 0.0, {}
    if partial and partial.exists():
        try:
            saved = json.loads(partial.read_text(encoding="utf-8"))
            if saved.get("model") == model_name and saved.get("lang") == lang and saved.get("words"):
                words, offset = saved["words"], float(saved.get("upto") or saved["words"][-1]["e"])
                lang = saved.get("detected") or lang  # (the language found before the cut, kept)
        except (ValueError, KeyError, OSError):
            words, offset = [], 0.0
    if P.name == "android":  # sherpa-onnx's Whisper files (plat/android_ml.py), on the processor
        device, path = "cpu", P.ml.model_folder(model_name, say)
    else:
        gpu_ready = add_gpu_dlls()
        if device == "auto":
            device = "cuda" if gpu_ready and has_cuda() else "cpu"
        path = model_path(model_name, say)
    say(0.3, "Loading the speech model...")
    # faster-whisper behind the platform layer (plat Transcriber), with 1.10's settings; the graphics card falls back
    # to the processor when it can't load the model
    transcriber = P.ml.transcriber(path, device=device, threads=int(os.environ.get("LYRICARDS_THREADS") or 0))
    device = transcriber.device
    how = " with the graphics card..." if device == "cuda" else " with the processor (a few minutes)..."
    say(0.32, (f"Picking up where it left off ({clock(offset)})" if offset else "Listening to the song") + how)
    samples = load_audio(audio)
    t_listen, t0 = time.time(), time.time()
    sure, votes = True, {}
    if lang == "auto" and not offset:  # the language from four parts of the song (F13)
        say(0.32, "Finding out the song's language...")
        found, sure, votes = detect_lang(transcriber, samples)
        if found:
            lang = found
            print(f"language: {found} ({'sure' if sure else 'not sure'}: {votes})", flush=True)

    def on_segment(seg, total):
        words.extend(seg.to_words())
        if partial:
            tmp = partial.with_suffix(".tmp")
            tmp.write_text(json.dumps({"model": model_name, "lang": asked, "detected": lang, "upto": round(seg.end, 2), "words": words},
                                      ensure_ascii=False), encoding="utf-8")
            fs.move(tmp, partial)
        f = min(seg.end / total, 1.0)
        spent = time.time() - t_listen
        done_now = (seg.end - offset) / max(total - offset, 1)  # progress made in this run
        eta = spent * (1 - done_now) / done_now if done_now > 0.03 else -1
        say(0.32 + 0.68 * f, f"Listening to the song: {clock(seg.end)} of {clock(total)}", eta)
    heard = transcriber.transcribe(samples, lang, on_segment=on_segment, offset=offset, prompt=PROMPTS.get(lang))
    fs.atomic_write(out, json.dumps({"words": words, "device": device, "language": heard.lang, "lang_sure": sure,
                                     "lang_votes": votes, "seconds": round(time.time() - t0)}, ensure_ascii=False))  # whole or not there (F08)
    transcriber.close()  # (a phone frees the model's memory before the next step)
    say(1.0, "Done")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # the app shows the last line
        print(f"!! {type(e).__name__}: {e}", flush=True)
        sys.exit(1)
