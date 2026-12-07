"""The studio's echo and reverb settings for a mix."""


# The Studio's effects, the same in the window (studio.js) and in the exported mix: echo = two repeats a beat apart
# (or 3/8 s without a tempo); reverb = a room made of short repeats. Amounts 0-1.
REVERB_TAPS = [(0.023, 0.50), (0.037, 0.44), (0.051, 0.40), (0.067, 0.35), (0.083, 0.31), (0.101, 0.27),
               (0.127, 0.23), (0.151, 0.19), (0.179, 0.16), (0.211, 0.13), (0.251, 0.10), (0.293, 0.08)]


def studio_fx(l, bpm, length):
    """ffmpeg filters for a layer's fades, echo and reverb (after its trim)."""
    out = ""
    fi, fo = max(0.0, float(l.get("fade_in") or 0)), max(0.0, float(l.get("fade_out") or 0))
    if fi > 0.01:
        out += f",afade=t=in:st=0:d={fi:.3f}"
    if fo > 0.01 and length < 1e8:
        out += f",afade=t=out:st={max(0.0, length - fo):.3f}:d={fo:.3f}"
    taps = []
    echo = max(0.0, min(1.0, float(l.get("echo") or 0)))
    if echo > 0.01:
        d = 60 / bpm if bpm > 0 else 0.375
        taps += [(d, 0.5 * echo), (2 * d, 0.25 * echo)]
    rev = max(0.0, min(1.0, float(l.get("reverb") or 0)))
    if rev > 0.01:
        taps += [(t, g * rev) for t, g in REVERB_TAPS]
    if taps:
        out += ",apad=pad_dur=1.5,aecho=1:1:" + "|".join(f"{t * 1000:.0f}" for t, _ in taps) + ":" + "|".join(f"{g:.3f}" for _, g in taps)
    return out
