"""Screenshots of the component gallery (app/web/gallery.html) in every flavour, light and dark, for review and to
spot visual changes between versions. Run by .github/workflows/gallery.yml; also works locally.

    python build/gallery_shots.py OUT_DIR     (needs: pip install playwright && playwright install chromium)
"""
import functools
import http.server
import json
import pathlib
import re
import sys
import threading

from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
WEB = ROOT / "app/web"
out = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "gallery-shots")
out.mkdir(parents=True, exist_ok=True)
flavours = [p[0] for p in json.loads(re.search(r"PALETTES = (\[.*\]);", (WEB / "tokens/palettes.js").read_text(encoding="utf-8")).group(1))]

handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(WEB))
server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
threading.Thread(target=server.serve_forever, daemon=True).start()
url = f"http://127.0.0.1:{server.server_address[1]}/gallery.html"

errors = []
with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1280, "height": 900})
    page.on("pageerror", lambda e: errors.append(str(e)))
    for flavour in flavours:
        for theme in ("light", "dark"):
            page.goto(f"{url}?palette={flavour}&theme={theme}")
            page.wait_for_timeout(500)
            page.screenshot(path=str(out / f"gallery-{flavour}-{theme}.png"), full_page=True)
    browser.close()
server.shutdown()
print(f"{len(flavours) * 2} screenshots in {out}")
if errors:
    sys.exit("page errors: " + "; ".join(errors))
