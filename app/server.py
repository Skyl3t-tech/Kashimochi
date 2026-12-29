"""The app's engine room: the Api (the features' methods and their shared state), start-up and the window's helpers.
The two web servers that serve it are in httpd.py.
"""
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
import traceback
from pathlib import Path

import features
import lang as languages
import ollama_engine as oe
from appname import HOMEPAGE, INSTALL_NAME, INSTALL_SLUG, PUBLISHER
from infra import fs, log, ops, proc
from infra.errors import UserError
from infra.events import Events
from infra.jobs import Jobs, LibraryRows
from infra.uploads import Uploads
from paths import DATA, DICTS, EXTRA_DICTS, INCOMING, NO_WINDOW, RESTORE, ROOT
from plat import P
from features.library import filetags
from store import Settings, Store
from version import VERSION

languages.EXTRA_DIR = EXTRA_DICTS


def mac_ui_lang():
    """The app language matching the Mac's first preferred language, English otherwise."""
    try:
        out = subprocess.run(["defaults", "read", "-g", "AppleLanguages"], capture_output=True, text=True, timeout=5).stdout
        first = re.findall(r'"?([A-Za-z]{2,3}(?:-[A-Za-z]{2,4})?(?:-[A-Za-z]{2})?)"?', out.replace("(", " "))[0]
    except Exception:
        return "en"
    if first.startswith("zh"):
        return "zh-Hant" if any(x in first for x in ("Hant", "TW", "HK", "MO")) else "zh-Hans"
    return first[:2] if first[:2] in ("fr", "ja", "ko", "es") else "en"


# kinds of words, for focused review sessions (parts of speech as the analyzers name them)


# Clean vocals: HT-Demucs v4 fine-tuned vocals model (Meta, MIT), ONNX export by StemSplit (fp16 weights)


