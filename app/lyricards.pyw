"""The app (its name: appname.py): learn Korean, Japanese and Chinese from the songs you love.
Opens the window (WebView2 on Windows, WebKit on a Mac) on the local engine in server.py.

Window.listen_drops: Provenance: tobi-engine 0.72.0, tobi_engine/launcher.py lines 257–283, written by V; published under this repo's GPL-3.0 on 2026-12-19 (F04 "publish")
(adapted: the dropped files are added through api.handoff_files)."""
import os
import sys
import threading
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
os.chdir(HERE)

import webview  # noqa: E402

from appname import INSTALL_SLUG, NAME, NAME_NATIVE  # noqa: E402


def wait_for_previous(log):
    """Started by start_again: wait (up to 20 s) for the copy that started this one to end."""
    pid = os.environ.pop("KM_START_AFTER", "")
    if not pid.isdigit():
        return
    import time
    end = time.time() + 20
    while time.time() < end:
        try:
            if os.name == "nt":
                import ctypes
                k = ctypes.WinDLL("kernel32")
                k.OpenProcess.restype = ctypes.c_void_p
                h = k.OpenProcess(0x00100000, False, int(pid))  # SYNCHRONIZE
                if not h:
                    return
                k.WaitForSingleObject(ctypes.c_void_p(h), int((end - time.time()) * 1000))
                k.CloseHandle(ctypes.c_void_p(h))
                return
            os.kill(int(pid), 0)
        except OSError:
            return
        time.sleep(0.2)
    print("the previous copy didn't end in time", file=log)


def bring_home():
    """0.5.1's folder gets its present name, before any module asks where the library is. -> a line for the log."""
    from plat.desktop import DesktopPaths, old_home_folder
    folders = old_home_folder()
    if not folders or DesktopPaths().layout != "2.0":  # (a Mac; folders named by the environment, the [dev] copy)
        return ""
    import homemove
    try:
        if folders[0].exists():
            wait_for_previous(None)
        return homemove.carry_over(*folders)
    except Exception:
        return "the library's folder: " + traceback.format_exc()


MOVED_HOME = bring_home() if __name__ == "__main__" else ""
import handoff  # noqa: E402
import server  # noqa: E402
from paths import DATA, MODELS, ROOT, TOOLS, USER_TOOLS  # noqa: E402
from migrations import LibraryTooNew, MigrationFailed  # noqa: E402

EXTRACT_JS = r"""
(function(rx){
  const re = new RegExp(rx, 'g');
  const count = s => (s.match(re) || []).length;
  const g = document.querySelectorAll('[data-lyrics-container]');
  if (g.length) return Array.from(g).map(e => e.innerText).join('\n');
  let best = null, bestN = 0;
  document.querySelectorAll('body *').forEach(e => {
    if (['SCRIPT','STYLE','NAV','FOOTER','HEADER','FORM','BUTTON'].includes(e.tagName)) return;
    const n = count(e.innerText || '');
    if (n > bestN) { bestN = n; best = e; }
  });
  if (!best) return '';
  // deepest element still holding 75% of it
  let cur = best, moved = true;
  while (moved) {
    moved = false;
    for (const k of cur.children) {
      if (count(k.innerText || '') >= 0.75 * bestN) { cur = k; moved = true; break; }
    }
  }
  return cur.innerText;
})(%s)
"""


