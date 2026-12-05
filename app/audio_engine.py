"""Kashimochi' own microphone: the voice taken straight from the sound card (PortAudio, through sounddevice), with as
little delay as the system allows, and only the input channel(s) you sing into.

The window's own microphone goes through the web engine, which adds delay and can't pick one channel of an audio
interface: some (a Scarlett, say) also send what the computer plays back, mixed in. Here the device is opened
with all its channels and only the chosen ones are kept; you hear yourself through a small block (about 5 ms),
with an echo and a little reverb made here; takes are written as they're sung; and the level and the note you're
singing are sent to the window about 30 times a second, for the meter and the pitch lane."""
import os
import queue
import threading
import time
import wave

import numpy as np

try:
    import sounddevice as sd
    ERROR = None
except Exception as e:  # no PortAudio: the window's microphone is used instead
    sd = None
    ERROR = str(e)

BLOCK = 256


class Effects:
    """Echo (a delay that repeats) and a small room (Schroeder: 4 combs, 2 all-passes), one block at a time.
    Every delay is longer than a block, so each block is worked out at once from what came before."""

    def __init__(self, sr):
        self.sr = sr
        s = sr / 44100
        self.combs = [(int(d * s), g) for d, g in ((1557, 0.80), (1617, 0.79), (1491, 0.81), (1422, 0.82))]
        self.alls = [(int(d * s), 0.5) for d in (556, 441)]
        self.echo_d = int(0.28 * sr)
        n = max(max(d for d, _ in self.combs), self.echo_d) + 4 * BLOCK + 8
        self.cy = [np.zeros(n, np.float32) for _ in self.combs]       # each comb's output
        self.ax = [np.zeros(n, np.float32) for _ in self.alls]        # each all-pass' input
        self.ay = [np.zeros(n, np.float32) for _ in self.alls]        # and output
        self.ey = np.zeros(n, np.float32)                             # the echo's output
        self.n = n
        self.w = 0  # where the next block goes in the rings

    def _past(self, ring, d, m):
        i = (self.w - d) % self.n
        if i + m <= self.n:
            return ring[i:i + m]
        return np.concatenate([ring[i:], ring[:i + m - self.n]])

    def _put(self, ring, x):
        i, m = self.w, len(x)
        if i + m <= self.n:
            ring[i:i + m] = x
        else:
            k = self.n - i
            ring[i:] = x[:k]
            ring[:m - k] = x[k:]

    def process(self, x, amount):
        m = len(x)
        rev = np.zeros(m, np.float32)
        for k, (d, g) in enumerate(self.combs):
            y = x + g * self._past(self.cy[k], d, m)
            self._put(self.cy[k], y)
            rev += y
        rev *= 0.25 * 0.18
        for k, (d, g) in enumerate(self.alls):
            y = -g * rev + self._past(self.ax[k], d, m) + g * self._past(self.ay[k], d, m)
            self._put(self.ax[k], rev)
            self._put(self.ay[k], y)
            rev = y
        echo = x + 0.32 * self._past(self.ey, self.echo_d, m)
        self._put(self.ey, echo)
        self.w = (self.w + m) % self.n
        return x + amount * (0.55 * rev + 0.35 * (echo - x))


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


