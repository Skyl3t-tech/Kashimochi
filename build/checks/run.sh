#!/bin/bash
# Quick checks run on every push (and by hand): Python errors (pyflakes), the window's JavaScript (eslint, the
# scripts joined in the order index.html loads them), the translation files, and the guard rails that may only
# tighten (file sizes, direct file deletes, raw colours: build/checks/ratchet.py), the design tokens being up to date
# (build/tokens.py), the product rules (build/checks/product.py) and the tests in tests/ (python tests/run.py).
set -e
cd "$(dirname "$0")/../.."
python -m pyflakes app/*.py app/lang/*.py app/infra app/plat app/migrations app/features build/*.py build/checks/*.py tests/*.py
# the app's Settings.get takes the key only (the defaults are in store.py)
! grep -rn 'settings\.get("[a-z_]*", ' app/*.py app/infra app/features
mkdir -p /tmp/kcheck && (cd app/web && cat $(grep -o 'src="[^"]*\.js"' index.html | cut -d'"' -f2)) > /tmp/kcheck/all.js
cp build/checks/.eslintrc.json /tmp/kcheck/
(cd /tmp/kcheck && npx --yes eslint@8 --no-eslintrc -c .eslintrc.json all.js)
cat app/web/icons.js app/web/tokens/palettes.js app/web/gallery.js > /tmp/kcheck/gallery.js
(cd /tmp/kcheck && npx --yes eslint@8 --no-eslintrc -c .eslintrc.json gallery.js)
python - <<'PY'
import json, glob, re
en = set()
for f in glob.glob("app/web/i18n/*.json"):
    d = json.load(open(f, encoding="utf-8"))
    bad = [k for k, v in d.items() if set(re.findall(r"\{\w+\}", k)) != set(re.findall(r"\{\w+\}", v))]
    assert not bad, f"{f}: placeholders differ in {bad[:3]}"
print("translations ok")
PY
python build/tokens.py --check
python build/checks/product.py
python build/checks/imports.py
python build/checks/provenance.py
python build/checks/name.py
python build/checks/test_infra.py > /tmp/kcheck/infra.log 2>&1 || { cat /tmp/kcheck/infra.log; exit 1; }
tail -1 /tmp/kcheck/infra.log
python build/checks/test_phone_net.py
python build/checks/test_translation_split.py
python build/checks/test_credits.py
python build/checks/test_ja_readings.py
python build/checks/test_held.py
python build/checks/test_ocr_tidy.py
python build/checks/test_separate.py  # skipped without the vocals model (KM_VOCAL_MODEL or models/vocals)
python build/checks/ratchet.py
python tests/run.py > /tmp/kcheck/tests.log 2>&1 || { cat /tmp/kcheck/tests.log; exit 1; }  # tests/ (rebuild): unit and security tests
tail -1 /tmp/kcheck/tests.log
echo "checks ok"
