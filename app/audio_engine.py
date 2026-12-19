"""Kashimochi's own microphone: the voice taken straight from the sound card (PortAudio, through sounddevice), with as
little delay as the system allows, and only the input channel(s) you sing into.

The window's own microphone goes through the web engine, which adds delay and can't pick one channel of an audio
interface: some (a Scarlett, say) also send what the computer plays back, mixed in. Here the device is opened
with all its channels and only the chosen ones are kept; you hear yourself through a small block (about 5 ms),
with an echo and a little reverb.

Real-time tier (App Framework §3.3, P0): the sound card's callback runs in its own process (audio_worker.py), at a
higher priority, with nothing else in it. This side only reads what it writes in shared memory: the level and the
note you're singing (sent to the window about 30 times a second, for the meter and the pitch lane), and the takes,
written to a file as they're sung. The delays are written to the log (see latency_report)."""
import json
import os
import queue
import subprocess
import threading
import time
import wave
from multiprocessing import shared_memory

import numpy as np

import audio_worker as W
from paths import APP, NO_WINDOW, env, python

try:
    import sounddevice as sd
    ERROR = None
except Exception as e:  # no PortAudio: the window's microphone is used instead
    sd = None
    ERROR = str(e)

RING = 48000 * 8  # 8 s of voice in shared memory (takes are read from it every 20 ms)
TARGET_MS = 25    # hearing yourself (microphone in + sound out) should stay under this


def live_note(x, sr):
    """The note sung (MIDI) by SwiftF0 (pitch.live, report C item 4), or None where it isn't there (then YIN)."""
    try:
        import pitch
        return pitch.live(x, sr)
    except Exception:
        return None