class Engine:
    def __init__(self, emit):
        self.emit = emit
        self.stream = None
        self.lock = threading.Lock()
        self.cfg = {"monitor": False, "echo": 0.3, "vol": 1.0}
        self.rec = None
        self.recq = queue.Queue()
        self.hist = np.zeros(4096, np.float32)  # the last samples, for the meter and the pitch
        self.peak = 0.0
        self.sr = 48000
        self.fx = None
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
        try:
            default = sd.default.device[0]
        except Exception:
            default = None
        return {"available": bool(out), "devices": out, "default": default, "asio": "SD_ENABLE_ASIO" in os.environ}

    # ---------- running ----------
    def start(self, device=None, channels=None, monitor=False, echo=0.3, vol=1.0):
        if sd is None:
            raise RuntimeError(ERROR or "no audio library")
        self.stop()
        din = sd.query_devices(device if device is not None else sd.default.device[0], "input")
        dev_in = din["index"]
        api = sd.query_hostapis(din["hostapi"])
        # the output: on ASIO the same device (its outputs), otherwise the system's default output on the same API
        if "ASIO" in api["name"]:
            dev_out = dev_in
        else:
            dev_out = api.get("default_output_device", -1)
            if dev_out is None or dev_out < 0:
                dev_out = sd.default.device[1]
        nin = din["max_input_channels"]
        chans = [c for c in (channels or [0]) if 0 <= c < nin] or [0]
        self.chans = chans
        self.sr = int(din["default_samplerate"] or 48000)
        self.fx = Effects(self.sr)
        self.cfg.update(monitor=bool(monitor), echo=float(echo), vol=float(vol))
        nout = min(2, max(1, sd.query_devices(dev_out)["max_output_channels"]))

        def cb(indata, outdata, frames, t, status):
            x = indata[:, chans].mean(1).astype(np.float32) * self.cfg["vol"]
            y = self.fx.process(x, self.cfg["echo"])
            np.clip(y, -1, 1, out=y)
            if self.cfg["monitor"]:
                outdata[:] = y[:, None]
            else:
                outdata.fill(0)
            self.hist = np.concatenate([self.hist[frames:], x]) if frames < len(self.hist) else x[-len(self.hist):]
            self.peak = max(self.peak * 0.85, float(np.abs(x).max()) if frames else 0.0)
            if self.rec is not None:
                self.recq.put(y.copy())
        extra = None
        if "WASAPI" in api["name"] and hasattr(sd, "WasapiSettings"):
            ws = sd.WasapiSettings(auto_convert=True)  # the microphone and the speakers can run at different rates
            extra = (ws, ws)
        try:
            self.stream = sd.Stream(device=(dev_in, dev_out), samplerate=self.sr, blocksize=BLOCK, latency="low",
                                    channels=(nin, nout), dtype="float32", callback=cb, **({"extra_settings": extra} if extra else {}))
            self.monitor_ok = True
        except Exception as e:  # the output won't open with the microphone: the microphone alone (no hearing yourself)
            print("audio engine: output with the input failed, input alone:", e)

            def cb_in(indata, frames, t, status):
                cb(indata, np.zeros((frames, 1), np.float32), frames, t, status)
            self.stream = sd.InputStream(device=dev_in, samplerate=self.sr, blocksize=BLOCK, latency="low", channels=nin,
                                         dtype="float32", callback=cb_in, **({"extra_settings": extra[0]} if extra else {}))
            self.monitor_ok = False
        self.stream.start()
        self.running = True
        self.watch = threading.Thread(target=self._report, daemon=True)
        self.watch.start()
        lat = self.stream.latency
        lin, lout = (lat, 0.0) if not isinstance(lat, (tuple, list)) else lat
        return {"rate": self.sr, "in": lin, "out": lout, "device": din["name"], "channels": nin, "monitor": self.monitor_ok}

    def set(self, monitor=None, echo=None, vol=None):
        for k, v in (("monitor", monitor), ("echo", echo), ("vol", vol)):
            if v is not None:
                self.cfg[k] = bool(v) if k == "monitor" else float(v)
        return True

    def stop(self):
        self.running = False
        if self.rec is not None:
            self.record_stop()
        s, self.stream = self.stream, None
        if s:
            try:
                s.stop()
                s.close()
            except Exception:
                pass

    def _report(self):
        """The level and the note sung, about 30 times a second, while the microphone is on."""
        while self.running and self.stream:
            x = self.hist[-2048:]
            self.emit("mic", level=round(self.peak, 3), pitch=round(yin(x, self.sr), 2))
            time.sleep(1 / 30)

    # ---------- takes ----------
    def record_start(self, path):
        while not self.recq.empty():
            self.recq.get_nowait()
        w = wave.open(str(path), "wb")
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(self.sr)
        self.rec = {"wave": w, "path": str(path), "frames": 0, "t0": time.monotonic()}

        def writer(r):
            while self.rec is r or not self.recq.empty():
                try:
                    y = self.recq.get(timeout=0.1)
                except queue.Empty:
                    continue
                r["wave"].writeframes((np.clip(y, -1, 1) * 32767).astype("<i2").tobytes())
                r["frames"] += len(y)
            r["wave"].close()
            r["done"] = True
        self.rec["thread"] = threading.Thread(target=writer, args=(self.rec,), daemon=True)
        self.rec["thread"].start()
        lat = self.stream.latency if self.stream else 0
        return {"in": lat[0] if isinstance(lat, (tuple, list)) else lat}

    def record_stop(self):
        r, self.rec = self.rec, None
        if not r:
            return None
        r["thread"].join(timeout=3)
        return {"path": r["path"], "duration": r["frames"] / self.sr}
