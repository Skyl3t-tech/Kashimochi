"""The Studio's mix (V, 24 Dec): the exported file is as loud, and in the same place, as what the window plays (Web Audio's
pan law), the music takes a tone and a pan like any track, and cutting takes together leaves no gap, no doubled voice and
no jump in level at the cuts (the page's own code, run in node when it's there)."""
import json
import math
import shutil
import subprocess
import unittest

import kmtest

from features.studio.fx import studio_pan

FF = shutil.which("ffmpeg")
NODE = shutil.which("node")
PAGE = kmtest.ROOT / "app" / "web" / "pages" / "studio-comp.js"


def levels(pan, mono):
    """The left and right level (as a gain) of a steady tone after the filter."""
    src = "sine=440:r=48000:d=1,volume=8" if mono else "aevalsrc=0.5*sin(2*PI*440*t)|0.5*sin(2*PI*660*t):s=48000:d=1"
    p = subprocess.run([FF, "-v", "error", "-f", "lavfi", "-i", src, "-af", studio_pan(pan, mono), "-f", "f32le", "-"], capture_output=True, check=True)
    import numpy as np
    x = np.frombuffer(p.stdout, np.float32).reshape(-1, 2)
    return [float(np.sqrt((x[:, k] ** 2).mean()) / math.sqrt(0.5)) for k in (0, 1)]


@unittest.skipUnless(FF, "no ffmpeg")
class Pan(unittest.TestCase):
    def test_a_voice_in_the_middle_is_as_loud_as_heard(self):
        for got in levels(0, True):
            self.assertAlmostEqual(got, math.sqrt(0.5), places=2)

    def test_a_voice_moved_right_keeps_its_power(self):
        a, b = levels(0.5, True)
        self.assertAlmostEqual(a, math.cos(0.75 * math.pi / 2), places=2)
        self.assertAlmostEqual(a * a + b * b, 1, places=1)

    def test_music_in_the_middle_is_untouched(self):
        for got in levels(0, False):
            self.assertAlmostEqual(got, 0.5, places=2)

    def test_music_all_the_way_left_keeps_both_sides(self):
        a, b = levels(-1, False)
        self.assertAlmostEqual(a, 0.5 * math.sqrt(2), places=2)
        self.assertAlmostEqual(b, 0, places=2)


JS = """
const code = require('fs').readFileSync(process.argv[1], 'utf8');
const src = `
  const ST = { proj: { lanes: [{ key: 'L', name: 'Voice' }], layers: [], comps: [] }, bufs: {}, peaks: {}, d: { takes: [] } };
  const LANE_KEYS = ['name'], PEAK = 0.005, tr = s => s, esc = s => s;
  const laneOf = k => ST.proj.layers.filter(l => l.lane === k), laneObj = k => ST.proj.lanes.find(x => x.key === k);
  ${code}
  for (const [n, start, dur] of [['a', 0, 40], ['b', 0, 40], ['c', 10, 15]]) ST.d.takes.push({ name: n, voice: n, start, offset: 0.1, duration: dur + 0.1, created: 1 });
  const c = takesFor('L'), [a, b, d] = ST.d.takes.map(t => takeRow(c, t));
  const out = {}, show = () => laneOf('L').sort((x, y) => x.at - y.at).map(l => ({ take: l.take, a: l.at, b: clipEnd(l), fi: l.fade_in, fo: l.fade_out, off: clipOff(l) }));
  takePlace('L', a, 0, 40); out.one = show();
  takePlace('L', b, 12, 20); out.cut = show();
  takePlace('L', d, 5, 14); out.third = show();
  takePlace('L', a, 0, 40); out.back = show();
  takePlace('L', b, 12, 20); takePlace('L', a, 12, 20); out.undone = show();
  ST.proj.layers.forEach(l => { l.at += 1; }); takesTidy('L'); out.moved = [a.off, a.lo, a.hi];
  // projects from before: a loop recording's passes and picks
  ST.proj.layers = [{ take: 'a', voice: 'a', at: 5, trim_start: 12, trim_end: 15, group: 'C', pass: 1, lane: 'L' }];
  ST.proj.comps = [{ id: 'C', lane: 'L', take: 'a', voice: 'a', a: 5, b: 8, passes: [8, 12], cuts: [], pick: [1] }];
  takesUpgrade(); takesTidy('L'); out.upgraded = [ST.proj.comps[0].takes.length, ST.proj.layers[0].tk === ST.proj.comps[0].takes[1].id, 'group' in ST.proj.layers[0]];
  console.log(JSON.stringify(out));`;
new Function(src)();
"""


@unittest.skipUnless(NODE, "no node")
class Cutting(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        p = subprocess.run([NODE, "-e", JS, str(PAGE)], capture_output=True, text=True, timeout=60)
        assert p.returncode == 0, p.stderr[-800:]
        cls.got = json.loads(p.stdout)

    def gain(self, clips, t):
        """How loud the voice is at song time t: each clip there with its fades."""
        g = 0
        for c in clips:
            if c["a"] <= t < c["b"]:
                g += min(1, (t - c["a"]) / c["fi"] if c["fi"] else 1, (c["b"] - t) / c["fo"] if c["fo"] else 1)
        return g

    def test_no_gap_and_no_doubling_at_the_cuts(self):
        for name in ("cut", "third"):
            for k in range(100, 39900):
                self.assertAlmostEqual(self.gain(self.got[name], k / 1000 + 0.0003), 1, places=3, msg=f"{name} {k}")

    def test_each_stretch_plays_the_take_picked_for_it(self):
        self.assertEqual([c["take"] for c in self.got["cut"]], ["a", "b", "a"])
        self.assertEqual([c["take"] for c in self.got["third"]], ["a", "c", "b", "a"])
        self.assertAlmostEqual(self.got["third"][1]["a"], 10, places=1)  # only where it was sung

    def test_every_take_stays_in_time(self):
        for c in self.got["third"]:
            self.assertAlmostEqual(c["off"], {"a": 0.1, "b": 0.1, "c": 0.1 - 10}[c["take"]], places=6)

    def test_the_same_take_on_both_sides_is_one_clip_again(self):
        self.assertEqual(len(self.got["back"]), 1)
        self.assertEqual([c["take"] for c in self.got["undone"]], ["a"])
        self.assertAlmostEqual(self.got["undone"][0]["b"], 40, places=3)

    def test_a_moved_track_moves_its_take(self):
        self.assertAlmostEqual(self.got["moved"][0], -0.9, places=6)
        self.assertAlmostEqual(self.got["moved"][1], 1, places=6)

    def test_loop_recordings_from_before_become_takes(self):
        self.assertEqual(self.got["upgraded"], [2, True, False])


if __name__ == "__main__":
    unittest.main()
