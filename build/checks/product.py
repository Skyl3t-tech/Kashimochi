"""Product rules from foundations/philosophy.md (App Framework, framework/product-rules.md), on every push.

1. Once free, always free: a feature listed in docs/released-free.txt can't have tier "paid".
2. Every paid feature says why (running cost or convenience).
3. No analytics or tracking SDKs, and no calls to their hosts.

Rules 1 and 2 read the feature manifests (app/features/<name>/__init__.py, FEATURE = dict(...)), which arrive with
phase C; until then only rule 3 has something to check.

    python build/checks/product.py
"""
import ast
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
RELEASED_FREE = ROOT / "docs/released-free.txt"
TRACKERS = re.compile(
    r"google-analytics|googletagmanager|firebase[-_/.]?analytics|mixpanel|segment\.(io|com)|analytics-node|"
    r"amplitude|posthog|hotjar|appsflyer|adjust\.com|facebook\.com/tr|doubleclick", re.I)
CODE = ("*.py", "*.pyw", "*.js", "*.ts", "*.html", "requirements*.txt")
SKIP = {"node_modules", ".git", "dist", "vendor", "venv", ".venv", "build", "__pycache__"}


def manifests():
    for p in sorted(ROOT.glob("app/features/*/__init__.py")):
        for node in ast.parse(p.read_text(encoding="utf-8")).body:
            if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "FEATURE" for t in node.targets):
                v = node.value
                yield p, (ast.literal_eval(v) if isinstance(v, ast.Dict) else
                          {k.arg: ast.literal_eval(k.value) for k in v.keywords})


def main():
    errors = []
    free = set()
    if RELEASED_FREE.exists():
        free = {ln.split("#")[0].strip() for ln in RELEASED_FREE.read_text(encoding="utf-8").splitlines()} - {""}
    for path, f in manifests():
        name, tier = f.get("name"), f.get("tier", "core")
        rel = path.relative_to(ROOT).as_posix()
        if tier not in ("core", "paid"):
            errors.append(f"{rel}: tier must be 'core' or 'paid', not {tier!r}")
        if tier == "paid" and name in free:
            errors.append(f"{rel}: '{name}' was released free, so it stays free (once free, always free)")
        if tier == "paid" and not f.get("paid_reason"):
            errors.append(f"{rel}: a paid feature needs paid_reason (running cost or convenience)")
    for pattern in CODE:
        for p in ROOT.rglob(pattern):
            if SKIP & set(p.relative_to(ROOT).parts):
                continue
            for i, line in enumerate(p.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
                if TRACKERS.search(line) and "check: allow" not in line:
                    errors.append(f"{p.relative_to(ROOT).as_posix()}:{i}: tracking/analytics is not allowed: {line.strip()[:80]}")
    for e in errors:
        print("PRODUCT", e)
    if errors:
        sys.exit(1)
    print("product ok")


if __name__ == "__main__":
    main()
