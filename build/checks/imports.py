"""Every import of the app's own modules points to a file that exists (a file left out of git breaks the start-up)."""
import ast
import sys
from pathlib import Path

APP = Path(__file__).resolve().parents[2] / "app"
bad = []


def exists(base, parts):
    p = base.joinpath(*parts)
    return p.with_suffix(".py").exists() or (p / "__init__.py").exists()


for f in [*APP.rglob("*.py"), *APP.glob("*.pyw")]:
    for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
        if isinstance(n, ast.ImportFrom) and n.level:
            base = f.parent
            for _ in range(n.level - 1):
                base = base.parent
            parts = n.module.split(".") if n.module else []
            if parts and not exists(base, parts):
                bad.append(f"{f.relative_to(APP)}:{n.lineno} from {'.' * n.level}{n.module}")
        elif isinstance(n, ast.ImportFrom) and n.module and (APP / n.module.split(".")[0]).is_dir():
            if not exists(APP, n.module.split(".")):
                bad.append(f"{f.relative_to(APP)}:{n.lineno} from {n.module}")
if bad:
    sys.exit("imports of missing files:\n  " + "\n  ".join(bad))
print("imports ok")
