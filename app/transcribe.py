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
from infra import fs

REPOS = {"turbo": "mobiuslabsgmbh/faster-whisper-large-v3-turbo", "small": "Systran/faster-whisper-small",
         "medium": "Systran/faster-whisper-medium", "large-v3": "Systran/faster-whisper-large-v3"}
SIZES = {"turbo": "1.6 GB", "small": "480 MB", "medium": "1.5 GB", "large-v3": "3 GB"}
PROMPTS = {"ko": "노래 가사입니다.", "ja": "歌の歌詞です。", "zh": "这是歌词。", "en": "Song lyrics."}


def say(frac, text, eta=-1):
    """Progress line for the app: fraction done, seconds left (-1 = not known yet), text."""
    print(f"@@ {frac:.3f} {int(eta)} {text}", flush=True)


def watch_parent(pid):
    """Stop when the app closes, so a transcription never keeps running on its own."""
    import threading
    if not pid:
        return
    if os.name != "nt":
        def poll():
            while True:
                time.sleep(2)
                try:
                    os.kill(pid, 0)
                except OSError:
                    os._exit(3)
        threading.Thread(target=poll, daemon=True).start()
        return

    def wait():
        import ctypes
        k = ctypes.windll.kernel32
        h = k.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
        if h:
            k.WaitForSingleObject(h, 0xFFFFFFFF)
            os._exit(3)
    threading.Thread(target=wait, daemon=True).start()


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


def fetch(url, dest, report, label):
    """Download with resuming and progress."""
    import urllib.request
    part = Path(str(dest) + ".part")
    for attempt in range(8):
        done = part.stat().st_size if part.exists() else 0
        headers = {"User-Agent": "Kashimochi"}
        if done:
            headers["Range"] = f"bytes={done}-"
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=60) as r:
                if done and r.status != 206:
                    done = 0
                total = done + int(r.headers.get("Content-Length") or 0)
                last, t0, start_bytes = 0, time.time(), done
                with open(part, "ab" if done else "wb") as f:
                    while True:
                        b = r.read(1 << 20)
                        if not b:
                            break
                        f.write(b)
                        done += len(b)
                        if total > 5e6 and time.time() - last > 0.5:
                            last = time.time()
                            rate = (done - start_bytes) / max(last - t0, 0.001)
                            eta = (total - done) / rate if rate > 0 and last - t0 > 2 else -1
                            report(done / total, f"{label}: {done / 1e6:.0f} of {total / 1e6:.0f} MB, {rate / 1e6:.1f} MB/s", eta)
            part.replace(dest)
            return
        except OSError as e:
            if attempt == 7:
                raise RuntimeError(f"The model download kept failing ({e}). Check your internet connection.")
            time.sleep(2 * (attempt + 1))


def model_path(name, report):
    """Downloads the model the first time (with progress), then uses the local copy."""
    import urllib.request
    repo = REPOS.get(name, name)
    folder = MODELS / name
    if (folder / "model.bin").exists():
        return str(folder)
    folder.mkdir(parents=True, exist_ok=True)
    label = f"Downloading the {name} speech model (only the first time)"
    report(0.0, label + "...")
    with urllib.request.urlopen(urllib.request.Request(f"https://huggingface.co/api/models/{repo}",
                                                       headers={"User-Agent": "Kashimochi"}), timeout=60) as r:
        files = [s["rfilename"] for s in json.loads(r.read())["siblings"]]
    wanted = [f for f in files if f in ("config.json", "tokenizer.json", "preprocessor_config.json")
              or f.startswith("vocabulary.")]
    for f in wanted + ["model.bin"]:  # model.bin last: its presence means the model is complete
        if not (folder / f).exists():
            fetch(f"https://huggingface.co/{repo}/resolve/main/{f}", folder / f,
                  lambda frac, text, eta=-1: report(frac * 0.3, text, eta), label)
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


def clock(s):
    return f"{int(s // 60)}:{int(s % 60):02d}"


def main():
    audio, lang, model_name, device, out = sys.argv[1:6]
    watch_parent(int(sys.argv[6]) if len(sys.argv) > 6 else 0)
    partial = Path(sys.argv[7]) if len(sys.argv) > 7 else None
    # a song interrupted earlier (app closed) carries on from where it stopped
    words, offset, saved = [], 0.0, {}
    if partial and partial.exists():
        try:
            saved = json.loads(partial.read_text(encoding="utf-8"))
            if saved.get("model") == model_name and saved.get("lang") == lang and saved.get("words"):
                words, offset = saved["words"], float(saved.get("upto") or saved["words"][-1]["e"])
        except (ValueError, KeyError, OSError):
            words, offset = [], 0.0
    gpu_ready = add_gpu_dlls()
    if device == "auto":
        device = "cuda" if gpu_ready and has_cuda() else "cpu"
    path = model_path(model_name, say)
    say(0.3, "Loading the speech model...")
    from faster_whisper import WhisperModel
    try:
        model = WhisperModel(path, device=device, compute_type="float16" if device == "cuda" else "int8",
                             cpu_threads=int(os.environ.get("LYRICARDS_THREADS") or os.cpu_count() or 4))
    except Exception as e:
        if device != "cuda":
            raise
        print(f"graphics card failed ({e}), using the processor", flush=True)
        device = "cpu"
        model = WhisperModel(path, device="cpu", compute_type="int8", cpu_threads=int(os.environ.get("LYRICARDS_THREADS") or os.cpu_count() or 4))
    how = " with the graphics card..." if device == "cuda" else " with the processor (a few minutes)..."
    say(0.32, (f"Picking up where it left off ({clock(offset)})" if offset else "Listening to the song") + how)
    samples = load_audio(audio)
    t_listen = time.time()
    segments, info = model.transcribe(
        samples, language=None if lang == "auto" else lang, beam_size=5, word_timestamps=True, vad_filter=False,
        condition_on_previous_text=False, hallucination_silence_threshold=2.0, no_speech_threshold=0.6,
        initial_prompt=PROMPTS.get(lang), temperature=[0.0, 0.2, 0.4],
        **({"clip_timestamps": f"{offset:.2f}"} if offset else {}))
    total, t0 = info.duration or 1, time.time()
    for seg in segments:
        first = True
        for w in seg.words or []:
            words.append({"w": w.word, "s": round(w.start, 2), "e": round(w.end, 2), "p": round(w.probability, 3),
                          **({"seg_start": True} if first else {})})
            first = False
        if partial:
            tmp = partial.with_suffix(".tmp")
            tmp.write_text(json.dumps({"model": model_name, "lang": lang, "upto": round(seg.end, 2), "words": words},
                                      ensure_ascii=False), encoding="utf-8")
            fs.move(tmp, partial)
        f = min(seg.end / total, 1.0)
        spent = time.time() - t_listen
        done_now = (seg.end - offset) / max(total - offset, 1)  # progress made in this run
        eta = spent * (1 - done_now) / done_now if done_now > 0.03 else -1
        say(0.32 + 0.68 * f, f"Listening to the song: {clock(seg.end)} of {clock(total)}", eta)
    Path(out).write_text(json.dumps({"words": words, "device": device, "language": info.language,
                                     "seconds": round(time.time() - t0)}, ensure_ascii=False), encoding="utf-8")
    say(1.0, "Done")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # the app shows the last line
        print(f"!! {type(e).__name__}: {e}", flush=True)
        sys.exit(1)