class Api(*features.MIXINS):
    def __init__(self, window_hooks=None):
        DATA.mkdir(parents=True, exist_ok=True)
        self.store = Store(DATA / "library.db")
        self.settings = Settings(DATA / "settings.json")
        self.events = Events()
        self.hooks = window_hooks or {}
        self.uploads = Uploads(INCOMING)
        self.active = {}
        self.live = {}
        self.local_files, self.local_tokens = {}, {}
        self.stopped = set()
        self.vdl = {}  # songs whose video is being downloaded: progress, time left
        self.kara = {}  # songs whose karaoke version is being made: progress, time left
        self.key_q, self.key_worker, self.key_want, self.key_lock = {}, {}, {}, threading.Lock()  # karaoke keys being made
        self.closing = False
        self._meaning_busy = set()  # songs whose meaning the local AI is working out
        # operations a stop interrupted (infra/ops.py) are finished before the queues start again
        ops.register("library.delete_song", self._delete_song_op)
        ops.register("library.reset_song", self._reset_song_op)
        ops.register("decks.delete", self.delete_deck)
        ops.resume()
        if not self.settings.get("sync_reset"):  # 1.7.1: the karaoke sync is never set automatically anymore
            self.store.x("UPDATE songs SET sync = 0 WHERE sync IS NOT NULL AND sync != 0")
            self.settings.update({"sync_reset": True})
        self.engine = oe.Engine()  # the built-in local AI (Ollama), started when translations need it
        self._first_run()
        self._mt_new_user()  # new users translate with the built-in translator; others keep their service
        self._mt_resume()  # its download, if closing the app cut it off
        self._files_init()  # songs from your own files (features/files, F01–F03)
        # the job runner (infra/jobs.py, F09): downloads one after another ("net"), transcriptions and timing ("heavy";
        # how many run together is the "parallel" setting, 1 by default), one voice separation at a time ("sep")
        self.jobs = Jobs(LibraryRows(self.store), self.events, P, self.settings, on_change=self._announce_queue)
        self._register_jobs()
        # work cut off when the app last closed: the runner's own rows first (a step cut off twice fails instead of
        # starting a third time; a worker left running by a crash is ended), then songs left mid-way without a row
        self.jobs.resume(kill=proc.end_orphan if not P.procs.in_process else None, keep=self._resume_keep)
        self._requeue_midway()
        self.jobs.start()
        self.watch_start()  # watched folders, and songs left where they are whose file went away (F03)
        # karaoke versions that were being made (or waiting for their song) when the app closed
        def resume_karaoke():
            time.sleep(4)
            for r in self.store.q("SELECT id FROM songs WHERE auto_kara = 1 AND status = 'ready' ORDER BY created"):
                self._auto_karaoke(r["id"])
        threading.Thread(target=resume_karaoke, daemon=True).start()

    def _requeue_midway(self):
        """Songs left mid-way without a job of their own are queued again."""
        for s in self.store.q("SELECT id, audio FROM songs WHERE status IN ('working', 'queued') ORDER BY created"):
            if self.jobs.busy(s["id"]):
                continue
            if s["audio"]:
                self._queue_transcription(s["id"], None)
            else:
                self.store.save_song(s["id"], status="queued", step="Waiting to download...")
                self.jobs.submit(s["id"], "song")

    # ------------------------------------------------------------------ helpers
    def lang(self, code):
        if code not in languages.LANGUAGES:
            raise UserError("Pick the song's language first.")
        return languages.get(code, DICTS)


    # ------------------------------------------------------------------ batches, playlists, tags

    REANALYZE = ("lyrics", "timing", "words", "translation", "melody", "karaoke")


    # ------------------------------------------------------------------ studio: grid, sections, outro, lyric timing

    def shutdown(self):
        self.closing = True
        self.engine.stop()
        if getattr(self, "_eng", None):
            self._eng.close()  # the microphone's own process ends with the app
        # running steps end with their processes and go back to "queued": they carry on at the next start
        self.jobs.shutdown(wait=3.0)
        for p in list(self.active.values()):
            try:
                p.kill()  # with what it started (plat ProcHandle)
            except Exception:
                pass
        stop_all = getattr(P.procs, "stop_all", None)
        if stop_all:
            stop_all()  # any tool still running


    # ------------------------------------------------------------------ translations
    # choices: "subs" (the clip's own English subtitles), "deepl:EN-US|EN-GB|FR", "ms:en|fr", "llm:en|fr", "off"
    PROVIDERS = {"deepl": "DeepL", "ms": "Microsoft", "llm": "Local AI", "builtin": "Built-in"}


    # ------------------------------------------------------------------ first run, updates, problem reports
    def _first_run(self):
        """Choices made in the installer (app language, speech model) arrive in data/install.json."""
        f = DATA / "install.json"
        if f.exists():
            try:
                got = json.loads(f.read_text(encoding="utf-8"))
                self.settings.update({k: v for k, v in got.items() if k in ("ui_lang", "model") and v})
            except Exception:
                traceback.print_exc()
            fs.delete(f)
        if sys.platform == "darwin" and not self.settings.get("setup_done") and not self.settings.get("ui_lang_set"):
            self.settings.update({"ui_lang": mac_ui_lang(), "ui_lang_set": True})  # there's no installer to ask on a Mac
        def fill_parts():  # cards already in the new format: note contractions (날 = 나 + 를, 忘れちゃう = 忘れてしまう) once
            for n in self.store.q("SELECT id, lang, lemma, example FROM notes WHERE fmt >= 2 AND lang IN ('ko', 'ja', 'zh') AND form_parts IS NULL AND COALESCE(example, '') != ''"):
                try:
                    got = self.lang(n["lang"]).word_forms(n["example"]).get(n["lemma"])
                    self.store.x("UPDATE notes SET form_parts = ? WHERE id = ?", (got[3] if got else "", n["id"]))
                except Exception:
                    traceback.print_exc()
        threading.Thread(target=fill_parts, daemon=True).start()
        if not self.settings.get("ja_readings_v2"):  # Japanese readings were improved (私 → わたし…): redo them once
            def redo():
                for row in self.store.q("SELECT id FROM songs WHERE lang = 'ja' AND status = 'ready'"):
                    try:
                        self.analyze(row["id"])
                    except Exception:
                        traceback.print_exc()
                self.settings.update({"ja_readings_v2": True})
            threading.Thread(target=redo, daemon=True).start()
        if not self.settings.get("ko_words"):  # (V, 22 Dec) Korean songs a phone made before it could split Korean
            def split_korean():
                if getattr(self.lang("ko"), "kiwi", None) is None:
                    return
                for row in self.store.q("SELECT id FROM songs WHERE lang = 'ko' AND status = 'ready'"):
                    try:
                        if not any(seg.get("w") for l in self.store.lines(row["id"]) for seg in l["segs"]):
                            self.analyze(row["id"])
                    except Exception:
                        traceback.print_exc()
                self.settings.update({"ko_words": True})
            if self.store.one("SELECT 1 FROM songs WHERE lang = 'ko'"):
                threading.Thread(target=split_korean, daemon=True).start()
        if not self.settings.get("setup_done") and self.store.one("SELECT COUNT(*) n FROM songs")["n"]:
            self.settings.update({"setup_done": True})  # someone updating from an older version

    def window_fullscreen(self, on):
        f = self.hooks.get("fullscreen")
        if f:
            f(bool(on))
        return True

    # ------------------------------------------------------------------ misc

    def show_in_folder(self, path):
        """Shows a file the app made (in its data folder or the export folder) in the computer's file manager. Window
        only; any other path is refused (F39)."""
        path = Path(str(path or ""))
        roots = [DATA, Path(self.settings.get("export_folder") or Path.home() / "Downloads"), Path.home() / "Downloads"]
        try:
            real = path.resolve()
            ok = path.is_absolute() and real.exists() and any(r.resolve() == real or r.resolve() in real.parents for r in roots)
        except (OSError, ValueError):
            ok = False
        if not ok:
            raise UserError("That file isn't one the app made.")
        return self._reveal(path)

    @staticmethod
    def _reveal(path):
        """The computer's file manager, at this file (callers check the path first)."""
        if os.name == "nt":
            subprocess.Popen(["explorer.exe", "/select,", str(Path(path))])
        elif sys.platform == "darwin":
            subprocess.Popen(["open", "-R", str(Path(path))])
        else:
            subprocess.Popen(["xdg-open", str(Path(path).parent)])
        return True

    def open_url(self, url):
        ok = re.match(r"^(https?://|mailto:hello@tobiume\.app\?)", url or "")  # (a web page, or a problem report's email)
        if ok and self.hooks.get("open_url"):  # (Android: the shell opens the browser)
            self.hooks["open_url"](url)
        elif ok:
            import webbrowser
            webbrowser.open(url)
        return True

    def pick_folder(self):
        f = self.hooks.get("pick_folder")
        return f() if f else ""


