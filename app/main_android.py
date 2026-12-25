"""The app on Android: started by the Android shell's foreground service (android/…/MainService.kt) through Chaquopy.

    port = main_android.start(token, folders_json, bridge)

1. The platform layer is given the shell's folders (plat/android.py configure) before anything reads paths.py.
2. The log goes to <data>/log.txt, as on a computer.
3. The same server as on a computer starts on 127.0.0.1 (a random port; the token is the shell's, made per launch);
   the WebView opens http://127.0.0.1:<port>/?t=<token>.
4. What a phone can't do at 2.0 answers "on a computer for now" (spec §7, decision D3), so no button is dead.

stop_pressed() is the notification's Stop button. Nothing here runs on a computer (tests/test_android.py starts it on
Linux with fake folders).
"""
import json
import os
import sys
import threading
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

_STATE = {}

# spec §7 "On a computer for now" (D3 as recommended): the calls a phone answers with one plain line. The window puts
# "Coming soon" above the ones planned for Android (COMING), "Currently unavailable" above the others (V, 24 Dec)
ON_A_COMPUTER = {
    "Decks with review progress and Anki on this device: on a computer for now. Plain .apkg export works here.":
        ("anki_status", "anki_sync", "anki_deck_fields", "anki_import", "import_preview", "import_commit"),
    "Local AI (Ollama) runs on a computer. On a phone: the built-in translator, or a DeepL or Microsoft key.":
        ("llm_install", "llm_pull"),
    "Recording and hearing yourself with the microphone: not on Android yet, on a computer for now.":
        ("mic_start", "mic_record_start", "mic_latency", "mic_sync", "mic_devices", "studio_export", "studio_tune",
         "redetect_melody", "import_take"),
    "Made on a computer, plays here: karaoke videos, clips and reading lyrics from a video are on a computer for now.":
        ("export_karaoke_video", "export_karaoke_pack", "make_clips", "pick_file", "iphone_prepare", "iphone_space",
         "read_video_text"),
    "Hosting a party or pairing a phone works from a computer. This phone can join a computer's party in its browser.":
        ("party_start", "phone_set", "phone_pair"),
    "Adding your own music files is on a computer for now. Add songs from a link here.":
        ("add_files", "add_folder", "folder_info", "pick_songs", "drop_add", "watch_add", "handoff_files"),
    "On a phone the speech model downloads by itself the first time a song needs it (Settings › Transcription picks "
    "which one).":
        ("download_model",),
    "Updates on a phone: download the new version from the release page; Android asks to install it.":
        ("install_gpu", "download_update", "install_update", "update_ytdlp"),
    "Opening a folder works on a computer. On the phone, Settings › About › Copy a report gives the log.":
        ("show_in_folder", "open_logs", "song_show_file"),
}
COMING = ("anki_status", "mic_start", "export_karaoke_video", "add_files")  # the first call of each planned line


def computer_only(api):
    """Each call in ON_A_COMPUTER answers its line (the window shows it as any other message). -> the names wrapped."""
    from infra.errors import UserError
    done = []
    for text, names in ON_A_COMPUTER.items():
        code = "SOON" if names[0] in COMING else "UNAVAILABLE"
        for name in names:
            if hasattr(api, name):
                def refuse(*a, _t=text, _c=code, **k):
                    raise UserError(_t, code=_c)
                setattr(api, name, refuse)
                done.append(name)
    return done


def _log(data):
    lf = data / "log.txt"
    try:
        if lf.exists() and lf.stat().st_size > 2_000_000:
            lf.replace(data / "log-previous.txt")
    except OSError:
        pass
    log = open(lf, "a", encoding="utf-8", buffering=1)
    sys.stdout = sys.stderr = log
    return log


def start(token, folders, bridge=None):
    """folders: JSON {data, media, models, cache, exports, native}. -> the port the server listens on."""
    f = json.loads(folders) if isinstance(folders, str) else dict(folders)
    from plat import android
    android.configure(bridge=bridge, **{k: v for k, v in f.items() if k in
                                         ("data", "media", "models", "cache", "exports", "native", "app")})
    data = Path(f["data"])
    data.mkdir(parents=True, exist_ok=True)
    tmp = data / "tmp"  # Android has no /tmp: Python's temporary files go here (same volume as the library)
    tmp.mkdir(exist_ok=True)
    os.environ["TMPDIR"] = str(tmp)
    import tempfile
    tempfile.tempdir = None
    log = _log(data)
    import platform
    from appname import NAME
    from version import VERSION
    print(f"\n===== {NAME} {VERSION} (Android) started {time.strftime('%Y-%m-%d %H:%M:%S')} =====", file=log)
    print(f"{platform.platform()} · Python {platform.python_version()} · folders {f}", file=log)
    import faulthandler
    faulthandler.enable(file=log, all_threads=False)
    # a thread's dictionary connections close with it; Python here warned about each, two lines at a time, until a
    # report held little else (V's Fold, 23 Dec)
    import warnings
    warnings.simplefilter("ignore", ResourceWarning)
    from plat import P, inproc
    inproc.install()  # steps' prints go to their jobs; the rest to the log
    try:
        _dicts(data, VERSION, log)
    except Exception:
        traceback.print_exc()
    import server
    srv, api, tok = server.start(port=0, token=token, hooks={"quit": quit_app, "open_url": open_link})
    _STATE.update(server=srv, api=api)
    print("on a computer for now:", ", ".join(computer_only(api)), file=log)
    _defaults(api, P)
    P.hooks.on_stop_pressed(lambda: stop_pressed())
    return int(srv.server_address[1])


