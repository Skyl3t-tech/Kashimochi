"""Makes the Studio's reverb rooms (app/web/ir/*.wav): impulse responses worked out here, not recorded, so they're
ours to share under the app's licence. The window plays them with a ConvolverNode and the exported mix with ffmpeg's
afir filter: the same files, so both sound the same.

Each room: a few early reflections (the walls), then a dense tail of noise that dies away at the room's reverb time,
the highs dying faster than the lows (air and soft surfaces), the two channels different (a wide room). Energy
normalised to 1 per channel, so a wet level of 1 is about as loud as the dry sound.  python build/make_ir.py"""
import wave
from pathlib import Path

import numpy as np

SR = 44100
ROOMS = {  # name: (length s, RT60 s, highs' RT60 s, pre-delay s, early reflections [(s, gain)])
    "room": (1.3, 0.55, 0.30, 0.004, [(0.007, 0.5), (0.011, 0.4), (0.017, 0.35), (0.023, 0.3), (0.031, 0.22)]),
    "hall": (3.4, 2.3, 1.2, 0.022, [(0.019, 0.35), (0.027, 0.3), (0.041, 0.28), (0.053, 0.22), (0.071, 0.18), (0.089, 0.14)]),
    "plate": (2.6, 1.7, 1.5, 0.0, []),
}


def room(length, rt, rt_hi, pre, early, seed):
    rng = np.random.default_rng(seed)
    n = int(length * SR)
    t = np.arange(n) / SR
    out = np.zeros((n, 2))
    for c in range(2):
        noise = rng.standard_normal(n)
        # split into lows and highs (a one-pole low pass), each fading at its own rate
        a = np.exp(-2 * np.pi * 2500 / SR)
        lo = np.zeros(n)
        acc = 0.0
        for i in range(n):  # fine for a few seconds of samples, run once
            acc = (1 - a) * noise[i] + a * acc
            lo[i] = acc
        hi = noise - lo
        env = lambda r: 10 ** (-3 * np.maximum(0, t - pre) / r)  # noqa: E731  (-60 dB at r seconds)
        tail = lo * env(rt) + hi * env(rt_hi) * 0.6
        tail[t < pre] = 0
        fade_in = np.clip((t - pre) / 0.012, 0, 1)  # the tail builds up over a few ms
        tail *= fade_in * (0.5 if early else 1.0)
        for d, g in early:
            i = int((d + (0.0013 if c else 0)) * SR)  # the right channel hears each wall a little later
            if i < n:
                out[i, c] += g * (1 if (i + c) % 3 else -1)
        out[:, c] += tail
        out[-int(0.05 * SR):, c] *= np.linspace(1, 0, int(0.05 * SR))  # no click at the end
        out[:, c] /= np.sqrt((out[:, c] ** 2).sum())
    return out


def main():
    d = Path(__file__).resolve().parent.parent / "app" / "web" / "ir"
    d.mkdir(parents=True, exist_ok=True)
    for k, (name, p) in enumerate(ROOMS.items()):
        x = room(*p, seed=1000 + k)
        x = x / np.abs(x).max() * 0.98  # as large as 16 bits allow; the level is set by the wet gain and the norm below
        with wave.open(str(d / f"{name}.wav"), "wb") as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes((x * 32767).astype("<i2").tobytes())
        print(name, round(len(x) / SR, 2), "s")


if __name__ == "__main__":
    main()
