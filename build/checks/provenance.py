"""Where code came from (spec-rebuild §6), on every push:

1. docs/functions.md has one row for each function F01–F46, with a mark.
2. A file that says it was ported from V's engine ("Provenance: tobi-engine ...") names its function (Fxx), that row is
   marked "publish", and the file holds none of the paid-app or shared-library names that must be stripped.
3. A file written for a "rewrite" row ("Written for 2.0 (Fxx "rewrite")") belongs to a row marked "rewrite".
4. Files and tests listed in the register exist.

    python build/checks/provenance.py
"""
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
REGISTER = ROOT / "docs/functions.md"
BANNED = re.compile(r"\bPAID\b|\bLINKS\b|\bLINK_SONGS\b|PAID_CLEARED|paid_ok|\b_paid\b|\bclaims?\(|\bmay_process\b|\badded_by\b|"
                    r"\bown_only\b|KM_OWN_ONLY|tobi-library|tobi_library|help_train")
CODE = ("app/**/*.py", "app/**/*.pyw", "app/web/**/*.js", "tests/*.py")


def main():
    errors = []
    rows = {}
    for line in REGISTER.read_text(encoding="utf-8").splitlines():
        m = re.match(r"\|\s*(F\d\d)\s*\|", line)
        if m:
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            rows[m.group(1)] = cells
    want = {f"F{i:02d}" for i in range(1, 47)}
    if set(rows) != want:
        errors.append(f"docs/functions.md: rows missing {sorted(want - set(rows))[:5]}, extra {sorted(set(rows) - want)[:5]}")
    for f, cells in rows.items():
        if len(cells) != 7 or not cells[2]:
            errors.append(f"docs/functions.md: {f} needs 7 cells and a mark")
            continue
        for cell in (cells[4], cells[5]):
            for p in re.findall(r"`([^`]+\.(?:py|pyw|js|md|html|css))`", cell):
                if not (ROOT / p.split(":")[0]).exists():
                    errors.append(f"docs/functions.md: {f} lists {p}, which doesn't exist")
    for pattern in CODE:
        for p in sorted(ROOT.glob(pattern)):
            text = p.read_text(encoding="utf-8", errors="ignore")
            rel = p.relative_to(ROOT).as_posix()
            if "Provenance: tobi-engine" in text:
                ids = re.findall(r"Provenance: tobi-engine[^\n]*\((F\d\d) \"publish\"\)", text)
                if not ids:
                    errors.append(f"{rel}: a ported file names its function: (Fxx \"publish\")")
                for f in ids:
                    if f in rows and not rows[f][2].startswith("publish"):
                        errors.append(f"{rel}: {f} is marked {rows[f][2]!r}, so no engine code may be ported for it")
                for i, line in enumerate(text.splitlines(), 1):
                    if BANNED.search(line):
                        errors.append(f"{rel}:{i}: a name from the paid apps or the shared library: {line.strip()[:80]}")
            for f in re.findall(r"Written for 2\.0 \((F\d\d) \"rewrite\"\)", text):
                if f in rows and not rows[f][2].startswith("rewrite"):
                    errors.append(f"{rel}: {f} is marked {rows[f][2]!r}, not rewrite")
    for e in errors:
        print("PROVENANCE", e)
    if errors:
        sys.exit(1)
    print("provenance ok")


if __name__ == "__main__":
    main()