class Window:
    def __init__(self):
        self.main = None

    def render_page(self, url, pattern):
        """Opens a lyrics page in a hidden browser window (for sites that build the page with
        scripts or turn away simple downloads) and reads the lyrics block."""
        import json
        done = threading.Event()
        result = {"text": ""}
        w = webview.create_window("lyrics", url, hidden=True)

        def loaded():
            try:
                import time
                time.sleep(1.5)
                result["text"] = w.evaluate_js(EXTRACT_JS % json.dumps(pattern)) or ""
            except Exception:
                traceback.print_exc()
            finally:
                done.set()

        w.events.loaded += loaded
        done.wait(40)
        try:
            w.destroy()
        except Exception:
            pass
        return result["text"]

    def render_html(self, url):
        """The page's HTML as a browser sees it (for sites that turn away simple downloads)."""
        done = threading.Event()
        result = {"html": ""}
        w = webview.create_window("page", url, hidden=True)

        def loaded():
            try:
                import time
                time.sleep(2)
                result["html"] = w.evaluate_js("document.documentElement.outerHTML") or ""
            except Exception:
                traceback.print_exc()
            finally:
                done.set()

        w.events.loaded += loaded
        done.wait(40)
        try:
            w.destroy()
        except Exception:
            pass
        return result["html"]

    def pick_file(self):
        kind = getattr(getattr(webview, "FileDialog", None), "OPEN", None) or webview.OPEN_DIALOG
        r = self.main.create_file_dialog(kind, file_types=("Videos (*.mp4;*.mkv;*.webm;*.mov;*.m4v;*.avi;*.ts;*.wmv)",
                                                           "All files (*.*)"))
        return r[0] if r else ""

    def restart(self):
        """Closes the app and opens it again (V, 22 Dec: a chosen backup is put in place at the start)."""
        self._restart = True
        self.quit()

    def quit(self):
        """Closes the app (used to install an update)."""
        for w in list(webview.windows):
            try:
                w.destroy()
            except Exception:
                pass

    def fullscreen(self, on):
        """The window fills the screen while a video is in full screen."""
        if on != getattr(self, "_full", False):
            self._full = on
            self.main.toggle_fullscreen()

    def pick_folder(self):
        kind = getattr(getattr(webview, "FileDialog", None), "FOLDER", None) or webview.FOLDER_DIALOG
        r = self.main.create_file_dialog(kind)
        return r[0] if r else ""

    def pick_songs(self):
        """Songs from your own files (F01): several sound or video files at once."""
        kind = getattr(getattr(webview, "FileDialog", None), "OPEN", None) or webview.OPEN_DIALOG
        r = self.main.create_file_dialog(kind, allow_multiple=True, file_types=(
            "Music and videos (*.mp3;*.m4a;*.aac;*.flac;*.ogg;*.oga;*.opus;*.wav;*.mp4;*.m4v;*.mkv;*.webm;*.mov)", "All files (*.*)"))
        return list(r) if r else []

    def listen_drops(self, api):
        """Files dropped on the window (F04) are added (api.handoff_files, event "files"). Called at each load of the page:
        the listener goes with the page. False when the window can't (handoff.page_drops)."""
        last = [None, 0.0]

        def on_drop(paths):
            now = time.monotonic()
            if paths == last[0] and now - last[1] < 1.5:  # the same drop seen by two listeners
                return
            last[:] = [paths, now]
            threading.Thread(target=api.handoff_files, args=(paths,), daemon=True).start()
        try:
            return handoff.page_drops(self.main, on_drop)
        except Exception:
            traceback.print_exc()
            return False


def user_tools():
    """Mac: yt-dlp updates itself, so it runs from a copy outside the (read-only) app bundle."""
    if not USER_TOOLS:
        return
    import shutil
    import subprocess
    USER_TOOLS.mkdir(parents=True, exist_ok=True)
    for name in ("yt-dlp",):
        src, dst = TOOLS / name, USER_TOOLS / name
        if src.exists() and not dst.exists():
            shutil.copyfile(src, dst)
            dst.chmod(0o755)
            subprocess.run(["xattr", "-d", "com.apple.quarantine", str(dst)], capture_output=True)


STATE = DATA / "window-state.txt"  # starting → loaded → closed: how the last start ended
PIDFILE = DATA / "app.pid"


def single_instance(log):
    """Windows: one copy at a time. Opening it again brings the open window forward; a copy still running without
    a window (stuck) is closed first, so invisible copies don't pile up."""
    if os.name != "nt":
        return True
    import ctypes
    from ctypes import wintypes
    k, u = ctypes.WinDLL("kernel32", use_last_error=True), ctypes.WinDLL("user32")
    H = wintypes.HANDLE
    k.CreateMutexW.restype = k.OpenProcess.restype = H
    k.TerminateProcess.argtypes = (H, wintypes.UINT)
    k.CloseHandle.argtypes = (H,)
    k.QueryFullProcessImageNameW.argtypes = (H, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD))
    single_instance.mutex = k.CreateMutexW(None, False, "Local\\" + INSTALL_SLUG)  # kept while this copy runs
    if ctypes.get_last_error() != 183:  # ERROR_ALREADY_EXISTS
        return True
    try:
        pid = int(PIDFILE.read_text().strip())
    except (OSError, ValueError):
        return True
    h = k.OpenProcess(0x1000 | 0x0001, False, pid)  # QUERY_LIMITED_INFORMATION | TERMINATE
    if not h:
        return True
    try:
        buf, n = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
        if not k.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)) or \
                not buf.value.lower().startswith(str(ROOT).lower()):
            return True  # that number now belongs to another program
        found = []

        def each(hwnd, _):
            p = wintypes.DWORD()
            u.GetWindowThreadProcessId(hwnd, ctypes.byref(p))
            if p.value == pid and u.IsWindowVisible(hwnd) and u.GetWindowTextLengthW(hwnd):
                t = ctypes.create_unicode_buffer(256)
                u.GetWindowTextW(hwnd, t, 256)
                if t.value in (NAME_NATIVE, NAME):
                    found.append(hwnd)
            return True
        u.EnumWindows(ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)(each), 0)
        if found:
            u.ShowWindow(found[0], 9)  # SW_RESTORE
            u.SetForegroundWindow(found[0])
            print("already open: its window was brought forward", file=log)
            return False
        k.TerminateProcess(h, 1)
        print(f"a copy without a window was still running ({pid}): closed", file=log)
        return True
    finally:
        k.CloseHandle(h)


