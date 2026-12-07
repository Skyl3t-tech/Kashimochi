"""Report (doesn't fail): translation keys whose English text isn't found in the app's code.

The window also translates text built at run time (plurals, numbers put in as {n}, two strings joined), so a key
listed here may still be in use: check before removing it. Run by hand during cleanups:

    python build/checks/i18n_unused.py
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
code = "\n".join(p.read_text(encoding="utf-8") for g in ("app/**/*.py", "app/web/**/*.js", "app/web/*.html", "app/*.pyw")
                 for p in ROOT.glob(g)).replace("\\'", "'").replace('\\"', '"')
keys = json.loads((ROOT / "app/web/i18n/fr.json").read_text(encoding="utf-8"))
out = []
for k in keys:
    parts = [p for p in re.split(r"\{\w+\}", k) if p.strip()]
    if k in code or ("{" in k and all(p.strip() in code for p in parts)):
        continue
    out.append(k)
print(f"{len(out)} of {len(keys)} keys not found as written (check each before removing):")
for k in out:
    print("  " + k)
