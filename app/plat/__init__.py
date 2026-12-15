"""The platform layer: picks Windows/Mac ("desktop") or Android once, at import, and exposes it as P.

    from plat import P
    P.paths.data(); P.tools.ffmpeg(); P.procs.spawn([...]); P.facts.device()

Picked from: KM_PLATFORM ("desktop", "android" or "fake", for tests), else Android when Python says so
(sys.platform "android", or ANDROID_ROOT set), else desktop. Called `plat`, not `platform`: app/ is first on the
import path, so a folder named platform would hide Python's own module (numpy, onnxruntime and the window use it).
"""
import os
import sys

from .base import Cancelled, NotAvailable

__all__ = ["P", "NAME", "Cancelled", "NotAvailable", "pick", "load"]


def pick(environ=None, sysplat=None):
    e = os.environ if environ is None else environ
    want = (e.get("KM_PLATFORM") or "").strip().lower()
    if want in ("desktop", "android", "fake"):
        return want
    if (sysplat or sys.platform) == "android" or e.get("ANDROID_ROOT"):
        return "android"
    return "desktop"


def load(name):
    if name == "android":
        from . import android
        return android.make()
    if name == "fake":
        from . import fake
        return fake.make()
    from . import desktop
    return desktop.make()


NAME = pick()
P = load(NAME)
