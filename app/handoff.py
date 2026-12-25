"""Files given to the app by another program (Explorer's "Open with", a second start with file names, a file dropped on
the Dock icon) without the app naming that program (F04). The running app notes where it answers (announce():
DATA/running.json, its port and window key, kept like the rest of its data); a second start with file names hands them
over (pass_to_running()) and exits, else the app starts and adds them itself.

    if files and handoff.pass_to_running(DATA, files):   # at the very start, before the single-instance check
        sys.exit(0)
    handoff.announce(DATA, port, token)                    # once the window's server runs
    handoff.forget(DATA)                                   # when it quits

On a Mac there is no second start: Finder's "Open With" sends the running app an "open documents" Apple Event, also at
start-up. listen_mac_open(callback) catches it.

Provenance: tobi-engine 0.72.0, tobi_engine/handoff.py lines 1–102, written by V; published under this repo's GPL-3.0 on 2026-12-19 (F04 "publish")
Adapted: the call goes to this app's window route handoff_files; the Host header names the server's own address (the
window server checks it).
"""
import json
import os
import sys
import urllib.request
from pathlib import Path

from infra import fs
from infra.proc import alive

NAME = "running.json"


def announce(data_dir, port, token):
    fs.atomic_write(Path(data_dir) / NAME, json.dumps({"pid": os.getpid(), "port": port, "token": token}))


def forget(data_dir):
    p = Path(data_dir) / NAME
    try:
        if json.loads(p.read_text(encoding="utf-8")).get("pid") == os.getpid():
            fs.delete(p)
    except (OSError, ValueError):
        pass


def running(data_dir):
    """The running copy of the app: {"pid", "port", "token"}, or None."""
    try:
        r = json.loads((Path(data_dir) / NAME).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return r if r.get("pid") and alive(int(r["pid"])) and r.get("pid") != os.getpid() else None


def pass_to_running(data_dir, files, timeout=10):
    """Gives the files to the copy of the app already running (its window shows them being added). -> True if it took
    them; False when no copy runs (or it didn't answer): this one starts and adds them."""
    r = running(data_dir)
    if not r:
        return False
    body = json.dumps({"paths": [str(Path(f).resolve()) for f in files]}).encode()
    port = int(r["port"])
    req = urllib.request.Request(f"http://127.0.0.1:{port}/api/handoff_files", body,
                                 {"X-Token": r["token"], "Content-Type": "application/json", "Host": f"127.0.0.1:{port}"})
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # straight to this computer, never a proxy
        with opener.open(req, timeout=timeout) as res:
            return bool(json.loads(res.read()).get("ok"))
    except (OSError, ValueError):
        return False


def fourcc(code):
    """An Apple Event code as the number AppKit uses: fourcc("odoc")."""
    return int.from_bytes(code.encode("ascii"), "big")


_mac_handler = []  # kept alive while the app runs (the event manager doesn't hold it)


def listen_mac_open(callback):
    """macOS: the files of each "open documents" Apple Event (Finder's Open With, the Dock icon) -> callback([paths]).
    Uses PyObjC, which the Mac window (pywebview's Cocoa) already brings. -> True if listening; False elsewhere or
    without PyObjC. Not yet run on a Mac."""
    if sys.platform != "darwin":
        return False
    try:
        from Foundation import NSAppleEventManager, NSObject
    except ImportError:
        return False

    class OpenFiles(NSObject):
        def handleOpen_withReply_(self, event, reply):  # selector handleOpen:withReply:
            items = event.paramDescriptorForKeyword_(fourcc("----"))
            paths = []
            for i in range(1, (items.numberOfItems() if items else 0) + 1):
                url = items.descriptorAtIndex_(i).fileURLValue()
                if url is not None and url.path():
                    paths.append(str(url.path()))
            if paths:
                callback(paths)

    handler = OpenFiles.alloc().init()
    _mac_handler.append(handler)
    NSAppleEventManager.sharedAppleEventManager().setEventHandler_andSelector_forEventClass_andEventID_(
        handler, b"handleOpen:withReply:", fourcc("aevt"), fourcc("odoc"))
    return True


class _DropTarget:
    """What pywebview looks up when its page reports an event: the functions to call for each kind of event."""
    def __init__(self, on_event):
        self._event_handlers = {"drop": [on_event]}


# no eval: the window's pages refuse it (httpd.CSP). Its last value tells whether the listener is there.
DROP_JS = """(function () {
  if (!window.pywebview || !pywebview._jsApiCallback) return 'no';
  document.addEventListener('drop', function (e) {
    e.preventDefault();
    pywebview._jsApiCallback('pywebviewEventHandler', { event: e, nodeId: 'app-drop' }, 'eventHandler');
  });
  return 'yes';
})()"""


def page_drops(window, on_paths):
    """Calls on_paths([full paths]) when files are dropped on the pywebview window's page; True once it listens. To call at
    each load of the page. pywebview's own way (dom.document.events.drop) runs its script through eval, which the page
    refuses; this registers the same listener with run_js. The full paths (pywebviewFullPath) come from pywebview, which
    notes them only while num_listeners isn't 0."""
    from webview.dom import _dnd_state

    def on_event(e):
        files = ((e or {}).get("dataTransfer") or {}).get("files") or []
        paths = [f["pywebviewFullPath"] for f in files if isinstance(f, dict) and f.get("pywebviewFullPath")]
        if paths:
            on_paths(paths)
    window.dom._elements["app-drop"] = _DropTarget(on_event)
    _dnd_state["num_listeners"] = max(1, _dnd_state["num_listeners"])
    return window.run_js(DROP_JS) == "yes"
