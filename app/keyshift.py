"""Key change in its own process (F10, F11): the same sound, SEMI semitones higher or lower, at the same speed.

    python keyshift.py <in> <out .m4a> <semitones> <parent pid>

Signalsmith Stretch (MIT, the python-stretch package) moves the pitch and keeps the voice's character clearer; without
it, 1.10's ffmpeg chain is used (Rubber Band with the formants kept, else a rate change and the tempo back).
Progress lines: "@@ <fraction> <seconds left or -1> <text>", errors "!! <text>".

shift_stretch(): Provenance: tobi-engine 0.72.0, tobi_engine/pipeline/karaoke.py lines 27–72, written by V; published under this repo's GPL-3.0 on 2026-12-19 (F11 "publish")
(adapted: a script of its own in place of the engine's work.run; the ffmpeg fallback is 1.10's own, with Rubber Band).
"""
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import NO_WINDOW, tool  # noqa: E402
from infra.proc import watch_parent  # noqa: E402

SR = 44100


def have_stretch():
    import importlib.util
    return importlib.util.find_spec("python_stretch") is not None


def decode(src, channels=2):
    import numpy as np
    p = subprocess.run([tool("ffmpeg"), "-v", "error", "-nostdin", "-i", str(src), "-f", "f32le", "-ac", str(channels),
                        "-ar", str(SR), "-"], capture_output=True, creationflags=NO_WINDOW, stdin=subprocess.DEVNULL)
    if p.returncode != 0:
        raise RuntimeError("couldn't read the audio: " + p.stderr.decode("utf-8", "replace")[-200:])
    return np.frombuffer(p.stdout, dtype=np.float32).reshape(-1, channels).T.copy()


def shift_stretch(src, out, semi):
    import numpy as np
    import python_stretch as ps
    x = decode(src)
    st = ps.Signalsmith.Stretch()
    st.preset(2, SR)
    st.setTransposeSemitones(float(semi))
    y = np.clip(st.process(x), -1, 1).astype(np.float32)
    del st
    p = subprocess.run([tool("ffmpeg"), "-v", "error", "-nostdin", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", "-",
                        "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out)], input=y.T.tobytes(),
                       capture_output=True, timeout=600, creationflags=NO_WINDOW)
    if p.returncode != 0:
        raise RuntimeError("couldn't save the new key: " + p.stderr.decode("utf-8", "replace")[-200:])


def shift_ffmpeg(src, out, semi):
    """1.10's way: Rubber Band (formants kept), else the rate changed and the tempo put back."""
    ratio = 2 ** (semi / 12)
    err = ""
    for af in (f"rubberband=pitch={ratio:.6f}:formant=preserved",
               f"asetrate={SR}*{ratio:.6f},aresample={SR},atempo={1 / ratio:.6f}"):
        p = subprocess.run([tool("ffmpeg"), "-v", "error", "-nostdin", "-y", "-i", str(src), "-af", af, "-ar", str(SR),
                            "-c:a", "aac", "-b:a", "192k", str(out)], capture_output=True, timeout=900,
                           creationflags=NO_WINDOW, stdin=subprocess.DEVNULL)
        if p.returncode == 0 and Path(out).exists():
            return
        err = p.stderr.decode("utf-8", "replace")[-200:]
        print("key change:", af.split("=")[0], err, flush=True)
    raise RuntimeError("ffmpeg couldn't change the key")


def main(argv):
    src, out, semi = argv[0], argv[1], int(argv[2])
    if len(argv) > 3:
        watch_parent(int(argv[3]))
    print(f"@@ 0.0 -1 {'Signalsmith' if have_stretch() else 'ffmpeg'}", flush=True)
    try:
        (shift_stretch if have_stretch() else shift_ffmpeg)(src, out, semi)
    except Exception as e:
        print(f"!! {e}", flush=True)
        return 1
    print("@@ 1.0 0 done", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
