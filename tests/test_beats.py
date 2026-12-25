"""Beats with Beat This! (report C item 5, app/beats.py) with a stand-in model (the real one is made by CI and
published by hand): a song longer than one piece read in pieces without a beat lost or doubled at the joins, peaks
and downbeats read as Beat This!'s "minimal" way, the tempo, and the model's download refused when the release gives
no SHA-256 or doesn't have it yet."""
import unittest
from unittest import mock

import numpy as np

import kmtest

import beats as B
from plat import NotAvailable

ROOT = kmtest.ROOT


class FakeModel:
    """Answers like the exported model: one score per frame of the audio given (1 + samples // 441), a beat every 25
    frames (120 a minute) counted from the start of the whole song (the audio carries its own frame numbers), a
    downbeat every 4th beat, the downbeat peak one frame off its beat."""
    def __init__(self):
        self.calls = []

    def run(self, feeds, outputs=None):
        a = feeds["audio"][0]
        self.calls.append(len(a))
        frames = 1 + len(a) // B.HOP
        first = int(round(a[0]))  # the test's audio holds each frame's number
        idx = first + np.arange(frames)
        beat = np.where(idx % 25 == 0, 5.0, -3.0).astype(np.float32)
        down = np.where(idx % 100 == 1, 4.0, -3.0).astype(np.float32)
        return beat[None, :], down[None, :]


class BeatsTest(unittest.TestCase):
    def test_pieces_join_without_losing_or_doubling(self):
        secs = 95  # three pieces and a bit
        n = secs * B.SR
        audio = (np.arange(n) // B.HOP).astype(np.float32)  # sample -> its frame number
        m = FakeModel()
        bt, dt = B.beats_of(audio, m)
        self.assertGreater(len(m.calls), 3)
        self.assertTrue(all(c <= (B.CHUNK - 1) * B.HOP + 1 for c in m.calls))
        want = [round(i * 0.5, 3) for i in range(int(secs / 0.5) + 1) if i * 25 <= n // B.HOP]
        self.assertEqual(bt, want)
        self.assertEqual(dt, [x for x in want if round(x / 0.5) % 4 == 0])  # moved onto the beat
        self.assertEqual(B.tempo(bt), 120.0)

    def test_peaks(self):
        self.assertEqual(list(B.peaks([-1, 2, 1, -1, -1, -1, -1, -1, 3, 3, -1])), [1.0, 8.5])
        self.assertEqual(list(B.peaks([-1, -2, -1])), [])
        self.assertEqual(B.tempo([]), 0.0)

    def test_download_needs_a_published_sha256(self):
        from infra import net
        with mock.patch.object(B, "BUNDLED", ROOT / "no" / "such" / B.MODEL_FILE), \
                mock.patch.object(B, "model_path", lambda: ROOT / "no" / "such" / B.MODEL_FILE), \
                mock.patch.object(net, "github_asset", lambda *a: ("https://example.invalid/x.onnx", None, 10)), \
                mock.patch.object(net, "download", side_effect=AssertionError("must not download")):
            with self.assertRaises(NotAvailable) as c:
                B.ensure()
            self.assertIn("SHA-256", str(c.exception))
        with mock.patch.object(B, "BUNDLED", ROOT / "no" / "such" / B.MODEL_FILE), \
                mock.patch.object(B, "model_path", lambda: ROOT / "no" / "such" / B.MODEL_FILE), \
                mock.patch.object(net, "github_asset", side_effect=net.BadDownload("not in the release")):
            with self.assertRaises(NotAvailable):
                B.ensure()

    def test_shipped_model_used_first(self):
        """The copy the installers put inside the app (V, 19 Dec) is used: nothing asked of GitHub."""
        import tempfile
        from pathlib import Path
        from infra import net
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / B.MODEL_FILE
            f.write_bytes(b"x")
            with mock.patch.object(B, "BUNDLED", f), mock.patch.object(net, "github_asset", side_effect=AssertionError("must not ask")):
                self.assertEqual(B.ensure(), f)

    def test_two_asks_at_once_download_once(self):
        """Two asks at the same time wrote the same .part file and the second failed (V, 20 Dec): one download now."""
        import tempfile
        import threading
        import time
        from pathlib import Path
        from infra import net
        with tempfile.TemporaryDirectory() as d:
            dest = Path(d) / "beats" / B.MODEL_FILE
            calls = []

            def fake_download(url, p, **kw):
                calls.append(url)
                time.sleep(0.2)
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(b"x")
                return p
            out, errs = [], []

            def ask():
                try:
                    out.append(B.ensure())
                except Exception as e:  # noqa: BLE001
                    errs.append(e)
            with mock.patch.object(B, "BUNDLED", Path(d) / "no" / B.MODEL_FILE), \
                    mock.patch.object(B, "model_path", return_value=dest), \
                    mock.patch.object(net, "github_asset", return_value=("https://x/m", "ab", 1)), \
                    mock.patch.object(net, "download", side_effect=fake_download):
                ts = [threading.Thread(target=ask) for _ in range(3)]
                [t.start() for t in ts]
                [t.join() for t in ts]
            self.assertEqual(errs, [])
            self.assertEqual(len(calls), 1)
            self.assertEqual(out, [dest] * 3)

    def test_route_without_sound(self):
        st, out, _ = kmtest.window_call("song_beats", {"id": "no-such-song"})
        self.assertFalse(out["ok"])


if __name__ == "__main__":
    unittest.main()
