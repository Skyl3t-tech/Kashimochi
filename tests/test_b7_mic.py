"""Microphone (F38): the delay measured with headphones (quiet clicks), takes that report lost sound and a voice too
loud, and the sound card's callbacks making no new arrays. The audio process runs here on a stand-in sound card."""
import os
import shutil
import subprocess
import tracemalloc
import types
import unittest
from multiprocessing import shared_memory

import numpy as np

import kmtest

FFMPEG = shutil.which("ffmpeg")


class FakeStream:
    def __init__(self, callback=None, **kw):
        self.callback, self.latency = callback, (0.01, 0.01)
        FakeSd.last = self

    def start(self):
        pass

    def stop(self):
        pass

    def close(self):
        pass


class FakeSd:
    """A sound card with one microphone and one output (Core Audio: one stream for both)."""
    last = None
    default = types.SimpleNamespace(device=(0, 1))
    Stream = FakeStream
    InputStream = FakeStream

    @staticmethod
    def query_devices(i=None, kind=None):
        mic = {"index": 0, "hostapi": 0, "max_input_channels": 1, "max_output_channels": 0, "default_samplerate": 48000, "name": "Mic"}
        out = {"index": 1, "hostapi": 0, "max_input_channels": 0, "max_output_channels": 2, "default_samplerate": 48000, "name": "Out"}
        if i is None and kind is None:
            return [mic, out]
        return mic if (kind == "input" or i == 0) else out

    @staticmethod
    def query_hostapis(i=None):
        return {"name": "Core Audio", "default_output_device": 1}

    @staticmethod
    def _terminate():
        pass

    @staticmethod
    def _initialize():
        pass


class Worker(unittest.TestCase):
    RING = 1 << 16

    def setUp(self):
        import audio_worker as W
        self.W = W
        self.old_sd = W.sd
        W.sd = FakeSd
        self.addCleanup(setattr, W, "sd", self.old_sd)
        self.shm = shared_memory.SharedMemory(create=True, size=W.shm_size(self.RING))
        self.addCleanup(self.shm.unlink)
        self.addCleanup(self.shm.close)
        self.w = W.Worker()
        self.addCleanup(self.w.stop)
        self.w.start({"device": 0, "chans": [0], "monitor": False, "echo": 0.0, "vol": 1.0, "shm": self.shm.name, "ring": self.RING})
        if os.name != "nt":  # the worker let go of the block (the app owns it): this test owns it again
            try:
                from multiprocessing import resource_tracker
                resource_tracker.register(self.shm._name, "shared_memory")
            except Exception:
                pass
        self.cb = FakeSd.last.callback
        self.hdr = W.layout(self.shm.buf, self.RING)[0]
        self.inb, self.outb = np.zeros((256, 1), np.float32), np.zeros((256, 2), np.float32)

    def block(self, spike=None):
        self.inb[:] = 0
        if spike is not None:
            self.inb[100, 0] = spike
        self.cb(self.inb, self.outb, 256, None, None)

    def measure(self, level):
        """A click heard back at this level -> the frames until it came, or -1."""
        self.hdr[5], self.hdr[6], self.hdr[4] = 0, 300, 1
        while self.hdr[4] == 1:  # listening to the (silent) room
            self.block()
        self.block(level)
        while self.hdr[4] != 3:
            self.block()
        self.hdr[4] = 0
        return int(self.hdr[5])

    def test_quiet_click_heard_only_with_headphones_floor(self):
        self.assertEqual(self.measure(0.005), -1)  # from the speakers' floor (0.01), an earcup's click is missed
        self.w.cfg["ping_floor"] = 0.002
        # the click goes out in the block where listening ends; it's heard 100 frames into the next one
        self.assertEqual(self.measure(0.005), 256 + 100)
        self.assertEqual(self.measure(0.5), 256 + 100)

    def test_callbacks_make_no_new_arrays(self):
        for _ in range(20):  # warm up
            self.block(0.1)
        tracemalloc.start()
        try:
            before = tracemalloc.take_snapshot()
            self.hdr[4], self.hdr[6] = 1, 300
            for i in range(400):
                self.block(0.3 if i % 50 == 0 else None)
            after = tracemalloc.take_snapshot()
        finally:
            tracemalloc.stop()
        grown = sum(s.size_diff for s in after.compare_to(before, "filename") if "audio_worker" in str(s.traceback))
        self.assertLess(grown, 4096, "the callback keeps making new arrays")

    def test_resample(self):
        mon = np.random.default_rng(1).standard_normal(1 << 12).astype(np.float32)
        M, n = 1 << 12, 300
        bufs = [np.arange(4096, dtype=np.float64), np.zeros(4096), np.zeros(4096), np.zeros(4096), np.zeros(4096, np.float32),
                np.zeros(4096, np.int64), np.zeros(4096, np.int64), np.zeros(4096, np.float32), np.zeros(4096, np.float32),
                np.zeros(4096, np.float32)]
        v = self.W._resample(mon, 4000.25, 1.0005, n, *bufs)
        p = 4000.25 + 1.0005 * np.arange(n)
        i0 = np.floor(p).astype(np.int64)
        want = mon[i0 % M] + (mon[(i0 + 1) % M] - mon[i0 % M]) * (p - i0).astype(np.float32)
        np.testing.assert_allclose(v, want, rtol=1e-5, atol=1e-6)
        self.assertIs(v.base, bufs[-1])  # written into the buffer made before


