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
import os
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import GPU_LIBS, NO_WINDOW, tool  # noqa: E402

SAMPLE_RATE = 44100
N_SAMPLES = int(7.8 * SAMPLE_RATE)  # the model's fixed window
VOCALS = 3  # stems come out as drums, bass, other, vocals


def say(frac, eta, text):
    print(f"@@ {frac:.4f} {eta:.0f} {text}", flush=True)


def watch_parent(pid):
    """Ends this process if the app closes."""
    import threading

    def wait():
        while True:
            time.sleep(2)
            try:
                if sys.platform == "win32":
                    import ctypes
                    h = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)
                    if not h:
                        os._exit(3)
                    code = ctypes.c_ulong()
                    ctypes.windll.kernel32.GetExitCodeProcess(h, ctypes.byref(code))
                    ctypes.windll.kernel32.CloseHandle(h)
                    if code.value != 259:
                        os._exit(3)
                else:
                    os.kill(pid, 0)
            except OSError:
                os._exit(3)
    threading.Thread(target=wait, daemon=True).start()


def onnxruntime(device):
    """The graphics-card build of onnxruntime when it was set up (Settings → Transcription → graphics card),
    otherwise the regular one. Returns (module, providers)."""
    gpu_ort = GPU_LIBS / "ort"
    if device != "cpu" and (gpu_ort / "onnxruntime").exists():
        for bin_dir in GPU_LIBS.glob("nvidia/*/bin"):
            if hasattr(os, "add_dll_directory"):
                os.add_dll_directory(str(bin_dir))
            os.environ["PATH"] = str(bin_dir) + os.pathsep + os.environ.get("PATH", "")
        sys.path.insert(0, str(gpu_ort))
    import onnxruntime as ort
    if device != "cpu" and "CUDAExecutionProvider" in ort.get_available_providers():
        return ort, ["CUDAExecutionProvider", "CPUExecutionProvider"]
    return ort, ["CPUExecutionProvider"]


def session(ort, model, providers):
    """The vocals model, ready to run. On the graphics card with every graph optimization; on the processor with none:
    there, onnxruntime's optimizations (any level, 1.23 to 1.32) need over 7 GB just to load the model, and the
    process is killed; without them it loads in about 350 MB and runs at the same speed."""
    level = ort.GraphOptimizationLevel
    if providers[0] == "CUDAExecutionProvider":
        opts = ort.SessionOptions()
        opts.graph_optimization_level = level.ORT_ENABLE_ALL
        sess = ort.InferenceSession(model, sess_options=opts, providers=providers)
        if sess.get_providers()[0] == "CUDAExecutionProvider":
            return sess
        del sess  # the graphics card wasn't usable after all: load it again for the processor
    opts = ort.SessionOptions()
    opts.graph_optimization_level = level.ORT_DISABLE_ALL
    return ort.InferenceSession(model, sess_options=opts, providers=["CPUExecutionProvider"])


def load(path):
    import numpy as np
    p = subprocess.run([tool("ffmpeg"), "-v", "error", "-nostdin", "-i", str(path), "-f", "f32le", "-ac", "2",
                        "-ar", str(SAMPLE_RATE), "-"], capture_output=True, creationflags=NO_WINDOW)
    if p.returncode != 0:
        raise RuntimeError("couldn't read the audio: " + p.stderr.decode("utf-8", "replace")[-300:])
    return np.frombuffer(p.stdout, dtype=np.float32).reshape(-1, 2).T.copy()  # (2, samples)


def main():
    src, dst, model, device = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
    if len(sys.argv) > 5 and sys.argv[5] != "0":
        watch_parent(int(sys.argv[5]))
    music = sys.argv[6] if len(sys.argv) > 6 else ""
    voice_hq = sys.argv[7] if len(sys.argv) > 7 else ""
    import numpy as np
    say(0, -1, "Separating the vocals: loading...")
    mix = load(src)
    ort, providers = onnxruntime(device)
    sess = session(ort, model, providers)
    on_gpu = sess.get_providers()[0] == "CUDAExecutionProvider"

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
        stems = sess.run(["stems"], {"mix": chunk[np.newaxis].astype(np.float32)})[0][0]
        n = end - start
        out[:, start:end] += stems[VOCALS, :, :n] * window[:n]
        weight[start:end] += window[:n]
        done = (i + 1) / chunks
        took = time.time() - t0
        say(done, took / done * (1 - done), f"Separating the vocals on the {where}: {i + 1} of {chunks}")
    out /= np.maximum(weight, 1e-8)

    # 16 kHz mono is what the transcription reads; FLAC keeps the file small
    voice = np.clip(out.mean(axis=0), -1, 1).astype(np.float32)
    p = subprocess.run([tool("ffmpeg"), "-v", "error", "-nostdin", "-y", "-f", "f32le", "-ar", str(SAMPLE_RATE), "-ac", "1",
                        "-i", "-", "-ar", "16000", "-ac", "1", str(dst)], input=voice.tobytes(), capture_output=True,
                       creationflags=NO_WINDOW)
    if p.returncode != 0:
        raise RuntimeError("couldn't save the vocals: " + p.stderr.decode("utf-8", "replace")[-300:])
    if music:
        # the song without the singer: everything but the vocals, in stereo at full quality
        say(1, 0, "Saving the music without the voice...")
        rest = np.clip(mix[:, :total] - out, -1, 1).T.astype(np.float32).copy()
        p = subprocess.run([tool("ffmpeg"), "-v", "error", "-nostdin", "-y", "-f", "f32le", "-ar", str(SAMPLE_RATE), "-ac", "2",
                            "-i", "-", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(music)],
                           input=rest.tobytes(), capture_output=True, creationflags=NO_WINDOW)
        if p.returncode != 0:
            raise RuntimeError("couldn't save the music: " + p.stderr.decode("utf-8", "replace")[-300:])
    if voice_hq:
        sing = np.clip(out, -1, 1).T.astype(np.float32).copy()
        p = subprocess.run([tool("ffmpeg"), "-v", "error", "-nostdin", "-y", "-f", "f32le", "-ar", str(SAMPLE_RATE), "-ac", "2",
                            "-i", "-", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(voice_hq)],
                           input=sing.tobytes(), capture_output=True, creationflags=NO_WINDOW)
        if p.returncode != 0:
            raise RuntimeError("couldn't save the voice: " + p.stderr.decode("utf-8", "replace")[-300:])
    say(1, 0, "Vocals separated.")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # noqa: BLE001
        print(f"!! {e}", flush=True)
        sys.exit(1)
