"""Times and durations written for people."""


def fmt_clock(s):
    s = int(s or 0)
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


def eta_words(sec):
    if sec < 60:
        return "less than a minute"
    m = round(sec / 60)
    return f"{m} min" if m < 60 else f"{m // 60} h {m % 60:02d} min"
