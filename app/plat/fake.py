"""A platform for tests (KM_PLATFORM=fake): the desktop's folders and tools, with device facts and hooks the test
sets itself. Nothing here runs in the app."""
from .base import Device, Facts, Hooks
from . import desktop


class FakeFacts(Facts):
    def __init__(self, ram_total=16 << 30, ram_free=8 << 30, cores=8, os_name="test"):
        self.dev = Device(os_name, "x86_64", ram_total, cores, False, "")
        self.free = ram_free

    def device(self):
        return self.dev

    def ram_available(self):
        return self.free


class FakeHooks(Hooks):
    def __init__(self):
        self.calls = []

    def job_started(self, title):
        self.calls.append(("started", title))

    def job_progress(self, title, fraction, eta_s):
        self.calls.append(("progress", title, fraction))

    def jobs_idle(self):
        self.calls.append(("idle",))


def make(name="fake", **facts):
    p = desktop.make(name)
    p.facts = FakeFacts(**facts)
    p.hooks = FakeHooks()
    return p