def set_state(s):
    try:
        STATE.write_text(s)
    except OSError:
        pass


def main():
    try:  # a 1.10 library copied and checked last time takes the data folder's place, before anything opens there
        import libmove
        libmove.apply_pending(DATA, MODELS)
    except Exception:
        traceback.print_exc()
    DATA.mkdir(parents=True, exist_ok=True)
    user_tools()
    lf = DATA / "log.txt"
    try:
        if lf.exists() and lf.stat().st_size > 2_000_000:  # keep the log small: the previous one is kept beside it
            lf.replace(DATA / "log-previous.txt")
    except OSError:
        pass
    log = open(lf, "a", encoding="utf-8", buffering=1)
    print(f"\n===== {NAME} started {__import__('time').strftime('%Y-%m-%d %H:%M:%S')} =====", file=log)
    sys.stdout = sys.stderr = log
    import warnings
    warnings.filterwarnings("ignore", category=SyntaxWarning)  # old escapes in jieba's source: harmless, only noise in the log
    import faulthandler
    # a crash inside a compiled library (no Python error) still leaves its trace in the log. Only the crashing thread:
    # on Windows it also reports exceptions that are handled (0x8001010d while the window opens, on about half the
    # starts), and walking every other thread while they run crashed the app once (access violation mid-dump)
    faulthandler.enable(file=log, all_threads=False)
    import logging
    import platform
    for h in logging.getLogger("pywebview").handlers:  # pywebview's messages (it set them up before the log was open)
        if isinstance(h, logging.StreamHandler):
            h.setStream(log)
    print(f"{platform.platform()} · Python {platform.python_version()} · pywebview {getattr(webview, '__version__', '?')}", file=log)
    files = [a for a in sys.argv[1:] if os.path.isfile(a) or os.path.isdir(a)]  # "Open with", a second start (F04)
    if files and handoff.pass_to_running(DATA, files):
        print(f"{len(files)} files handed to the running copy", file=log)
        os._exit(0)
    if MOVED_HOME:
        print(MOVED_HOME, file=log)
    wait_for_previous(log)
    if not single_instance(log):
        os._exit(0)
    try:
        PIDFILE.write_text(str(os.getpid()))
    except OSError:
        pass
    try:
        run(log, files)
    except (LibraryTooNew, MigrationFailed) as e:  # a library from a newer version, or one that couldn't be updated
        print(f"library: {e}", file=log)
        log.flush()
        couldnt_open(str(e), plain=True)
    except BaseException:
        traceback.print_exc(file=log)
        log.flush()
        couldnt_open(traceback.format_exc().strip().splitlines()[-1])
    os._exit(0)


def couldnt_open(why, plain=False):
    """The window couldn't open: say so on screen instead of quitting silently (otherwise nothing shows). plain: why
    is already a message for the person (the library is too new), shown as it is."""
    msg = why if plain else f"{NAME_NATIVE} couldn't open its window: {why.rstrip('.')}. The details are in {DATA / 'log.txt'}"
    if sys.platform == "darwin":
        import subprocess
        q = msg.replace("\\", "\\\\").replace('"', '\\"')
        subprocess.run(["osascript", "-e", f'display alert "{NAME_NATIVE}" message "{q}" as critical'], capture_output=True)
    elif sys.platform == "win32":
        import ctypes
        if "webview2" in why.lower() or "edgechromium" in why.lower():
            msg += "\n\nWindows' WebView2 Runtime seems missing: install it from Microsoft (go.microsoft.com/fwlink/p/?LinkId=2124703), then open " + NAME_NATIVE + " again."
        ctypes.windll.user32.MessageBoxW(None, msg, NAME_NATIVE, 0x10)
    else:
        print(msg)


