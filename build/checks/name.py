"""The app's name lives in app/appname.py only (spec-rebuild §8).

1. The build, installer, update and start-up files never spell a name (today's, a former one, or V's new one): they read
   app/appname.py (Python), build/names.py (installers, Mac bundle, workflows). Allowed in them: 1.x's update file
   names (the alias copies 1.x looks for) and the repo's own address (it changes only with decision D4).
2. Everywhere else in app/, build/ and .github/ the names left (Anki deck and note names, keychain service, i18n texts…)
   may only get fewer: LEFT below is the count at the last change; lower it when you remove some.

    python build/checks/name.py          check
    python build/checks/name.py --list   every place a name is still written, by file and line
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "app"))
import appname  # noqa: E402

STRICT = [
    "build/installer/setup.nsi", "build/installer/launcher.nsi", "build/mac/Info.plist", "build/mac/launcher.c",
    "build/make_mac.sh", "build/make_stage.ps1", "build/names.py", "build/release_feed.py",
    ".github/workflows/build.yml", ".github/workflows/release.yml",
    "app/updatefeed.py", "app/features/models/downloads.py", "app/features/models/api.py", "app/lyricards.pyw",
    "app/server.py", "app/plat/desktop.py", "app/lyrics.py", "app/deepl.py", "app/version.py",
    "app/features/settings/api.py", "app/features/support/api.py", "app/features/backup/api.py",
]
LEFT = 708  # names still written outside STRICT and appname.py (see --list); may only go down
NOT_COUNTED = ("app/appname.py", "CHANGELOG.md", "THIRD_PARTY_NOTICES.md", "build/checks/name.py")


def names():
    """Every spelling to look for: the current values and the former names (case as written)."""
    return sorted({appname.NAME, appname.NAME_NATIVE, appname.SLUG, appname.INSTALL_NAME, *appname.OLD_NAMES} - {""},
                  key=len, reverse=True)


def allowed_spans(line):
    """Parts of a line that may spell a name: 1.x's update file names and the repo's address."""
    old = "|".join(re.escape(n) for n in appname.OLD_NAMES)
    pats = [rf"\b(?:{old})-(?:Setup\.exe|mac(?:-legacy|-intel)?\.dmg)", re.escape(appname.REPO)]
    return [m.span() for p in pats for m in re.finditer(p, line)]


def hits(path, strict):
    out = []
    try:
        text = (ROOT / path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return out
    pat = re.compile("|".join(re.escape(n) for n in names()))
    for no, line in enumerate(text.splitlines(), 1):
        spans = allowed_spans(line) if strict else []
        for m in pat.finditer(line):
            if not any(a <= m.start() and m.end() <= b for a, b in spans):
                out.append((path, no, line.strip()[:140]))
    return out


def others():
    files = []
    for base in ("app", "build", ".github"):
        for p in sorted((ROOT / base).rglob("*")):
            rel = p.relative_to(ROOT).as_posix()
            if (p.is_file() and p.suffix in (".py", ".pyw", ".js", ".html", ".css", ".json", ".yml", ".nsi", ".sh", ".ps1",
                                             ".c", ".plist", ".svg", ".md") and "__pycache__" not in rel
                    and rel not in STRICT and rel not in NOT_COUNTED and "/stage/" not in rel and "/downloads/" not in rel):
                files.append(rel)
    return [h for f in files for h in hits(f, False)]


def main(argv):
    bad = [h for f in STRICT for h in hits(f, True)]
    rest = others()
    if "--list" in argv:
        for f, no, line in rest:
            print(f"{f}:{no}: {line}")
        print(f"{len(rest)} places outside the build files")
        return 0
    for f, no, line in bad:
        print(f"{f}:{no}: spells the app's name (read it from app/appname.py or build/names.py): {line}")
    if len(rest) > LEFT:
        print(f"the app's name is written in {len(rest)} places outside app/appname.py, more than {LEFT}: "
              "read it from app/appname.py (python build/checks/name.py --list)")
    if bad or len(rest) > LEFT:
        return 1
    print(f"name ok ({len(rest)} places left outside the build files, limit {LEFT})")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
