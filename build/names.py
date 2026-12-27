"""The name, icon, ids and version for the build scripts, read from app/appname.py and app/version.py (never typed
in a build file: build/checks/name.py checks that).

    python build/names.py nsh <file>     NSIS !defines (build/make_stage.ps1 writes build/stage/names.nsh)
    python build/names.py sh             shell assignments (build/make_mac.sh: eval "$(python3 build/names.py sh)")
    python build/names.py plist <in> <out> [min macOS]   Info.plist from its template (@NAME@, @APP_ID@, …)
    python build/names.py github         key=value lines for $GITHUB_OUTPUT (the workflows)
    python build/names.py json           everything, for people and tests
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))
import appname  # noqa: E402
import version  # noqa: E402


def numeric(v):
    """'2.0.0-dev' -> '2.0.0.0' (Windows file versions are four numbers)."""
    nums = [int(x) for x in re.findall(r"\d+", v.split("-")[0])][:3]
    return ".".join(str(n) for n in (nums + [0, 0, 0])[:3] + [0])


def values():
    v = version.VERSION
    a = appname
    files = a.asset_names(v)
    return {
        "NAME": a.NAME, "NAME_NATIVE": a.NAME_NATIVE, "SLUG": a.SLUG, "SAME_AS_1X": "1" if a.SAME_AS_1X else "",
        "INSTALL_SLUG": a.INSTALL_SLUG, "INSTALL_NAME": a.INSTALL_NAME, "APP_ID": a.APP_ID, "DATA_ID": a.DATA_ID, "OLD_DATA_ID": a.OLD_DATA_ID,
        "MAC_NAME": a.mac_app_name(v), "MAC_DATA_FOLDER": a.MAC_DATA_FOLDER,
        "PUBLISHER": a.PUBLISHER, "REPO": a.REPO, "HOMEPAGE": a.HOMEPAGE, "ICON_WIN": a.ICON_WIN, "ICON_MAC": a.ICON_MAC,
        "VERSION": v, "LABEL": version.label(v), "VERSION_NUM": numeric(v), "VERSION_SHORT": numeric(v).rsplit(".", 1)[0],
        "WIN_SETUP": files["windows"], "MAC_ARM64": files["mac-arm64"], "MAC_ARM64_LEGACY": files["mac-arm64-legacy"],
        "MAC_INTEL": files["mac-intel"], "OLD_NAMES": " ".join(a.OLD_NAMES),
        **{f"OLD_NAME_{i}": n for i, n in enumerate(a.OLD_NAMES, 1)},
    }


def _sh_quote(s):
    return "'" + str(s).replace("'", "'\"'\"'") + "'"


def main(argv):
    what = argv[1] if len(argv) > 1 else "json"
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # the native name, also where the console's code page can't show it
    v = values()
    if what == "json":
        print(json.dumps({**v, "files": appname.asset_names(v["VERSION"]), "old_update_copies": appname.OLD_UPDATE_COPIES},
                         indent=1))  # ASCII: read by PowerShell too
    elif what == "sh":
        print("\n".join(f"KM_{k}={_sh_quote(x)}" for k, x in v.items()))
    elif what == "github":
        print("\n".join(f"{k.lower()}={x}" for k, x in v.items()))
    elif what == "nsh":
        lines = [f'!define {k} "{str(x).replace(chr(34), "")}"' for k, x in v.items()]
        # UTF-8 with a BOM: makensis /INPUTCHARSET UTF8 reads the native name right
        Path(argv[2]).write_text("\ufeff" + "\n".join(lines) + "\n", encoding="utf-8")
    elif what == "plist":
        text = Path(argv[2]).read_text(encoding="utf-8")
        esc = lambda s: str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")  # noqa: E731
        for k, x in {**v, "MINOS": argv[4] if len(argv) > 4 else "12.0"}.items():
            text = text.replace(f"@{k}@", esc(x))
        left = re.findall(r"@[A-Z_]+@", text)
        if left:
            raise SystemExit(f"Info.plist: unknown {left}")
        Path(argv[3]).write_text(text, encoding="utf-8")
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main(sys.argv)
