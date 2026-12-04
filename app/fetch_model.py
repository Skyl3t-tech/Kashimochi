"""Downloads a speech model during installation: python fetch_model.py turbo
Prints a progress line every few percent for the installer's log."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import transcribe  # noqa: E402


def main():
    name = sys.argv[1] if len(sys.argv) > 1 else "turbo"
    last = [-1]

    def report(frac, text, eta=-1):
        pct = int(frac / 0.3 * 100)
        if pct >= last[0] + 5 or pct >= 100:
            last[0] = pct
            print(f"{min(pct, 100)}%  {text}", flush=True)

    try:
        transcribe.model_path(name, report)
        print("The speech model is ready.", flush=True)
    except Exception as e:
        print(f"Couldn't download the speech model ({e}). It will download the first time you add a song.", flush=True)


if __name__ == "__main__":
    main()
