"""How many font sizes and weights each page shows (ui-ux rule: at most 3 sizes and 2 weights per page).

    python build/eval/type_count.py [base url] [page ...]      e.g. http://127.0.0.1:8790/?t=dev decks library

Counts the computed size and weight of every visible piece of text in #main (a page's own content; not the nav).
Needs a running test server and Playwright with Chrome. One page: also lists which elements use each pair.
"""
import sys
from playwright.sync_api import sync_playwright
args = sys.argv[1:]
base = args.pop(0) if args and args[0].startswith('http') else 'http://127.0.0.1:8790/?t=dev'
pages = args or ['decks']
JS = """()=>{const out={};const main=document.querySelector('#main');
 const w=document.createTreeWalker(main,NodeFilter.SHOW_TEXT);let n;
 while(n=w.nextNode()){const t=n.textContent.trim(); if(!t) continue; const el=n.parentElement; if(!el||!el.offsetParent) continue;
  const cs=getComputedStyle(el); const k=cs.fontSize+' '+cs.fontWeight; (out[k]=out[k]||[]).push((el.className||el.tagName)+':'+t.slice(0,18));}
 return out}"""
with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    pg = b.new_page(viewport={"width":1280,"height":900})
    pg.goto(base); pg.wait_for_timeout(3000); pg.evaluate("document.querySelectorAll('#sheet-root .scrim').forEach(s=>s.remove())")
    for page in pages:
        pg.evaluate(f"go('{page}')"); pg.wait_for_timeout(2500)
        r = pg.evaluate(JS)
        sizes = sorted({k.split()[0] for k in r}, key=lambda x: float(x[:-2])); weights = sorted({k.split()[1] for k in r})
        print(f"{page}: {len(sizes)} sizes {sizes}, {len(weights)} weights {weights}")
        if len(pages) == 1:
            for k, v in sorted(r.items()): print("  ", k, v[:4])
    b.close()
