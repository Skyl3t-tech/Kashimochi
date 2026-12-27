"""Models and updates: the graphics card add-on, the voice and transcription models, lyrics fonts, yt-dlp, and updating the app. The window's API methods (/api/<name>), mixed into server.Api."""
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

import appname
from appname import NAME_NATIVE, USER_AGENT
import updatefeed
import media
from infra import fs, log, net
from infra.errors import UserError
from lyric_fonts import LYRIC_FONTS
from paths import BUILD_FLAVOUR, DATA, FONTS_DIR, GPU_LIBS, MODELS, NO_WINDOW, ROOT, VOCAL_MODEL, env, python
from version import VERSION

from .downloads import MAC_UPDATE_SCRIPT, ORT_GPU, update_file_names, VOCAL_MODEL_SHA256, VOCAL_MODEL_SIZE, VOCAL_MODEL_URL


# lyrics fonts the build put inside the app: app/lyric-fonts/<key>.ttf
SHIPPED_FONTS = Path(__file__).resolve().parents[2] / "lyric-fonts"

class ModelsApi:
    def gpu_status(self):
        ready = any(GPU_LIBS.glob("nvidia/cublas/bin/*.dll")) and any(GPU_LIBS.glob("nvidia/cudnn/bin/*.dll"))
        vocals = ready and (GPU_LIBS / "ort" / "onnxruntime").exists() and any(GPU_LIBS.glob("nvidia/cufft/bin/*.dll"))
        nvidia = os.name == "nt" and (bool(shutil.which("nvidia-smi")) or Path(r"C:\Windows\System32\nvidia-smi.exe").exists())
        return {"nvidia": nvidia, "ready": ready, "vocals_gpu": vocals, "busy": getattr(self, "_gpu_busy", False)}

    def install_gpu(self):
        if getattr(self, "_gpu_busy", False):
            return True
        self._gpu_busy = True
        threading.Thread(target=self._job_gpu, daemon=True).start()
        return True

    def _job_gpu(self):
        try:
            GPU_LIBS.mkdir(parents=True, exist_ok=True)
            self.events.emit("gpu", step="Downloading graphics card support (about 1 GB)...")
            # wheels only: nothing is built or run while installing (F45); pip checks each file against PyPI's hash
            pip = [python(), "-m", "pip", "install", "--no-input", "--disable-pip-version-check", "--only-binary=:all:"]
            # transcription (CTranslate2): cuBLAS and cuDNN; clean vocals (onnxruntime, CUDA 12 build) adds the
            # CUDA runtime and cuFFT, and its own onnxruntime kept apart from the app's
            for args in (pip + ["--target", str(GPU_LIBS), "--upgrade", "nvidia-cublas-cu12", "nvidia-cudnn-cu12==9.*",
                                "nvidia-cuda-runtime-cu12", "nvidia-cufft-cu12"],
                         pip + ["--target", str(GPU_LIBS / "ort"), "--upgrade", "--no-deps", ORT_GPU]):
                p = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                                     errors="replace", env=env(), creationflags=NO_WINDOW)
                tail = []
                for line in p.stdout:
                    line = line.strip()
                    if line:
                        tail.append(line)
                        if line.startswith(("Collecting", "Downloading", "Installing")):
                            self.events.emit("gpu", step=line[:120])
                if p.wait() != 0:
                    raise RuntimeError(tail[-1] if tail else "pip failed")
            self.events.emit("gpu", step="Graphics card support is ready.", done=True)
        except Exception as e:
            self.events.emit("gpu", step=f"Couldn't set up the graphics card: {e}", error=True)
        finally:
            self._gpu_busy = False

    def vocals_status(self):
        g = self.gpu_status()
        return {"have": VOCAL_MODEL.exists(), "busy": bool(getattr(self, "_vocals_busy", False)), "on": bool(self.settings.get("clean_vocals")),
                "size": VOCAL_MODEL_SIZE, "gpu": g["vocals_gpu"], "nvidia": g["nvidia"]}

    def download_vocal_model(self):
        if VOCAL_MODEL.exists() or getattr(self, "_vocals_busy", False):
            return True
        self._vocals_busy = True

        def work():
            t0 = time.time()

            def report(got, total):
                total = total or VOCAL_MODEL_SIZE
                el = time.time() - t0
                self.events.emit("vocals", progress=got / total, eta=el / got * (total - got) if got else -1,
                                 step=f"Downloading the vocals model: {got >> 20} of {total >> 20} MB")
            try:  # resumed if cut off, kept only with the right SHA-256 (F45)
                net.download(VOCAL_MODEL_URL, VOCAL_MODEL, sha256=VOCAL_MODEL_SHA256, progress=report)
                self.events.emit("vocals", done=True, step="The vocals model is ready.")
                for r in self.store.q("SELECT id FROM songs WHERE auto_kara = 1 AND status = 'ready'"):
                    self._auto_karaoke(r["id"])  # songs added from Karaoke that were waiting for the model
            except Exception as e:
                self.events.emit("vocals", error=True, step=f"Couldn't download the vocals model: {e}")
            finally:
                self._vocals_busy = False
        threading.Thread(target=work, daemon=True).start()
        return True

    def model_status(self):
        have = {m["id"] for m in self.models_on_disk()}
        return {"have": sorted(have), "busy": getattr(self, "_model_busy", None), "chosen": self.settings.get("model")}

    def download_model(self, name):
        import transcribe
        if name not in transcribe.REPOS:
            raise UserError("Unknown speech model.")
        if getattr(self, "_model_busy", None):
            return True
        self._model_busy = name

        def work():
            try:
                transcribe.model_path(name, lambda f, text, eta=-1: self.events.emit(
                    "model", name=name, progress=min(1.0, f / 0.3), step=text, eta=eta))
                self.events.emit("model", name=name, done=True, step="The speech model is ready.")
            except Exception as e:
                self.events.emit("model", name=name, error=True, step=f"Couldn't download the speech model: {e}")
            finally:
                self._model_busy = None
        threading.Thread(target=work, daemon=True).start()
        return True

    def check_update(self):
        """The newest release, compared with this version, with the file for this computer. First the update feed
        (update.json of the latest release, appname.FEED_URL: every release from 2.0 on has one); without one (a 1.x
        release is the latest), GitHub's release list as 1.x does."""
        if not appname.REPO:
            return {"newer": False, "latest": VERSION, "url": ""}
        key = updatefeed.platform_key(sys.platform, BUILD_FLAVOUR)
        try:
            feed = updatefeed.parse(net.fetch_json(appname.FEED_URL, timeout=15))
        except ValueError as e:  # there, but not one the app can trust: say so in the log, and ask GitHub instead
            log.say("update", "the update feed was refused:", e)
            feed = None
        except Exception:  # no feed in the latest release (1.x), or no network: the release list says which
            feed = None
        if feed:
            f = updatefeed.pick(feed, key) if key else None
            return {"newer": updatefeed.newer(feed["version"], VERSION), "latest": feed["version"], "current": VERSION,
                    "url": feed["notes_url"] or appname.HOMEPAGE + "/releases", "notes": feed["notes"], "via": "feed",
                    "file": f and {"name": f["name"], "url": f["url"], "size": f["size"], "sha256": f["sha256"]},
                    "can_install": bool(f) and self._can_self_update()}
        try:
            rel = net.fetch_json(appname.RELEASES_API, timeout=15, headers={"Accept": "application/vnd.github+json"})
        except Exception as e:
            raise UserError(f"Couldn't check for updates ({e}).")
        latest = (rel.get("tag_name") or "").lstrip("vV")
        want = update_file_names(latest, key)
        assets = {a.get("name"): a for a in rel.get("assets") or []}
        if "update.json" not in assets:  # a release of the old 1.x app: its number is higher, but it isn't newer
            return {"newer": False, "latest": VERSION, "current": VERSION, "via": "releases", "file": None, "can_install": False,
                    "notes": "", "url": appname.HOMEPAGE + "/releases"}
        asset = next((assets[n] for n in want if n in assets), None)
        sha = self._update_sha(rel, asset) if asset else None
        return {"newer": updatefeed.newer(latest, VERSION), "latest": latest or VERSION, "current": VERSION, "via": "releases",
                "url": rel.get("html_url") or appname.HOMEPAGE + "/releases", "notes": (rel.get("body") or "")[:4000],
                "file": asset and {"name": asset["name"], "url": asset["browser_download_url"], "size": asset.get("size") or 0, "sha256": sha},
                "can_install": bool(asset) and bool(sha) and self._can_self_update()}

    @staticmethod
    def _update_sha(rel, asset):
        """The SHA-256 the release publishes for this file (F34): GitHub's own digest of the asset, else a line of the
        release's SHA256SUMS or update.json. None when the release gives none (then it isn't installed from the app)."""
        d = (asset.get("digest") or "").lower()
        if d.startswith("sha256:") and re.fullmatch(r"[0-9a-f]{64}", d[7:]):
            return d[7:]
        for a in rel.get("assets") or []:
            if a.get("name") not in ("SHA256SUMS", "update.json"):
                continue
            try:
                req = urllib.request.Request(a["browser_download_url"], headers={"User-Agent": USER_AGENT})
                with urllib.request.urlopen(req, timeout=20) as r:
                    text = r.read(1 << 20).decode("utf-8", "replace")
            except Exception:
                continue
            if a["name"] == "update.json":
                try:
                    v = (json.loads(text).get("files") or {}).get(asset["name"])
                    v = v.get("sha256") if isinstance(v, dict) else v
                    if isinstance(v, str) and re.fullmatch(r"[0-9a-fA-F]{64}", v):
                        return v.lower()
                except (ValueError, AttributeError):
                    pass
            for line in text.splitlines():
                m = re.fullmatch(r"([0-9a-fA-F]{64})\s+\*?(.+)", line.strip())
                if m and m.group(2).strip() == asset["name"]:
                    return m.group(1).lower()
        return None

    def _can_self_update(self):
        if os.name == "nt":  # an installed copy (not from the source code)
            return any((ROOT / f"{n}.exe").exists() for n in (appname.INSTALL_SLUG, *appname.OLD_NAMES))
        if sys.platform == "darwin":
            return ROOT.parent.parent.suffix == ".app"
        return False

    def download_update(self):
        """Downloads the new version's installer (Windows) or disk image (Mac) in the background."""
        info = self.check_update()
        if not info["newer"] or not info["file"]:
            raise UserError("There's no update to download.")
        if not info["file"].get("sha256"):
            raise UserError("This update can't be checked, so it isn't installed from the app. Download it from the release page.")
        if getattr(self, "_upd_busy", False):
            return True
        self._upd_busy = True
        f = info["file"]
        folder = DATA / "updates"

        def work():
            try:
                fs.delete(folder)
                t0 = time.time()

                def report(got, total):
                    speed = got / max(0.1, time.time() - t0)
                    self.events.emit("upd", progress=got / total if total else 0, eta=(total - got) / speed if total and speed else -1,
                                     step=f"Downloading {NAME_NATIVE} {info['latest']}… {got / 1e6:.0f} of {total / 1e6:.0f} MB")
                self._fetch_update(f["url"], folder / f["name"], f.get("sha256"), f.get("size"), report)
                self.events.emit("upd", progress=1, done=True, step="Downloaded. Ready to install.")
            except Exception as e:
                self.events.emit("upd", error=True, step=f"Couldn't download the update: {e}")
            finally:
                self._upd_busy = False
        threading.Thread(target=work, daemon=True).start()
        return True

    def _fetch_update(self, url, dest, sha256, size=None, report=None):
        """The update's file, kept only when its SHA-256 is the release's (F34); -> its path."""
        if not sha256:
            raise UserError("This update can't be checked, so it isn't installed from the app.")
        try:
            path = net.download(url, dest, sha256=sha256, size=size or None, progress=report)
        except net.BadDownload as e:
            raise UserError(f"The downloaded update isn't the published file ({e}). Nothing was installed.")
        self._upd_file, self._upd_sha = path, sha256
        return path

    def install_update(self):
        """Closes the app, installs the downloaded version and opens it again: only a file whose SHA-256 is the one
        the release published, checked again right before it runs."""
        path = getattr(self, "_upd_file", None)
        if not path or not Path(path).exists():
            raise UserError("Download the update first.")
        if not getattr(self, "_upd_sha", None) or net.sha256_of(path) != self._upd_sha:
            fs.delete(Path(path))
            raise UserError("The downloaded update changed since it was checked. Download it again.")
        if os.name == "nt":
            # the installer replaces the program (your songs, decks and models stay), then opens the app again
            subprocess.Popen([str(path), "/S", "/UPDATE", f"/D={ROOT}"], close_fds=True,  # /D: update the copy that's running, wherever it is
                             creationflags=getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))
        elif sys.platform == "darwin":
            app = ROOT.parent.parent
            script = Path(path).with_name("install.sh")
            script.write_text(MAC_UPDATE_SCRIPT, encoding="utf-8")
            subprocess.Popen(["/bin/bash", str(script), str(os.getpid()), str(app), str(path)], start_new_session=True, close_fds=True)
        else:
            raise UserError("Install the update from the download page.")
        quit_app = self.hooks.get("quit")
        if quit_app:
            threading.Timer(1.0, quit_app).start()
        return True

    def ytdlp_version(self, wait=30):
        """The downloader's version, remembered until its file changes: on a Mac it can take many seconds to answer.
        wait: how long to wait for it; "" when it hasn't answered by then (it's remembered once it does)."""
        path = media.tool("yt-dlp")
        try:
            st = os.stat(path)
            key = (path, st.st_mtime_ns, st.st_size)
        except OSError:  # (from the system's PATH, or a phone's Python package)
            key = (path, 0, 0)
        kept = getattr(self, "_ytdlp_seen", None)
        if kept and kept[0] == key:
            return {"version": kept[1]}

        def ask():
            try:
                code, out, _ = media.run([path, "--version"], timeout=60)
                if code == 0 and out.strip():
                    self._ytdlp_seen = (key, out.strip())
            except Exception as e:
                log.say("models", f"the downloader didn't say its version: {type(e).__name__}")
        t = getattr(self, "_ytdlp_asking", None)
        if not (t and t.is_alive()):
            t = self._ytdlp_asking = threading.Thread(target=ask, daemon=True)
            t.start()
        t.join(wait)
        kept = getattr(self, "_ytdlp_seen", None)
        return {"version": kept[1] if kept and kept[0] == key else ""}

    def font_ensure(self, key):
        """A lyrics font ready to use: downloaded once from Google Fonts' repository (OFL) into the fonts folder.
        -> {"url": "/media/fonts/<key>.ttf"} (None for the computer's own fonts)."""
        f = next((x for fl in LYRIC_FONTS.values() for x in fl if x["key"] == key), None)
        if not f:
            raise UserError("That font isn't in the list.")
        if not f.get("file"):
            return {"url": None}
        dest = FONTS_DIR / f"{key}.ttf"
        shipped = SHIPPED_FONTS / f"{key}.ttf"  # the Latin ones are inside the app (V, 22 Dec; build/fetch_shipped.py)
        if not dest.exists() and shipped.is_file():
            FONTS_DIR.mkdir(parents=True, exist_ok=True)
            part = fs.partial(dest)
            shutil.copyfile(shipped, part)
            fs.finish(part, dest)
        if not dest.exists():
            FONTS_DIR.mkdir(parents=True, exist_ok=True)
            try:  # resumed and retried (Google's font repository publishes no checksums)
                net.download("https://raw.githubusercontent.com/google/fonts/main/" + f["file"], dest)
            except Exception as e:
                raise UserError(f"Couldn't download the font ({e}).")
        return {"url": f"/media/fonts/{key}.ttf"}

    def ytdlp_check(self):
        """The downloader's version and the newest one on GitHub (latest: "" when GitHub can't be reached)."""
        have = self.ytdlp_version()["version"]
        latest = ""
        try:
            latest = (net.fetch_json("https://api.github.com/repos/yt-dlp/yt-dlp/releases/latest", timeout=10,
                                     headers={"Accept": "application/vnd.github+json"}).get("tag_name") or "").strip()
        except Exception:
            pass
        norm = lambda v: tuple(int(x) for x in re.findall(r"\d+", v or ""))  # noqa: E731
        return {"version": have, "latest": latest, "newer": bool(have and latest and norm(latest) > norm(have))}

    def update_ytdlp(self):
        """Sites change often, and the downloader gets fixes for them every few weeks."""
        try:
            code, out, err = media.run([media.tool("yt-dlp"), "-U"], timeout=300)
        except subprocess.TimeoutExpired:
            raise UserError("The update took too long. Try again later.")
        text = (out + "\n" + err).strip().splitlines()
        if code != 0:
            raise UserError("Couldn't update the downloader: " + (text[-1] if text else "unknown error"))
        return {"message": text[-1] if text else "Up to date.", **self.ytdlp_version()}

    def models_on_disk(self):
        out = []
        for d in MODELS.glob("*"):
            if (d / "model.bin").exists() or (d / ".complete").exists():  # (the second: a phone's, whisper-<name>)
                out.append({"id": d.name.removeprefix("whisper-"), "size": sum(f.stat().st_size for f in d.rglob("*") if f.is_file())})
        return out