# ====================================================================== HTTP: httpd.py (the window's and the phones' servers)
from httpd import ROUTES, Handler, LanHandler, LocalServer, lan_server  # noqa: E402

__all__ = ["Api", "ROUTES", "Handler", "LanHandler", "LocalServer", "lan_server", "start", "apply_restore", "fix_install"]


def apply_restore():
    """A backup chosen in Settings is put in place when the app starts, before the library opens. What was there
    is kept aside in data/before-restore-<date>, in case. -> what it did ({"ok", "aside"...}), None: nothing waits."""
    if not (RESTORE / "library.db").exists():
        return None
    from features.backup.api import VERIFIED, UserError, _library_ok
    try:  # only a backup restore_backup finished checking (not one cut off half-way), and never a newer one (R3)
        if not (RESTORE / VERIFIED).is_file():
            raise UserError("the backup's checks didn't finish")
        _library_ok(RESTORE / "library.db")
    except UserError as e:
        log.say("backup", f"the backup waiting to be restored was not used: {e}")
        fs.delete(RESTORE)
        return _restore_result({"ok": False, "error": str(e)})
    try:
        created = json.loads((RESTORE / "manifest.json").read_text(encoding="utf-8")).get("created")
    except (OSError, ValueError):
        created = None
    aside = DATA / f"before-restore-{time.strftime('%Y%m%d-%H%M%S')}"
    aside.mkdir(parents=True, exist_ok=True)
    for name in ("library.db", "library.db-wal", "library.db-shm", "settings.json"):
        if (DATA / name).exists():
            fs.move(DATA / name, aside / name)
    from features.backup.api import BackupApi, backup_folders
    where = backup_folders()
    for src in RESTORE.rglob("*"):
        rel = src.relative_to(RESTORE).as_posix()
        if src.is_file() and rel != "manifest.json" and BackupApi._restore_target(rel):  # only what a backup holds (F35)
            folder, _, name = rel.partition("/")
            dst = where[folder] / name if name else DATA / rel  # (on a phone the songs' sound is outside the data folder)
            dst.parent.mkdir(parents=True, exist_ok=True)
            fs.move(src, dst)
    fs.delete(RESTORE)
    _keep_own_settings(aside / "settings.json", DATA / "settings.json")
    log.say("backup", "restored a backup; the previous library is in", aside)
    return _restore_result({"ok": True, "created": created, "aside": aside.name})


