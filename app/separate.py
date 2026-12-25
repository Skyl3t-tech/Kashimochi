"""Clean vocals: separates the singing from the music before transcription, so Whisper hears the voice
more clearly (better lyrics and word timings). Runs in its own process, like transcribe.py:

    python separate.py <audio in> <vocals out .flac> <model .onnx> <device auto|cpu|cuda> <parent pid> [<music out .m4a> <voice out .m4a>]

With the last two paths, it also saves the song as two parts at full quality, for karaoke: the music without the
voice (the mix minus the separated vocals), and the voice alone. Played together they make the original song.

Model: the vocals specialist of Meta's HT-Demucs v4 fine-tuned bag (htdemucs_ft), exported to ONNX by
StemSplit (huggingface.co/StemSplitio/htdemucs-ft-vocals-onnx). The chunking below follows their
demucs-onnx package (MIT). Weights: MIT, Meta / Alexandre Défossez et al.
Progress lines: "@@ <fraction> <seconds left or -1> <text>", errors "!! <text>".
"""
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import NO_WINDOW, tool  # noqa: E402
from plat import P  # noqa: E402
from infra import fs  # noqa: E402
from infra.proc import watch_parent  # noqa: E402  (ends this process when the app closes, F10)

SAMPLE_RATE = 44100
N_SAMPLES = int(7.8 * SAMPLE_RATE)  # the model's fixed window
VOCALS = 3  # stems come out as drums, bass, other, vocals


def say(frac, eta, text):
    print(f"@@ {frac:.4f} {eta:.0f} {text}", flush=True)


def load(path):
    import numpy as np
    p = subprocess.run([tool("ffmpeg"), "-v", "error", "-nostdin", "-i", str(path), "-f", "f32le", "-ac", "2",
                        "-ar", str(SAMPLE_RATE), "-"], capture_output=True, creationflags=NO_WINDOW)
    if p.returncode != 0:
        raise RuntimeError("couldn't read the audio: " + p.stderr.decode("utf-8", "replace")[-300:])
    return np.frombuffer(p.stdout, dtype=np.float32).reshape(-1, 2).T.copy()  # (2, samples)


def main(argv=None):
    """argv: the command line without the script's name (on Android the step runs as a thread: plat/inproc.py)."""
    argv = sys.argv[1:] if argv is None else list(argv)
    src, dst, model, device = argv[0], argv[1], argv[2], argv[3]
    if len(argv) > 4 and argv[4] != "0":
        watch_parent(int(argv[4]))
    music = argv[5] if len(argv) > 5 else ""
    voice_hq = argv[6] if len(argv) > 6 else ""
    import numpy as np
    say(0, -1, "Separating the vocals: loading...")
    mix = load(src)
    # onnxruntime through the platform layer (plat OnnxSession): on the graphics card with every graph optimisation;
    # on the processor with none (with them the vocals model needs over 7 GB just to load and the process is killed;
    # without them it loads in about 350 MB and runs at the same speed)
    sess = P.ml.onnx(model, device=device, optimize=False, quiet=False)
    on_gpu = sess.on_gpu()

    total = mix.shape[1]
    overlap = N_SAMPLES // 4
    stride = N_SAMPLES - overlap
    chunks = max(1, (total + stride - 1) // stride)
    window = np.ones(N_SAMPLES, dtype=np.float32)
    fade = np.linspace(0, 1, overlap, dtype=np.float32)
    window[:overlap], window[-overlap:] = fade, fade[::-1]
    out = np.zeros((2, total), dtype=np.float32)
    weight = np.zeros(total, dtype=np.float32)
    t0 = time.time()
    where = "graphics card" if on_gpu else "processor"
    for i in range(chunks):
        start = i * stride
        end = min(start + N_SAMPLES, total)
        chunk = mix[:, start:end]
        if chunk.shape[1] < N_SAMPLES:
            chunk = np.pad(chunk, ((0, 0), (0, N_SAMPLES - chunk.shape[1])))
        stems = sess.run({"mix": chunk[np.newaxis].astype(np.float32)}, ["stems"])[0][0]
        n = end - start
        out[:, start:end] += stems[VOCALS, :, :n] * window[:n]
        weight[start:end] += window[:n]
        done = (i + 1) / chunks
        took = time.time() - t0
        say(done, took / done * (1 - done), f"Separating the vocals on the {where}: {i + 1} of {chunks}")
    out /= np.maximum(weight, 1e-8)
    sess.close()  # (a phone frees the model's memory before saving)

    # 16 kHz mono is what the transcription reads; FLAC keeps the file small
    voice = np.clip(out.mean(axis=0), -1, 1).astype(np.float32)
    # each file is written under its .partial name and takes its real name only when complete (F08)
    with fs.writing(dst) as tmp:
        p = subprocess.run([tool("ffmpeg"), "-v", "error", "-nostdin", "-y", "-f", "f32le", "-ar", str(SAMPLE_RATE), "-ac", "1",
                            "-i", "-", "-ar", "16000", "-ac", "1", str(tmp)], input=voice.tobytes(), capture_output=True,
                           creationflags=NO_WINDOW)
        if p.returncode != 0:
            fs.delete(tmp)
    if p.returncode != 0:
        raise RuntimeError("couldn't save the vocals: " + p.stderr.decode("utf-8", "replace")[-300:])
    if music:
        # the song without the singer: everything but the vocals, in stereo at full quality
        say(1, 0, "Saving the music without the voice...")
        rest = np.clip(mix[:, :total] - out, -1, 1).T.astype(np.float32).copy()
        with fs.writing(music) as tmp:
            p = subprocess.run([tool("ffmpeg"), "-v", "error", "-nostdin", "-y", "-f", "f32le", "-ar", str(SAMPLE_RATE), "-ac", "2",
                                "-i", "-", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(tmp)],
                               input=rest.tobytes(), capture_output=True, creationflags=NO_WINDOW)
            if p.returncode != 0:
                fs.delete(tmp)
        if p.returncode != 0:
            raise RuntimeError("couldn't save the music: " + p.stderr.decode("utf-8", "replace")[-300:])
    if voice_hq:
        sing = np.clip(out, -1, 1).T.astype(np.float32).copy()
        with fs.writing(voice_hq) as tmp:
            p = subprocess.run([tool("ffmpeg"), "-v", "error", "-nostdin", "-y", "-f", "f32le", "-ar", str(SAMPLE_RATE), "-ac", "2",
                                "-i", "-", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(tmp)],
                               input=sing.tobytes(), capture_output=True, creationflags=NO_WINDOW)
            if p.returncode != 0:
                fs.delete(tmp)
        if p.returncode != 0:
            raise RuntimeError("couldn't save the voice: " + p.stderr.decode("utf-8", "replace")[-300:])
    say(1, 0, "Vocals separated.")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # noqa: BLE001
        print(f"!! {e}", flush=True)
        sys.exit(1)