def run(log, files=()):
    try:
        last = STATE.read_text().strip()
    except OSError:
        last = "closed"
    if os.name == "nt" and last != "closed" and "WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS" not in os.environ:
        # the last start didn't end normally (the window didn't appear, or the app was cut off): this time without the
        # graphics card, which is what most often breaks Windows' web view (drivers, preview versions of Windows)
        os.environ["WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"] = "--disable-gpu"
        print(f"safe display (the last start ended as '{last}')", file=log)
    set_state("starting")
    win = Window()
    srv, api, token = server.start(hooks={"render_page": win.render_page, "render_html": win.render_html, "fullscreen": win.fullscreen, "pick_folder": win.pick_folder, "quit": win.quit, "restart": win.restart,
                                                 "pick_file": win.pick_file, "pick_songs": win.pick_songs})
    handoff.announce(DATA, srv.server_address[1], token)  # a second start hands its files to this one (F04)
    handoff.listen_mac_open(lambda paths: api.handoff_files(paths))
    url = f"http://127.0.0.1:{srv.server_address[1]}/?t={token}"
    win.main = webview.create_window(NAME_NATIVE, url, width=1360, height=880, min_size=(980, 640),
                                     background_color="#F9F2E3", text_select=True)
    loaded = threading.Event()

    def on(ev):
        print("window", ev, file=log)
        if ev == "loaded":
            print("window takes dropped files:", "yes" if win.listen_drops(api) else "no", file=log)  # (build/update_test.py)
            if not loaded.is_set() and files:  # started by "Open with": the files are added once the window shows them
                threading.Timer(1.5, api.handoff_files, args=(list(files),)).start()
            loaded.set()
            set_state("loaded")
    for ev in ("shown", "loaded", "minimized", "restored"):  # where opening stops, when the window doesn't appear
        e = getattr(win.main.events, ev)
        e += (lambda ev: lambda: on(ev))(ev)  # no parameter: pywebview would pass the window to one

    def watchdog():  # the window didn't manage to show the app: open it in the web browser instead
        if not loaded.wait(25):
            print("the window didn't load: opened in the web browser", file=log)
            import webbrowser
            webbrowser.open(url)
    threading.Thread(target=watchdog, daemon=True).start()
    allow_microphone()
    storage = DATA / "webview"
    try:
        webview.start(private_mode=False, storage_path=str(storage), icon=str(ROOT / "icon.ico"))
        print("window closed", file=log)
        set_state("closed")
    finally:
        handoff.forget(DATA)
        api.shutdown()  # a transcription in progress stops with the window
        if getattr(win, "_restart", False):
            start_again(log)


def start_again(log):
    """A new copy of the app, told to wait until this one has ended (one copy at a time, single_instance)."""
    import subprocess
    env = {**os.environ, "KM_START_AFTER": str(os.getpid())}
    exe = sys.executable
    if sys.platform == "darwin" and ".app/Contents/" in exe:
        cmd = ["open", "-n", exe.split(".app/Contents/")[0] + ".app"]
    else:
        if os.name == "nt" and exe.lower().endswith("python.exe") and os.path.exists(exe[:-10] + "pythonw.exe"):
            exe = exe[:-10] + "pythonw.exe"  # (no console window)
        cmd = [exe, *sys.argv[:1]]
    flags = 0x00000008 | 0x00000200 if os.name == "nt" else 0  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    try:
        subprocess.Popen(cmd, env=env, cwd=os.getcwd(), creationflags=flags, close_fds=True, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        print("starting again:", cmd, file=log)
    except OSError as e:
        print("couldn't start again:", e, file=log)


def allow_microphone():
    """Windows' web view (WebView2) asks for the microphone each time the app opens and doesn't remember the answer.
    The app's own page (on this computer) gets it without asking; nothing else does, and no other permission."""
    if os.name != "nt":
        return
    try:
        from webview.platforms import edgechromium as ec
        from Microsoft.Web.WebView2.Core import CoreWebView2PermissionKind, CoreWebView2PermissionState
    except Exception as e:
        print("microphone permission:", e)
        return
    ready = ec.EdgeChrome.on_webview_ready

    def on_ready(self, sender, args):
        ready(self, sender, args)
        if not args.IsSuccess:
            return

        def on_permission(_, a):
            try:
                if a.PermissionKind == CoreWebView2PermissionKind.Microphone and str(a.Uri).startswith("http://127.0.0.1:"):
                    a.State = CoreWebView2PermissionState.Allow
            except Exception as e:
                print("microphone permission:", e)
        try:
            self._lyricards_permission = on_permission  # kept, so it isn't collected
            sender.CoreWebView2.PermissionRequested += on_permission
        except Exception as e:
            print("microphone permission:", e)
    ec.EdgeChrome.on_webview_ready = on_ready


if __name__ == "__main__":
    main()