class TakeReport(unittest.TestCase):
    def test_clipped_runs(self):
        from audio_engine import clipped_runs
        x = np.zeros(100, np.float32)
        x[10] = 1.0  # one loud sample: not counted
        x[20:25] = 1.0
        x[50:53] = 0.999
        x[97:] = 1.0
        self.assertEqual(clipped_runs(x), 3)
        self.assertEqual(clipped_runs(np.zeros(0, np.float32)), 0)

    def test_quiet_passed_on_and_kept_per_microphone(self):
        _, api, _ = kmtest.app()
        seen = {}

        class Eng:
            running, info = True, {"device": "Mic"}

            def measure(self, quiet=False):
                seen["measure"] = quiet
                return {"ms": 41.0}

            def sync_end(self, quiet=False):
                seen["sync"] = quiet
                return {"ms": 80.0, "clicks": [80.0], "heard": 1}
        old = getattr(api, "_eng", None)
        api._eng = Eng()
        self.addCleanup(setattr, api, "_eng", old)
        self.assertEqual(api.mic_latency(measure=True, quiet=True)["ms"], 41.0)
        self.assertEqual(api.mic_sync("end", lead=0.05, quiet=True)["ms"], 30.0)
        self.assertEqual(seen, {"measure": True, "sync": True})
        self.assertEqual(api.settings.get("mic_roundtrip")["Mic"], 41.0)
        self.assertEqual(api.settings.get("mic_take_offset")["Mic"], 30.0)

    @unittest.skipUnless(FFMPEG, "needs ffmpeg")
    def test_a_take_keeps_its_report(self):
        import tempfile
        from pathlib import Path

        import paths
        _, api, _ = kmtest.app()
        paths.AUDIO.mkdir(parents=True, exist_ok=True)
        subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=300:duration=3", "-c:a", "aac",
                        str(paths.AUDIO / "micsong.m4a")], check=True)
        api.store.save_song("micsong", title="T", artist="A", kind="song", status="ready", audio="micsong.m4a")
        self.addCleanup(api.store.delete_song, "micsong")
        voice = Path(tempfile.mkdtemp()) / "rec.wav"
        subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=500:duration=2", str(voice)], check=True)
        t = api._save_take("micsong", voice, duration=2.0, stats={"dropouts": 2, "clipped": 5, "peak": 1.0, "path": "x"})
        self.addCleanup(api.delete_take, t["name"])
        self.assertEqual((t["dropouts"], t["clipped"], t["peak"]), (2, 5, 1.0))
        self.assertNotEqual(t["path"], "x")
        listed = next(x for x in api.takes("micsong") if x["name"] == t["name"])
        self.assertEqual(listed["dropouts"], 2)


if __name__ == "__main__":
    unittest.main()
