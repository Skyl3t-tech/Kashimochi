"""A Standard MIDI File (type 0) from notes in seconds: the Studio's melody, to carry on in another music app."""
import math
import struct

PPQ = 480


def _vlq(n):
    out = [n & 0x7F]
    n >>= 7
    while n:
        out.append(0x80 | (n & 0x7F))
        n >>= 7
    return bytes(reversed(out))


def _text(kind, s):
    b = s.encode("utf-8")
    return b"\xff" + bytes([kind]) + _vlq(len(b)) + b


def melody_midi(notes, bpm, beat0=0.0, meter="4/4", name="Melody"):
    """notes: [[start s, end s, midi number], ...]. With a tempo, bar 1 starts at beat0 (the song's first downbeat),
    so the notes sit on the other app's grid; a pickup before it gets whole bars of room. Returns (bytes, the number of
    bars added before bar 1)."""
    bpm = bpm if bpm and bpm > 20 else 120.0
    try:
        num, den = (int(x) for x in meter.split("/"))
    except ValueError:
        num, den = 4, 4
    beat = 60.0 / bpm
    bar = beat * num * 4 / den
    first = min((n[0] for n in notes), default=beat0)
    pad = max(0, math.ceil((beat0 - first) / bar - 1e-6)) if first < beat0 else 0
    origin = beat0 - pad * bar  # tick 0
    tick = lambda t: max(0, round((t - origin) / beat * PPQ))  # noqa: E731
    events = []  # (tick, order, bytes): note-offs before note-ons at the same tick
    for s, e, m in notes:
        m = max(0, min(127, int(round(m))))
        a, b = tick(s), max(tick(s) + 1, tick(e))
        events.append((a, 1, bytes([0x90, m, 96])))
        events.append((b, 0, bytes([0x80, m, 0])))
    events.sort(key=lambda x: (x[0], x[1]))
    track = (b"\x00" + _text(0x03, name) +
             b"\x00\xff\x51\x03" + struct.pack(">I", round(60_000_000 / bpm))[1:] +
             b"\x00\xff\x58\x04" + bytes([num, int(math.log2(den)), 24, 8]))
    last = 0
    for t, _, ev in events:
        track += _vlq(t - last) + ev
        last = t
    track += b"\x00\xff\x2f\x00"
    head = b"MThd" + struct.pack(">IHHH", 6, 0, 1, PPQ)
    return head + b"MTrk" + struct.pack(">I", len(track)) + track, pad
