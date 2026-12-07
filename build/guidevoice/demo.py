"""Guide voice (1.8) — listening test. Re-sings a few VocalSet singers (CC BY 4.0, a cappella) with Seed-VC (GPL-3.0)
in a fixed male or female voice, in their own key and a few semitones up or down, next to the usual pitch shift
(ffmpeg rubberband), and times it on the processor. The results go to the "guide-voice-demo" release to listen to.

usage: python demo.py VOCALSET_DIR SEEDVC_DIR OUT_DIR"""
import glob
import json
import os
import subprocess
import sys
import time
from pathlib import Path

vs, seed, out = (Path(a).resolve() for a in sys.argv[1:4])
out.mkdir(parents=True, exist_ok=True)


def dur(p):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                       capture_output=True, text=True)
    return float(r.stdout.strip() or 0)


def excerpts(singer):
    """A singer's excerpts sung plainly ("straight"), longest first."""
    files = [f for f in glob.glob(str(vs / "**" / f"{singer}*" / "**" / "*.wav"), recursive=True)
             if "excerpt" in f.lower() and "straight" in f.lower()]
    files = sorted(set(files), key=lambda f: -dur(f))
    return files


def clip(src, dst, seconds):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-t", str(seconds), "-ac", "1", "-ar", "44100", str(dst)], check=True)


def mp3(wav, name):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(wav), "-b:a", "160k", str(out / name)], check=True)


FILL = os.environ.get("FILLGAP", "") not in ("", "0")
if FILL:  # short pitch dropouts (up to 80 ms) bridged before conversion: a test for the little cuts V hears
    inf = seed / "inference.py"
    src = inf.read_text()
    helper = """
def _fill_f0(f, maxgap=8):
    f = f.copy(); v = f > 1; i = 0; n = len(f)
    while i < n:
        if not v[i]:
            j = i
            while j < n and not v[j]:
                j += 1
            if i > 0 and j < n and j - i <= maxgap:
                f[i:j] = np.exp(np.linspace(np.log(f[i - 1]), np.log(f[j]), j - i + 2)[1:-1])
            i = j
        else:
            i += 1
    return f
"""
    if "_fill_f0" not in src:
        src = src.replace("def adjust_f0_semitones", helper + "\n\ndef adjust_f0_semitones", 1)
        src = src.replace("F0_alt = f0_fn(converted_waves_16k[0], thred=0.03)",
                          "F0_alt = _fill_f0(f0_fn(converted_waves_16k[0], thred=0.03))", 1)
        src = src.replace("F0_ori = f0_fn(ori_waves_16k[0], thred=0.03)", "F0_ori = _fill_f0(f0_fn(ori_waves_16k[0], thred=0.03))", 1)
        assert src.count("_fill_f0(") == 3
        inf.write_text(src)

singers = sorted({Path(p).name for p in glob.glob(str(vs / "**" / "*male*"), recursive=True) if Path(p).is_dir()})
print("singers:", singers)
male = sorted({s for s in singers if s.startswith("male")}, key=lambda s: int("".join(c for c in s if c.isdigit()) or 0))
female = sorted({s for s in singers if s.startswith("female")}, key=lambda s: int("".join(c for c in s if c.isdigit()) or 0))
refs = {"male": male[-1], "female": female[-1]}          # the guide voices
srcs = {"male": male[0], "female": female[0]}            # singers to re-sing (other people)
work = out.parent / "gv-work"
work.mkdir(exist_ok=True)
for kind, who in refs.items():
    clip(excerpts(who)[0], work / f"ref-{kind}.wav", 20)
    mp3(work / f"ref-{kind}.wav", f"0-reference-voice-{kind}.mp3")
times = {}
for kind, who in srcs.items():
    src = work / f"src-{kind}.wav"
    clip(excerpts(who)[0], src, 15)
    mp3(src, f"1-{kind}-original.mp3")
    for semi in [int(x) for x in os.environ.get("SEMIS", "0,3,-3").split(",")]:
        tag = f"{'+' if semi > 0 else ''}{semi}"
        if semi:  # the usual pitch shift, to compare
            r = 2 ** (semi / 12)
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-af", f"rubberband=pitch={r:.6f}:formant=preserved",
                            str(work / "rb.wav")], check=True)
            mp3(work / "rb.wav", f"2-{kind}-{tag}-pitch-shift-(1.7).mp3")
        od = work / f"vc-{kind}-{semi}"
        t0 = time.time()
        subprocess.run([sys.executable, "inference.py", "--source", str(src), "--target", str(work / f"ref-{kind}.wav"),
                        "--output", str(od), "--diffusion-steps", os.environ.get("STEPS", "10"), "--f0-condition", "True",
                        "--auto-f0-adjust", "False", "--semi-tone-shift", str(semi), "--fp16", "False"],
                       cwd=seed, check=True)
        times[f"{kind} {tag}"] = round(time.time() - t0, 1)
        wav = sorted(od.glob("*.wav"))[-1]
        mp3(wav, f"3-{kind}-{tag}-guide-voice-{os.environ.get('STEPS', '10')}steps{'-fill' if FILL else ''}.mp3")
info = {"seconds_of_audio": 15, "processor_seconds": times,
        "references": refs, "sources": srcs, "machine": os.cpu_count()}
(out / "demo.json").write_text(json.dumps(info, indent=1))
print(json.dumps(info, indent=1))