def put_in_place(api):
    """(V, 22 Dec: "without having to close and reopen the app") The computer's songs a phone just got take the place
    of its library while the app runs; its settings stay as they are. -> True when it's done, False while a song is
    being worked on (its work would be lost: asked again a little later). Raises when it can't be done: the library
    that was there is back."""
    if api.kara or api.vdl or api.active:
        return False
    had = {p.name for p in DATA.glob("before-restore-*")}

    def change(undo=False):
        if not undo:
            if (DATA / "settings.json").is_file():  # (as they are now, not as they were when the songs came)
                shutil.copyfile(DATA / "settings.json", RESTORE / "settings.json")
            r = apply_restore()
            fs.delete(DATA / RESTORE_RESULT)  # (that note is for a start)
            if not r or not r["ok"]:
                raise RuntimeError((r or {}).get("error") or "nothing is waiting")
            return
        for aside in DATA.glob("before-restore-*"):
            if aside.name not in had and (aside / "library.db").exists():
                for name in ("library.db-wal", "library.db-shm"):
                    fs.delete(DATA / name)
                for f in list(aside.iterdir()):
                    fs.move(f, DATA / f.name)
                fs.delete(aside)

    with api.jobs.nothing_new() as idle:
        if not idle:
            return False
        try:
            api.store.swap(change)
        except TimeoutError:
            return False
        finally:
            api.settings.update({})  # (settings.json written again: a change made meanwhile isn't lost)
    api.jobs.rows = LibraryRows(api.store)
    api.live.clear()
    for cache in ("_gaps_cache", "_align_cache", "_mel_cache"):  # kept by song
        api.__dict__.pop(cache, None)
    api._requeue_midway()
    api.events.emit("songs")
    api.events.emit("decks")
    return True


RESTORE_RESULT = "restore-result.json"


def _restore_result(r):
    """(V, 22 Dec) what the restore at this start did, told in the window once it opens (BackupApi.restore_result)."""
    try:
        fs.atomic_write(DATA / RESTORE_RESULT, json.dumps({**r, "when": time.time()}))
    except OSError:
        log.error("backup", "restore result")
    return r


def _keep_own_settings(before, restored):
    """After a restore, this computer's own settings (its paired phones, folders, services, microphone: the settings
    feature's phone_no_write list) stay as they were, not the backup's (review, 20 Dec: a forgotten phone came back
    paired with the backup)."""
    if not restored.is_file():
        return
    from features.settings import FEATURE
    try:
        old = json.loads(before.read_text(encoding="utf-8")) if before.is_file() else {}
        new = json.loads(restored.read_text(encoding="utf-8"))
        if not isinstance(old, dict) or not isinstance(new, dict):
            return
    except (OSError, ValueError):
        return
    for k in FEATURE["phone_no_write"]:
        if k in old:
            new[k] = old[k]
        else:
            new.pop(k, None)
    fs.atomic_write(restored, json.dumps(new, ensure_ascii=False, indent=1))


UNINSTALL_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall"


def fix_install():
    """Windows: this install's uninstall entry and shortcuts follow its folder. After the folder was moved or renamed,
    they're pointed at where it is now; shortcuts the person deleted stay deleted. Only 2.0's own entry
    (appname.INSTALL_SLUG) and shortcut (INSTALL_NAME) are touched: a 1.x install beside it keeps its own."""
    if sys.platform != "win32":
        return
    exe = ROOT / f"{INSTALL_SLUG}.exe"
    if not exe.exists():
        return  # not an installed 2.0 copy (from the source code, or a 1.x-style folder)
    import winreg
    try:
        k = winreg.CreateKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY + "\\" + INSTALL_SLUG)
        try:
            where = winreg.QueryValueEx(k, "InstallLocation")[0]
        except OSError:
            where = ""
        if os.path.normcase(where.rstrip("\\")) != os.path.normcase(str(ROOT)):
            for name, value in (("DisplayName", INSTALL_NAME), ("DisplayVersion", VERSION), ("Publisher", PUBLISHER),
                                ("URLInfoAbout", HOMEPAGE), ("DisplayIcon", str(ROOT / "icon.ico")),
                                ("InstallLocation", str(ROOT)), ("UninstallString", f'"{ROOT / "Uninstall.exe"}"')):
                winreg.SetValueEx(k, name, 0, winreg.REG_SZ, value)
            for name in ("NoModify", "NoRepair"):
                winreg.SetValueEx(k, name, 0, winreg.REG_DWORD, 1)
            log.say("install", "uninstall entry now points at", ROOT)
        winreg.CloseKey(k)
    except Exception:
        traceback.print_exc()
    # the shortcut (Desktop and Start menu, wherever Windows keeps them), when it points somewhere else
    ps = r"""
$root = $env:K_ROOT; $exe = $env:K_EXE; $name = $env:K_NAME; $sh = New-Object -ComObject WScript.Shell
foreach ($dir in @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs'))) {
  $lnk = Join-Path $dir "$name.lnk"
  if (-not (Test-Path $lnk)) { continue }
  if ($sh.CreateShortcut($lnk).TargetPath -eq $exe) { continue }
  $l = $sh.CreateShortcut($lnk); $l.TargetPath = $exe; $l.WorkingDirectory = $root; $l.IconLocation = "$root\icon.ico,0"; $l.Save()
  Write-Output "shortcut: $lnk"
}
"""
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps], capture_output=True,
                           text=True, timeout=60, creationflags=NO_WINDOW, stdin=subprocess.DEVNULL,
                           env={**os.environ, "K_ROOT": str(ROOT), "K_EXE": str(exe), "K_NAME": INSTALL_NAME})
        if r.stdout.strip():
            log.say("install", r.stdout.strip())
    except Exception:
        traceback.print_exc()


