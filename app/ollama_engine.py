"""The local AI built into Kashimochi: Ollama's standalone build (no installer, no admin rights), downloaded once
into the models folder after setup, started in the background when translations need it and stopped when the app
closes. It listens on its own port (11435) and keeps its models apart, so an Ollama installed separately on this
computer isn't touched (and is used instead when there's no built-in one)."""
import json
import os
import subprocess
import sys
import tarfile
import threading
import time
import urllib.request
import zipfile

from appname import USER_AGENT
from infra import fs, net
from paths import MODELS, NO_WINDOW

DIR = MODELS / "ollama"
MODELS_DIR = DIR / "models"
PORT = 11435
URL = f"http://127.0.0.1:{PORT}"
RELEASE = "latest"  # the Ollama release installed; each file is checked against GitHub's SHA-256 for it (F45)
DOWNLOADS = {
    "win32": "https://github.com/ollama/ollama/releases/latest/download/ollama-windows-amd64.zip",
    "darwin": "https://github.com/ollama/ollama/releases/latest/download/ollama-darwin.tgz",
}


class EngineError(Exception):
    pass


def release_digest(name, repo="ollama/ollama", tag=RELEASE):
    """(sha256, size) GitHub publishes for a file of the release; EngineError when it gives no SHA-256."""
    api = f"https://api.github.com/repos/{repo}/releases/" + ("latest" if tag == "latest" else f"tags/{tag}")
    try:
        req = urllib.request.Request(api, headers={"User-Agent": USER_AGENT, "Accept": "application/vnd.github+json"})
        with urllib.request.urlopen(req, timeout=20) as r:
            rel = json.loads(r.read())
    except OSError as e:
        raise EngineError(f"Couldn't reach GitHub to check the local AI ({e}).")
    a = next((a for a in rel.get("assets") or [] if a.get("name") == name), None)
    d = ((a or {}).get("digest") or "").lower()
    if not d.startswith("sha256:"):
        raise EngineError("The local AI's download can't be checked right now, so it isn't installed.")
    return d[7:], a.get("size") or None


if os.environ.get("KASHIMOCHI_OLLAMA_DOWNLOAD"):  # tests: a stand-in engine
    DOWNLOADS[sys.platform] = os.environ["KASHIMOCHI_OLLAMA_DOWNLOAD"]


def supported():
    return sys.platform in DOWNLOADS


def binary():
    """The engine's program, wherever the download put it (the top of the folder, or a bin folder)."""
    name = "ollama.exe" if sys.platform == "win32" else "ollama"
    for p in (DIR / name, DIR / "bin" / name):
        if p.exists():
            return p
    found = [p for p in DIR.rglob(name) if MODELS_DIR not in p.parents and p.is_file()] if DIR.exists() else []
    return found[0] if found else DIR / name


def installed():
    return binary().exists()


def answering(url=URL, timeout=1.5):
    try:
        with urllib.request.urlopen(url + "/api/version", timeout=timeout) as r:
            return r.status == 200
    except Exception:
        return False


class Engine:
    def __init__(self):
        self.proc = None
        self.lock = threading.Lock()

    def install(self, progress=None):
        """Downloads and unpacks the engine (resuming a download cut short). progress(fraction, text, eta)."""
        if not supported():
            raise EngineError("The built-in local AI isn't available on this computer.")
        url = DOWNLOADS[sys.platform]
        DIR.mkdir(parents=True, exist_ok=True)
        part = DIR / ("engine" + (".zip" if url.endswith(".zip") else ".tgz"))
        t0 = time.time()

        def report(done, total):
            if progress and total:
                f, spent = done / total, time.time() - t0
                rate = done / spent if spent > 0 else 0
                progress(0.9 * f, f"Downloading the local AI: {done / 1e9:.2f} of {total / 1e9:.2f} GB",
                         (total - done) / rate if rate > 0 and spent > 3 else -1)
        try:  # checked against the SHA-256 GitHub publishes for the release's file (F45); resumes a cut-off download
            sha, size = release_digest(url.rsplit("/", 1)[1])
            net.download(url, part, sha256=sha, size=size, progress=report)
        except net.BadDownload as e:
            raise EngineError(f"The local AI's download isn't the published file ({e}). Try again later.")
        except OSError as e:
            raise EngineError(f"Couldn't download the local AI ({e}). It picks up where it stopped next time.")
        if progress:
            progress(0.92, "Unpacking the local AI…", -1)
        tmp = DIR / "unpack"
        fs.delete(tmp)
        try:
            if part.suffix == ".zip":
                with zipfile.ZipFile(part) as z:
                    z.extractall(tmp)
            else:
                with tarfile.open(part) as t:
                    try:
                        t.extractall(tmp, filter="data")
                    except TypeError:  # an older Python without filters
                        t.extractall(tmp)
        except Exception as e:
            fs.delete(part)
            fs.delete(tmp)
            raise EngineError(f"The download was damaged ({e}); try again.")
        for p in tmp.iterdir():  # into place, next to the models folder
            dest = DIR / p.name
            if dest.is_dir():
                fs.delete(dest)
            elif dest.exists():
                fs.delete(dest)
            fs.move(p, dest)
        fs.delete(tmp)
        fs.delete(part)
        if sys.platform != "win32":
            os.chmod(binary(), 0o755)
        if progress:
            progress(1.0, "The local AI is installed.", -1)

    def start(self, wait=25):
        """Running and answering (started if needed). Returns its address."""
        with self.lock:
            if answering():
                return URL
            if not installed():
                raise EngineError("The local AI isn't installed yet.")
            if self.proc is None or self.proc.poll() is not None:
                MODELS_DIR.mkdir(parents=True, exist_ok=True)
                env = {**os.environ, "OLLAMA_HOST": f"127.0.0.1:{PORT}", "OLLAMA_MODELS": str(MODELS_DIR),
                       "OLLAMA_NOPRUNE": "1"}
                log = open(DIR / "engine.log", "ab")
                self.proc = subprocess.Popen([str(binary()), "serve"], env=env, cwd=str(DIR), stdout=log, stderr=log,
                                             stdin=subprocess.DEVNULL, creationflags=NO_WINDOW)
            t0 = time.time()
            while time.time() - t0 < wait:
                if answering():
                    return URL
                if self.proc.poll() is not None:
                    raise EngineError("The local AI stopped as it started (see models/ollama/engine.log).")
                time.sleep(0.4)
            raise EngineError("The local AI is taking too long to start.")

    def stop(self):
        p, self.proc = self.proc, None
        if p and p.poll() is None:
            try:
                p.terminate()
                p.wait(timeout=5)
            except Exception:
                try:
                    p.kill()
                except Exception:
                    pass

    def remove(self):
        self.stop()
        fs.delete(DIR)
