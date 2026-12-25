"""Guard rails that can only tighten (App Framework, phase A).

Two kinds of rule, compared with build/checks/baseline.json:
- size: no file over LIMIT lines, except the ones recorded in the baseline, which may only shrink;
- patterns: things that caused bugs before. Their total count across the app may only go down,
  so code can move between files, but no new occurrence can be added.

    python build/checks/ratchet.py            # check (run.sh, CI)
    python build/checks/ratchet.py --update   # record lower numbers after a cleanup (never raises them)

A line that really needs a banned pattern ends with a comment containing "check: allow" and the reason.
"""
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
BASELINE = ROOT / "build/checks/baseline.json"
LIMIT = 600  # lines per file
SIZE_FILES = ["app/*.py", "app/*.pyw", "app/lang/*.py", "app/infra/*.py", "app/plat/*.py", "app/migrations/*.py", "app/features/**/*.py", "app/web/*.js", "app/web/pages/*.js", "app/web/parts/*.js", "app/web/*.css", "app/web/css/*.css"]

PATTERNS = {
    # Deleting, moving or renaming files directly: Windows may still hold them open, and the operation stops
    # half-way (the 1.8.0 start-over bug). Only app/infra/fs.py does it (retries, a queue for the next start).
    "file-ops": (["app/*.py", "app/*.pyw", "app/lang/*.py", "app/migrations/*.py", "app/features/**/*.py"],
                 r"\bos\.(remove|unlink|rmdir|replace|rename)\(|\bshutil\.(rmtree|move)\(|\.unlink\(|\.rmdir\(|\.rename\("),
    # Colours written in the stylesheet instead of the palette variables (phase B moves them to tokens).
    "raw-colour": (["app/web/*.css", "app/web/css/*.css"],
                   r"[:\s,(]#(?:[0-9a-fA-F]{3,4}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})\b|\brgba?\("),
    # Colours set from JavaScript (style.color = '#…'): same reason.
    "js-colour": (["app/web/*.js", "app/web/pages/*.js", "app/web/parts/*.js"], r"['\"`]#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})['\"`]|['\"`]rgba?\("),
}


def files(globs):
    out = []
    for g in globs:
        out += sorted(ROOT.glob(g))
    return out


def lines_of(p):
    return p.read_text(encoding="utf-8", errors="ignore").splitlines()


def measure():
    sizes = {p.relative_to(ROOT).as_posix(): len(lines_of(p)) for p in files(SIZE_FILES)}
    counts = {}
    for name, (globs, rx) in PATTERNS.items():
        r = re.compile(rx)
        per = {}
        for p in files(globs):
            n = sum(len(r.findall(line)) for line in lines_of(p) if "check: allow" not in line)
            if n:
                per[p.relative_to(ROOT).as_posix()] = n
        counts[name] = per
    return sizes, counts


def main():
    base = json.loads(BASELINE.read_text(encoding="utf-8")) if BASELINE.exists() else {"size": {}, "patterns": {}}
    sizes, counts = measure()

    if "--update" in sys.argv:
        first = not BASELINE.exists()
        size = {f: n if first else min(n, base["size"][f]) for f, n in sizes.items()
                if n > LIMIT and (first or f in base["size"])}
        pats = {}
        for name, per in counts.items():
            total = sum(per.values())
            if not first and name in base["patterns"]:
                total = min(total, base["patterns"][name])
            pats[name] = total
        BASELINE.write_text(json.dumps({"size": dict(sorted(size.items())), "patterns": pats}, indent=1) + "\n",
                            encoding="utf-8")
        print("baseline written:", len(size), "oversized files;", pats)
        return

    errors = []
    for f, n in sorted(sizes.items()):
        if n <= LIMIT:
            continue
        was = base["size"].get(f)
        if was is None:
            errors.append(f"{f}: {n} lines (limit {LIMIT}). Split it, or put the new code in its own module.")
        elif n > was:
            errors.append(f"{f}: grew from {was} to {n} lines. Put the new code in its own module.")
        elif n < was:
            print(f"note: {f} shrank from {was} to {n} lines; run ratchet.py --update to lock it in")
    for name, per in counts.items():
        total, was = sum(per.values()), base["patterns"].get(name, 0)
        if total > was:
            where = ", ".join(f"{f} ({n})" for f, n in sorted(per.items()))
            errors.append(f"{name}: {total} occurrences, baseline {was}. See the rule in ratchet.py. Now in: {where}")
        elif total < was:
            print(f"note: {name} went down from {was} to {total}; run ratchet.py --update to lock it in")
    for e in errors:
        print("RATCHET", e)
    if errors:
        sys.exit(1)
    print("ratchet ok")


if __name__ == "__main__":
    main()