def yin(x, sr, fmin=70.0, fmax=1000.0):
    """The note being sung in x (a MIDI number), or 0."""
    if len(x) < 512 or np.sqrt(np.mean(x * x)) < 0.008:
        return 0.0
    ds = max(1, int(round(sr / 16000)))
    if ds > 1:
        n = len(x) // ds
        x = x[:n * ds].reshape(n, ds).mean(1)
        sr = sr / ds
    x = x - x.mean()
    tmin, tmax = int(sr / fmax), min(int(sr / fmin), len(x) // 2)
    W = len(x) - tmax
    nfft = 1 << int(np.ceil(np.log2(len(x) * 2)))
    f = np.fft.rfft(x, nfft)
    acf = np.fft.irfft(f * np.conj(f), nfft)[:tmax + 2]
    sq = np.concatenate([[0.0], np.cumsum(x * x)])
    taus = np.arange(tmax + 2)
    d = sq[W] + (sq[np.minimum(taus + W, len(x))] - sq[np.minimum(taus, len(x))]) - 2 * acf
    d[0] = 0
    cm = np.cumsum(d[1:])
    dn = np.ones_like(d)
    dn[1:] = d[1:] * np.arange(1, len(d)) / np.maximum(cm, 1e-12)
    cand = np.where(dn[tmin:tmax] < 0.15)[0]
    if not len(cand):
        return 0.0
    t = cand[0] + tmin
    while t + 1 < tmax and dn[t + 1] < dn[t]:
        t += 1
    y0, y1, y2 = dn[t - 1], dn[t], dn[t + 1]
    den = y0 - 2 * y1 + y2
    tt = t + (0.5 * (y0 - y2) / den if den else 0)
    return float(69 + 12 * np.log2(sr / tt / 440.0)) if tt > 0 else 0.0


LOUD_FLOOR, QUIET_FLOOR = 0.01, 0.002  # the quietest click heard back: from the speakers; from headphones held to the mic
CLIP = 0.995  # a sample this loud: the microphone (or its level) ran out of room


def clipped_runs(x):
    """How many times the voice hit the top in x (the level of each sample, 0–1): runs of 3 samples or more at CLIP,
    so a single loud sample doesn't count."""
    hot = np.concatenate(([False], x >= CLIP, [False]))
    edges = np.flatnonzero(hot[1:] != hot[:-1])
    starts, ends = edges[::2], edges[1::2]
    return int(np.count_nonzero(ends - starts >= 3))


class Engine:
    def __init__(self, emit):
        self.emit = emit
        self.proc = None
        self.lock = threading.Lock()
        self.shm = None
        self.info = None
        self.running = False
        self.rec = None
        self.watch = None

    # ---------- devices ----------
    def devices(self):
        """The inputs to sing into: on Windows the WASAPI ones (and ASIO ones when it's on), on a Mac Core Audio's."""
        if sd is None:
            return {"available": False, "error": ERROR, "devices": []}
        apis = sd.query_hostapis()
        keep = []
        for i, a in enumerate(apis):
            n = a["name"]
            if os.name == "nt" and not ("WASAPI" in n or "ASIO" in n):
                continue
            keep.append(i)
        out = []
        for i, d in enumerate(sd.query_devices()):
            if d["max_input_channels"] > 0 and d["hostapi"] in keep:
                out.append({"id": i, "name": d["name"], "api": apis[d["hostapi"]]["name"], "channels": d["max_input_channels"],
                            "rate": d["default_samplerate"]})
        outs = [{"id": i, "name": d["name"], "api": apis[d["hostapi"]]["name"]} for i, d in enumerate(sd.query_devices())
                if os.name == "nt" and d["max_output_channels"] > 0 and d["hostapi"] in keep]
        try:
            default = sd.default.device[0]
        except Exception:
            default = None
        asio = [i for i, a in enumerate(apis) if "ASIO" in a["name"]]
        found = sum(1 for d in out if d["api"] == "ASIO")
        if "SD_ENABLE_ASIO" in os.environ and not found:
            print("audio: ASIO is on but no ASIO input was found (host APIs:", ", ".join(a["name"] for a in apis) + ")")
        return {"available": bool(out), "devices": out, "outputs": outs, "default": default, "asio": "SD_ENABLE_ASIO" in os.environ,
                "asio_api": bool(asio), "asio_inputs": found}

    @staticmethod
    def device_key(i):
        """'name|host API' of a device: device numbers move when ASIO is turned on or off, names don't."""
        d = sd.query_devices(i)
        return f"{d['name']}|{sd.query_hostapis(d['hostapi'])['name']}"

    @staticmethod
    def device_index(key, kind="input"):
        """The device number for a device_key now, or None."""
        name, _, api = (key or "").partition("|")
        apis = sd.query_hostapis()
        for i, d in enumerate(sd.query_devices()):
            if d["name"] == name and apis[d["hostapi"]]["name"] == api and d[f"max_{kind}_channels"] > 0:
                return i
        return None

    # ---------- the real-time process ----------
    def _ask(self, **cmd):
        """A command to the audio process, and its answer."""
        with self.lock:
            if not self.proc or self.proc.poll() is not None:
                self._spawn()
            while not self.replies.empty():
                self.replies.get_nowait()
            self.proc.stdin.write(json.dumps(cmd) + "\n")
            self.proc.stdin.flush()
            try:
                line = self.replies.get(timeout=15)
            except queue.Empty:  # stuck (a sound driver that doesn't answer): start a new one next time
                self.proc.kill()
                raise RuntimeError("the audio process didn't answer")
        if not line:
            raise RuntimeError("the audio process stopped")
        r = json.loads(line)
        if not r.get("ok"):
            raise RuntimeError(r.get("error") or "audio error")
        return r.get("result")

    def _spawn(self):
        self.proc = subprocess.Popen([python(), "-u", str(APP / "audio_worker.py")], stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8",
                                     env=env(), creationflags=NO_WINDOW, bufsize=1)

        self.replies = queue.Queue()

        def relay(p):
            for line in p.stderr:
                print("audio worker:", line.rstrip())

        def answers(p, q):
            for line in p.stdout:
                q.put(line)
            q.put("")  # ended
        threading.Thread(target=relay, args=(self.proc,), daemon=True).start()
        threading.Thread(target=answers, args=(self.proc, self.replies), daemon=True).start()

    def _views(self):
        return W.layout(self.shm.buf, RING)

    # ---------- running ----------
    def start(self, device=None, channels=None, monitor=False, echo=0.3, vol=1.0, exclusive=False, split=True, out_name=""):
        if sd is None:
            raise RuntimeError(ERROR or "no audio library")
        self.stop()
        if self.shm is None:
            self.shm = shared_memory.SharedMemory(create=True, size=W.shm_size(RING))
        self.hdr, self.st, self.raw, self.wet = self._views()
        self.hdr[:] = 0
        self.st[:] = 0
        cmd = dict(cmd="start", device=device, chans=channels or [0], monitor=monitor, echo=echo, vol=vol, exclusive=exclusive,
                   split=split, out_name=out_name, shm=self.shm.name, ring=RING)
        info = self._ask(**cmd)
        # a stream can open and then never call back (seen on V's PC after reopening a microphone taken alone a moment
        # before, the driver still letting go): no sound at all. Wait for the first blocks; if none, open it again
        # after a pause, then shared as a last resort.
        for attempt in range(3):
            t = time.monotonic()
            while time.monotonic() - t < 0.6 and int(self.hdr[3]) == 0:
                time.sleep(0.02)
            if int(self.hdr[3]):
                break
            print(f"audio: no sound from the microphone after opening it (attempt {attempt + 1}), opening it again"
                  + (" shared" if attempt == 1 and exclusive else ""))
            self._ask(cmd="stop")
            time.sleep(0.4)
            self.hdr[:] = 0
            if attempt == 1:
                cmd["exclusive"] = False
            info = self._ask(**cmd)
        self.info, self.sr, self.t0 = info, info["rate"], time.monotonic()
        self.cfg_monitor = bool(monitor)
        ms = (info["in"] + info["out"]) * 1000
        how = (" (exclusive)" if info.get("exclusive") else "") + (f" (separate streams, heard through {info.get('out_device')} at {info.get('out_rate')} Hz)" if info.get("split") else "")
        print(f"audio: {info['device']}{how} at {self.sr} Hz in its own process (pid {info['pid']}), block "
              f"{info['block'] * 1000:.1f} ms; sound card delay in {info['in'] * 1000:.1f} ms + out {info['out'] * 1000:.1f} ms "
              f"= {ms:.1f} ms (target {TARGET_MS} ms){'' if ms <= TARGET_MS else ' - over the target'}")
        self.running = True
        self.watch = threading.Thread(target=self._report, daemon=True, name="mic-report")
        self.watch.start()
        return {k: info.get(k) for k in ("rate", "in", "out", "device", "channels", "monitor", "exclusive", "split", "out_device")}

    def set(self, monitor=None, echo=None, vol=None):
        if monitor is not None:
            self.cfg_monitor = bool(monitor)
        self._ask(cmd="set", monitor=monitor, echo=echo, vol=vol)
        return True

    def stop(self):
        was = self.running
        self.running = False
        if self.rec is not None:
            self.record_stop()
        if self.proc and self.proc.poll() is None:
            try:
                self._ask(cmd="stop")
            except Exception as e:
                print("audio: stop:", e)
        if was:
            print("audio:", self.latency_report()["text"])

    def close(self):
        """When the app quits: the audio process ends with it."""
        self.stop()
        if self.proc:
            try:
                self.proc.stdin.close()
                self.proc.wait(timeout=3)
            except Exception:
                self.proc.kill()
        if self.shm:
            self.shm.close()
            try:
                self.shm.unlink()  # shared memory, not a file (check: allow)
            except Exception:
                pass
            self.shm = None

    def _report(self):
        """The level and the note sung, about 30 times a second; every 30 s a line in the log if sound was lost."""
        seen, last_log, lost = int(self.hdr[0]), time.monotonic(), 0
        while self.running:
            w = int(self.hdr[0])
            n = min(max(0, w - seen), RING)
            peak = float(np.abs(self._read(self.raw, w - n, n)).max()) if n else 0.0
            x = self._read(self.raw, w - 2048, 2048) if w >= 2048 else np.zeros(2048, np.float32)
            seen = w
            L = int(self.sr * 0.26)  # SwiftF0 looks at the last quarter second
            note = live_note(self._read(self.raw, w - L, L), self.sr) if w >= L else None
            self.emit("mic", level=round(peak, 3), pitch=round(yin(x, self.sr) if note is None else note, 2))
            if time.monotonic() - last_log > 30:
                last_log = time.monotonic()
                if int(self.hdr[1] + self.hdr[2]) > lost:
                    lost = int(self.hdr[1] + self.hdr[2])
                    print("audio:", self.latency_report()["text"])
            time.sleep(1 / 30)

    def _read(self, ring, start, n):
        i = start % RING
        if i + n <= RING:
            return ring[i:i + n].copy()
        return np.concatenate([ring[i:], ring[:n - (RING - i)]])

    # ---------- delays ----------
    def latency_report(self):
        """What the sound card says, how long the callback takes, and sound lost (blocks too late)."""
        if not self.info:
            return {"text": "not started"}
        calls = int(self.hdr[3]) or 1
        r = {"in_ms": round(self.info["in"] * 1000, 1), "out_ms": round(self.info["out"] * 1000, 1),
             "block_ms": round(self.info["block"] * 1000, 1), "target_ms": TARGET_MS,
             "callback_max_ms": round(float(self.st[0]) * 1000, 2), "callback_avg_ms": round(float(self.st[1]) / calls * 1000, 3),
             "callbacks": int(self.hdr[3]), "input_lost": int(self.hdr[1]), "output_lost": int(self.hdr[2])}
        r["text"] = (f"delay in {r['in_ms']} + out {r['out_ms']} ms (target {TARGET_MS}), block {r['block_ms']} ms, "
                     f"callback avg {r['callback_avg_ms']} max {r['callback_max_ms']} ms over {r['callbacks']}, "
                     f"lost blocks in {r['input_lost']} out {r['output_lost']}")
        return r

    def measure(self, clicks=3, quiet=False):
        """The real round trip: half a second after asking, three clicks go out of the speakers one after the other, and
        the microphone times each coming back; the answer is their average. Needs the microphone to hear the speakers
        (or a cable from the output to the input). quiet: headphones held against the microphone (an earcup on it),
        so much quieter clicks are listened for (F38; own code, written for 2.0)."""
        if not self.running:
            raise RuntimeError("the microphone isn't on")
        got = []
        n0 = int(self.hdr[3])
        time.sleep(0.15)
        if int(self.hdr[3]) == n0:
            print("audio: round trip not measured: no sound is coming from the microphone")
            raise RuntimeError("No sound is coming from the microphone. Turn it off and on again.")
        self._ask(cmd="set", monitor=False, ping_floor=QUIET_FLOOR if quiet else LOUD_FLOOR)  # no feedback into the clicks
        try:
            got = self._clicks(clicks)
        finally:
            self._ask(cmd="set", monitor=self.cfg_monitor, ping_floor=LOUD_FLOOR)
        heard = [m for m in got if m]
        # two streams (Windows): the click goes straight out, but your voice also waits between the two streams
        ring = round(float(self.hdr[7]) / self.sr * 1000, 1) if self.info.get("split") else 0.0
        heard = [m + ring for m in heard]
        ms = round(sum(heard) / len(heard), 1) if heard else None
        if ring:
            print(f"audio: + {ring} ms between the two streams")
        print(f"audio: measured round trip {ms} ms (clicks: {got})" if ms else f"audio: round trip not measured (clicks: {got})")
        return {"ms": ms, "clicks": got, "heard": len(heard), "target_ms": TARGET_MS,
                **{k: v for k, v in self.latency_report().items() if k != "text"}}

    def _clicks(self, clicks):
        got = []
        for i in range(clicks):
            self.hdr[5] = 0
            self.hdr[6] = 500 if i == 0 else 300  # the first click half a second after the button, then every ~0.3 s
            self.hdr[4] = 1
            t = time.monotonic()
            while self.hdr[4] != 3 and time.monotonic() - t < 3:
                time.sleep(0.01)
            frames = int(self.hdr[5]) if self.hdr[4] == 3 else -1
            self.hdr[4] = 0
            got.append(round(frames / self.sr * 1000, 1) if frames > 0 else None)
        return got

    # ---------- lining takes up with the music ----------
    def sync_begin(self):
        """The window is about to play clicks the way it plays the music for a take (the same call, then playback)."""
        if not self.running:
            raise RuntimeError("the microphone isn't on")
        self._ask(cmd="set", monitor=False)  # no feedback from hearing yourself while the clicks play
        self._sync = int(self.hdr[0])
        return True

    def sync_end(self, times=(0.5, 1.0, 1.5), quiet=False):
        """Finds each click in what the microphone heard since sync_begin. Each one's lateness is exactly what a take
        has to be moved earlier by: the window's sound going out, the microphone coming in, and the call between."""
        start = getattr(self, "_sync", None)
        if start is None:
            raise RuntimeError("no measure started")
        end = int(self.hdr[0])
        self._ask(cmd="set", monitor=self.cfg_monitor)
        x = np.abs(self._read(self.raw, start, min(end - start, RING)))
        room, floor = x[:max(1, int((times[0] - 0.15) * self.sr))], QUIET_FLOOR if quiet else LOUD_FLOOR
        thr = max(floor, float(room.max()) * 3)
        got = []
        for t in times:
            a = int(t * self.sr)
            hit = np.flatnonzero(x[a:a + int(0.45 * self.sr)] > thr)
            got.append(round(float(hit[0]) / self.sr * 1000, 1) if len(hit) else None)
        heard = [m for m in got if m is not None]
        ms = round(sum(heard) / len(heard), 1) if heard else None
        print(f"audio: takes lined up {ms} ms earlier (window clicks: {got})" if ms is not None else f"audio: window clicks not heard ({got})")
        return {"ms": ms, "clicks": got, "heard": len(heard)}

    # ---------- takes ----------
    def record_start(self, path):
        w = wave.open(str(path), "wb")
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(self.sr)
        # what a take reports (F38): sound lost while it was recorded, and the voice too loud for the microphone
        r = {"wave": w, "path": str(path), "frames": 0, "from": int(self.hdr[0]), "lost0": int(self.hdr[1] + self.hdr[2]),
             "peak": 0.0, "clipped": 0}
        self.rec = r

        def writer(r):
            pos = r["from"]
            while True:
                stop = self.rec is not r
                end = int(self.hdr[0])
                if end - pos > RING:  # fell behind by more than the ring: skip ahead (never happens at 20 ms)
                    pos = end - RING
                if end > pos:
                    y = self._read(self.wet, pos, end - pos)
                    x = np.abs(self._read(self.raw, pos, end - pos))
                    if len(x):
                        r["peak"] = max(r["peak"], float(x.max()))
                        r["clipped"] += clipped_runs(x)
                    r["wave"].writeframes((np.clip(y, -1, 1) * 32767).astype("<i2").tobytes())
                    r["frames"] += len(y)
                    pos = end
                if stop:
                    break
                time.sleep(0.02)
            r["wave"].close()
        r["thread"] = threading.Thread(target=writer, args=(r,), daemon=True, name="mic-take")
        r["thread"].start()
        return {"in": self.info["in"] if self.info else 0}

    def record_stop(self):
        r, self.rec = self.rec, None
        if not r:
            return None
        r["thread"].join(timeout=3)
        return {"path": r["path"], "duration": r["frames"] / self.sr, "dropouts": max(0, int(self.hdr[1] + self.hdr[2]) - r["lost0"]),
                "clipped": r["clipped"], "peak": round(r["peak"], 3)}
