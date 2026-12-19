"""Memory budget for heavy steps on a phone (spec §3, design-r2-platform §3). Off on a computer (the computer's own
memory handling and the "parallel" setting are as in 1.10).

The device's tier comes from its total memory; before a heavy step, the memory free now must cover the step's measured
peak plus a margin. If it doesn't, memory is collected, and after 5 s it is checked once more; then the step fails with
a plain message (a smaller model, or the computer).

| RAM        | Whisper (default)               | Voice separation                                     |
| >= 10 GB   | large-v3-turbo int8, peak 2.9 GB | HT-Demucs ft fp16, peak 2.8 GB (measured, Fold 7)    |
| 6-9 GB     | small int8 [assumption]          | only with 3 GB free (and peak + margin) [assumption] |
| < 6 GB     | base int8 [assumption]           | off                                                  |

Written for 2.0 (F09 "rewrite"); no engine code.
"""
import gc
import time

GB, MB = 1 << 30, 1 << 20
MARGIN = 400 * MB  # [assumption]
PEAKS = {"turbo": int(2.9 * GB), "small": int(1.0 * GB), "base": int(0.5 * GB),  # small and base: [assumption]
         "separation": int(2.8 * GB)}
TIERS = (  # (lowest total RAM, name, default Whisper model, separation: True / "if_free" / False)
    (10 * GB, "large", "turbo", True),
    (6 * GB, "medium", "small", "if_free"),
    (0, "small", "base", False),
)
SEP_FREE = 3 * GB
BASE_RSS = 200 * MB  # the proof's own process before a step, inside the measured peaks [assumption]
TOO_BIG = ("This phone doesn't have enough free memory for {what} right now. Close other apps, pick a smaller speech "
           "model in Settings, or do it on the computer.")
SEP_OFF = "Taking the voice out needs more memory than this phone has. Do it on the computer."


def tier(ram_total):
    """-> {"name", "whisper", "separation"} for a device with this much memory (0 = not known: the middle tier)."""
    if not ram_total:
        ram_total = 8 * GB
    for low, name, whisper, sep in TIERS:
        if ram_total >= low:
            return {"name": name, "whisper": whisper, "separation": sep}
    return {"name": "small", "whisper": "base", "separation": False}


def peak(what, model=None):
    if what == "separation":
        return PEAKS["separation"]
    return PEAKS.get(model or "", PEAKS["turbo"])


def admit(facts, what, model=None, sleep=time.sleep, collect=gc.collect):
    """Before a heavy step: None when it may start, else the plain message to fail it with.
    what: "whisper" or "separation"; model: the Whisper model the step will load."""
    t = tier(facts.device().ram_total)
    if what == "separation" and t["separation"] is False:
        return SEP_OFF
    need = peak(what, model) + MARGIN
    # On a phone the step runs inside the app: what the app already holds beyond the proof's own start counts as paid.
    own = getattr(facts, "ram_own", None)
    need -= max(0, (own() if own else 0) - BASE_RSS)
    if what == "separation" and t["separation"] == "if_free":
        need = max(need, SEP_FREE)
    if facts.ram_available() >= need:
        return None
    collect()
    sleep(5)
    if facts.ram_available() >= need:
        return None
    return TOO_BIG.format(what="taking the voice out" if what == "separation" else "writing down the lyrics")