def window_server(port=0):
    """The window's server. Without a port: the one of last time when it's free, because the window's own memory (Studio's
    choices, practice results, the tutorial's place…) belongs to its address; else any free one."""
    kept = DATA / "window-port.txt"
    if port:
        return LocalServer(("127.0.0.1", port), Handler)
    try:
        last = int(kept.read_text(encoding="ascii"))
        last = last if 1024 < last < 65536 else 0
    except (OSError, ValueError):  # the first start
        last = 0
    if last:
        try:
            return LocalServer(("127.0.0.1", last), Handler)
        except OSError:  # something else uses it now, often this app's last copy closing: next time again
            pass
    server = LocalServer(("127.0.0.1", 0), Handler)
    if not last:
        try:
            kept.write_text(str(server.server_address[1]), encoding="ascii")
        except OSError:
            pass
    return server


def start(port=0, hooks=None, token=None):
    try:  # a checked copy of a 1.10 library waiting to be put in place (libmove.py; the window's start does it first)
        import libmove
        from paths import MODELS
        libmove.apply_pending(DATA, MODELS)
    except Exception:
        log.error("library", "the copied 1.10 library couldn't be put in place")
    DATA.mkdir(parents=True, exist_ok=True)
    fs.init(DATA)  # deletes what couldn't be deleted last time (files still in use)
    ops.init(DATA)
    try:  # results a stop left half-written, and uploads whose tokens died with the last run (F08, F43)
        import video as vid
        from paths import AUDIO, CLIPS, COVERS, KARAOKE_DIR, TAKES_DIR, VOCALS_DIR
        n = fs.sweep([DATA, AUDIO, CLIPS, COVERS, KARAOKE_DIR, TAKES_DIR, VOCALS_DIR, vid.VIDEOS, INCOMING])
        if n:
            log.say("files", f"removed {n} half-written or unused files")
    except Exception:
        log.error("files", "sweep failed")
    try:
        apply_restore()
    except Exception:
        traceback.print_exc()
    threading.Thread(target=fix_install, daemon=True).start()
    # sqlite lets the other threads run at every row it reads, and each time waits this long for its turn when another one
    # is busy: 5 ms by default, seconds for a few hundred rows (V, 29 Dec: 25 s to open a song)
    sys.setswitchinterval(0.0005)
    api = Api(hooks)
    api.uploads.sweep()
    Handler.api = api
    Handler.token = token or secrets.token_urlsafe(16)
    server = window_server(port)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    threading.Thread(target=api._cleanup_voice_tries, daemon=True).start()
    api.store.guard_orphans()  # (a deleted song's late parts dropped by the library itself)
    threading.Thread(target=api._repair_missing, daemon=True).start()
    threading.Thread(target=lambda: filetags.write_all_once(P, api.store, api.settings), daemon=True, name="filetags").start()
    threading.Thread(target=api.dict_check, kwargs={"full": False}, daemon=True).start()  # 1.10's dictionaries listed (F36)
    if api.settings.get("phone_on"):  # Settings › Your phone was left on
        threading.Thread(target=api.phone_status, daemon=True).start()
    t = threading.Timer(20, api.meanings_get)  # meaning dictionaries missing for the language learnt from
    t.daemon = True
    t.start()
    return server, api, Handler.token


if __name__ == "__main__":  # development: python server.py [port]
    srv, api, tok = start(int(sys.argv[1]) if len(sys.argv) > 1 else 8790, token="dev")
    print(f"http://127.0.0.1:{srv.server_address[1]}/?t={tok}", flush=True)
    while True:
        time.sleep(3600)