DICT_ZIPS = ("dicts.zip", "dict-en.zip")  # APK assets (the workflow puts the computer's dictionaries there)


def _dicts(data, version, log):
    """The built-in dictionaries (ja, ko, zh, en), unpacked from the APK into <data>/dicts once per app version."""
    import zipfile
    try:
        from java import jclass
    except ImportError:  # (on a computer: the tests)
        return
    from infra import fs
    folder = data / "dicts"
    stamp = folder / ".from-apk"
    if stamp.exists() and stamp.read_text(encoding="utf-8").strip() == version:
        return
    ctx = jclass("com.chaquo.python.Python").getPlatform().getApplication()
    files = jclass("tech.skyl3t.songstudy.AppFiles")
    folder.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    for name in DICT_ZIPS:
        tmp = data / ("unpack-" + name)
        if files.copyAsset(ctx, name, str(tmp)) < 0:
            print(f"dictionaries: {name} isn't in this APK", file=log)
            continue
        with zipfile.ZipFile(tmp) as z:
            for m in z.infolist():
                base = os.path.basename(m.filename)
                if m.is_dir() or not base.endswith(".db"):
                    continue
                with z.open(m) as src, open(folder / (base + ".part"), "wb") as dst:
                    while True:
                        b = src.read(1 << 20)
                        if not b:
                            break
                        dst.write(b)
                fs.move(folder / (base + ".part"), folder / base)
        fs.delete(tmp)
    stamp.write_text(version, encoding="utf-8")
    print(f"dictionaries unpacked in {time.time() - t0:.1f} s: {sorted(p.name for p in folder.glob('*.db'))}", file=log)


def _defaults(api, P):
    """First start on this phone: the speech model by the phone's memory (infra/budget.py tiers)."""
    from infra import budget
    s = api.settings
    if not s.get("android_setup"):
        t = budget.tier(P.facts.device().ram_total)
        exports = P.paths.exports()
        s.update({"model": t["whisper"], "android_setup": True, **({"export_folder": str(exports)} if exports else {})})
        print(f"phone memory tier {t['name']}: speech model {t['whisper']}, separation {t['separation']}")
    if not s.get("android_mt"):  # (V, 23 Dec) the built-in translator came to phones: it takes the place of a service never set up
        import builtin_mt
        first = s.get("tr_default") or "deepl"
        if builtin_mt.supported():
            unused = first == "llm" or (first == "deepl" and not s.get("deepl_key")) or (first == "ms" and not s.get("ms_key"))
            s.update({"android_mt": True, **({"tr_default": "builtin"} if unused else {})})


def quit_app():
    """The window's "Close the app now" (a restored backup is put in place at the next
    start): the shell stops its service and ends the app; opening it again starts Python afresh."""
    from plat import android
    b = android._BRIDGE.get("it")
    if b is not None and hasattr(b, "quitApp"):
        b.quitApp()


def open_link(url):
    """A web page in the phone's browser (Python's webbrowser has no Android backend)."""
    from plat import android
    b = android._BRIDGE.get("it")
    if b is not None and hasattr(b, "openLink"):
        b.openLink(str(url))


def stop_pressed():
    """The notification's Stop button: every song being worked on now stops (the same as its Stop in the window)."""
    api = _STATE.get("api")
    if api is None:
        return
    try:
        _, running = api.jobs.snapshot()
        for song, _step, _res in running:
            threading.Thread(target=api.cancel, args=(song,), daemon=True).start()
    except Exception:
        traceback.print_exc()


def shared_link(text):
    """A link shared to the app (Android's Share menu): the first http(s) link in the text, or "" (spec §5: shared text
    is checked to be a link before use)."""
    import re
    m = re.search(r"https?://[^\s<>\"']+", str(text or ""))
    return m.group(0) if m else ""


def env_ok():
    """For the Dev page and the log: what this build has (ffmpeg, QuickJS, yt-dlp, sherpa)."""
    from plat import P
    out = {}
    for name in ("ffmpeg", "qjs"):
        try:
            out[name] = os.path.basename(P.tools.tool(name))
        except Exception as e:
            out[name] = f"missing: {e}"
    for mod in ("yt_dlp", "yt_dlp_ejs", "sherpa_onnx", "numpy", "janome", "fsrs", "genanki"):
        try:
            m = __import__(mod)
            out[mod] = str(getattr(m, "__version__", "ok"))
        except Exception as e:
            out[mod] = f"missing: {type(e).__name__}"
    return out
