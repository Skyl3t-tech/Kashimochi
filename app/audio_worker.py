"""The microphone's real-time process (App Framework §3.3, tier P0). Started by audio_engine.Engine.

Nothing else runs here: no web server, no jobs, no files, so the sound card's callback never waits for the rest of
the app. The callback only copies: the chosen input channels, the echo and room for hearing yourself, the output,
and the voice into two rings in shared memory (raw, for the meter and the pitch; with effects, for takes). Its
buffers are made once, before the stream starts.

Commands arrive as JSON lines on stdin, answers go out as JSON lines on stdout:
    {"cmd": "start", "device": .., "chans": [..], "monitor": .., "echo": .., "vol": .., "shm": name, "ring": n}
    {"cmd": "set", "monitor": .., "echo": .., "vol": .., "ping_floor": ..}
    {"cmd": "stop"}
The round-trip measure is asked through the shared memory (header slot 4 = 1): a click goes out, and the frames
until the microphone hears it come back in slot 5 (ping_floor: the quietest click listened for; lower when headphones
are held to the microphone). The process ends when stdin closes (the app quit).

The callbacks make no new arrays (F38): every buffer they use, the click measure's and the two streams' resampling
included, is made once when the stream opens.
Provenance: tobi-engine 0.72.0, tobi_engine/audio_worker.py lines 87–108 (_resample), 122–127 (the device list read again), 179 and 211–235 (the click measure's buffers, ping_floor), 300–305 and 344–346 (the resampling's buffers), 498–501 (set ping_floor), written by V; published under this repo's GPL-3.0 on 2026-12-19 (F38 "publish")
"""
import json
import os
import sys
import time
from multiprocessing import shared_memory

import numpy as np

try:
    import sounddevice as sd
except Exception as e:  # reported by the first command
    sd, SD_ERROR = None, str(e)

BLOCK = 256
MAXF = 4096  # the most frames a callback may bring (BLOCK is asked for; some drivers send more)
# shared memory layout (audio_engine.py reads it the same way)
HDR = 8      # int64: 0 frames written, 1 input overflows, 2 output underflows, 3 callbacks, 4 ping state, 5 ping frames,
             # 6 ping: ms of listening to the room before the click, 7 (two streams) frames waiting between them
STATS = 4    # float64: 0 slowest callback (s), 1 total callback time (s)


def layout(buf, ring):
    hdr = np.ndarray(HDR, np.int64, buf, 0)
    st = np.ndarray(STATS, np.float64, buf, HDR * 8)
    off = HDR * 8 + STATS * 8
    raw = np.ndarray(ring, np.float32, buf, off)
    wet = np.ndarray(ring, np.float32, buf, off + ring * 4)
    return hdr, st, raw, wet


def shm_size(ring):
    return HDR * 8 + STATS * 8 + ring * 8


class Effects:
    """Echo (a delay that repeats) and a small room (Schroeder: 4 combs, 2 all-passes), one block at a time, into
    buffers made once. Every delay is longer than a block, so each block is worked out at once from what came before."""

    def __init__(self, sr):
        s = sr / 44100
        self.combs = [(int(d * s), g) for d, g in ((1557, 0.80), (1617, 0.79), (1491, 0.81), (1422, 0.82))]
        self.alls = [(int(d * s), 0.5) for d in (556, 441)]
        self.echo_d = int(0.28 * sr)
        n = max(max(d for d, _ in self.combs), self.echo_d) + 4 * MAXF + 8
        self.cy = [np.zeros(n, np.float32) for _ in self.combs]
        self.ax = [np.zeros(n, np.float32) for _ in self.alls]
        self.ay = [np.zeros(n, np.float32) for _ in self.alls]
        self.ey = np.zeros(n, np.float32)
        self.n, self.w = n, 0
        self.rev, self.y, self.p, self.q, self.e = (np.zeros(MAXF, np.float32) for _ in range(5))

    def _past(self, ring, d, m, dst):
        i = (self.w - d) % self.n
        if i + m <= self.n:
            dst[:m] = ring[i:i + m]
        else:
            k = self.n - i
            dst[:k] = ring[i:]
            dst[k:m] = ring[:m - k]
        return dst[:m]

    def _put(self, ring, x):
        i, m = self.w, len(x)
        if i + m <= self.n:
            ring[i:i + m] = x
        else:
            k = self.n - i
            ring[i:] = x[:k]
            ring[:m - k] = x[k:]

    def process(self, x, amount, out):
        m = len(x)
        rev, y, p, q, e = self.rev[:m], self.y[:m], self.p, self.q, self.e[:m]
        rev.fill(0)
        for k, (d, g) in enumerate(self.combs):
            past = self._past(self.cy[k], d, m, p)
            np.multiply(past, g, out=y)
            y += x
            self._put(self.cy[k], y)
            rev += y
        rev *= 0.25 * 0.18
        for k, (d, g) in enumerate(self.alls):
            pa = self._past(self.ax[k], d, m, p)
            pb = self._past(self.ay[k], d, m, q)
            np.multiply(pb, g, out=y)
            y += pa
            np.multiply(rev, -g, out=pb)
            y += pb
            self._put(self.ax[k], rev)
            self._put(self.ay[k], y)
            rev[:] = y
        past = self._past(self.ey, self.echo_d, m, p)
        np.multiply(past, 0.32, out=e)
        e += x
        self._put(self.ey, e)
        self.w = (self.w + m) % self.n
        # out = x + amount * (0.55 * rev + 0.35 * (echo - x))
        e -= x
        e *= 0.35
        rev *= 0.55
        rev += e
        rev *= amount
        np.add(x, rev, out=out)
        return out


def _priority():
    """Above the rest of the computer's programs, so the sound card's callback runs on time."""
    try:
        if os.name == "nt":
            import ctypes
            k = ctypes.windll.kernel32
            k.SetPriorityClass(k.GetCurrentProcess(), 0x80)  # HIGH_PRIORITY_CLASS
        else:
            os.nice(-5)
    except Exception:
        pass


def _mmcss():
    """Windows: the callback thread joins the "Pro Audio" scheduling class (as audio programs do)."""
    try:
        import ctypes
        task = ctypes.c_ulong(0)
        ctypes.windll.avrt.AvSetMmThreadCharacteristicsW("Pro Audio", ctypes.byref(task))
    except Exception:
        pass


def say(**msg):
    sys.stdout.write(json.dumps(msg) + "\n")
    sys.stdout.flush()


def _resample(mon, r, step, frames, idx, pb, flb, frb, fb32, i0b, i1b, a0b, a1b, vb):
    """frames samples read from the ring mon from position r, step apart (linear), into vb; no new arrays."""
    p, fl, fr = pb[:frames], flb[:frames], frb[:frames]
    np.multiply(idx[:frames], step, out=p)
    p += r
    np.floor(p, out=fl)
    np.subtract(p, fl, out=fr)
    f = fb32[:frames]
    f[:] = fr
    i0, i1 = i0b[:frames], i1b[:frames]
    i0[:] = fl
    M = len(mon)
    np.add(i0, 1, out=i1)
    np.remainder(i0, M, out=i0)
    np.remainder(i1, M, out=i1)
    a0, a1, v = a0b[:frames], a1b[:frames], vb[:frames]
    mon.take(i0, out=a0)
    mon.take(i1, out=a1)
    np.subtract(a1, a0, out=v)
    v *= f
    v += a0
    return v


class Worker:
    def __init__(self):
        self.stream = None
        self.streams = []  # Windows: the microphone's and the speakers' streams (see start)
        self.shm = None
        self.cfg = {"monitor": False, "echo": 0.3, "vol": 1.0, "ping_floor": 0.01}

    def start(self, c):
        self.stop()
        if not c.get("out_name"):  # Windows' default output, read again: it may have changed since this process began
            try:
                sd._terminate()
                sd._initialize()
            except Exception as e:  # (private calls of sounddevice; the old list then)
                print(f"audio worker: device list not refreshed: {e}", file=sys.stderr)
        self.shm = shared_memory.SharedMemory(name=c["shm"])
        if os.name != "nt":  # the app owns the block: this process mustn't remove it when it ends
            try:
                from multiprocessing import resource_tracker
                resource_tracker.unregister(self.shm._name, "shared_memory")
            except Exception:
                pass
        ring = int(c["ring"])
        hdr, st, raw, wet = layout(self.shm.buf, ring)
        din = sd.query_devices(c["device"] if c.get("device") is not None else sd.default.device[0], "input")
        dev_in = din["index"]
        api = sd.query_hostapis(din["hostapi"])
        if "ASIO" in api["name"]:
            dev_out = dev_in
        else:
            dev_out = api.get("default_output_device", -1)
            if dev_out is None or dev_out < 0:
                dev_out = sd.default.device[1]
            if c.get("out_name"):  # hearing yourself through another output than Windows' default (by name: numbers move)
                # "name|host API"; the same host API as the microphone, or an ASIO output (two streams only)
                name, _, oapi = c["out_name"].partition("|")
                for i, d in enumerate(sd.query_devices()):
                    a = sd.query_hostapis(d["hostapi"])["name"]
                    if d["name"] == name and d["max_output_channels"] > 0 and (a == oapi if oapi else d["hostapi"] == din["hostapi"]):
                        dev_out = i
                        break
                else:
                    print(f"audio worker: output {c['out_name']!r} not found, Windows' default instead", file=sys.stderr)
        nin = din["max_input_channels"]
        chans = [ch for ch in (c.get("chans") or [0]) if 0 <= ch < nin] or [0]
        sr = int(din["default_samplerate"] or 48000)
        fx = Effects(sr)
        self.cfg.update(monitor=bool(c.get("monitor")), echo=float(c.get("echo", 0.3)), vol=float(c.get("vol", 1.0)))
        nout = min(2, max(1, sd.query_devices(dev_out)["max_output_channels"]))
        cfg = self.cfg
        xb, yb = np.zeros(MAXF, np.float32), np.zeros(MAXF, np.float32)
        ab, hitb = np.zeros(MAXF, np.float32), np.zeros(MAXF, bool)  # the click measure's level and "heard" mask
        c0, rest, inv = chans[0], chans[1:], 1.0 / len(chans)
        ping = {"noise": 0.0, "count": 0, "at": 0, "sent": 0}
        # the click: 12 ms of a 1 kHz tone at full level (easier for a microphone to pick up from the speakers than a tick)
        click = np.sin(2 * np.pi * 1000 * np.arange(int(sr * 0.012)) / sr).astype(np.float32)
        perf = time.perf_counter
        first = [True]

        def put(r, x, w):
            i, m = w % ring, len(x)
            if i + m <= ring:
                r[i:i + m] = x
            else:
                k = ring - i
                r[i:] = x[:k]
                r[:m - k] = x[k:]

        def core(indata, frames, status):
            """The voice in: channels, effects, rings, the round-trip listening. -> the sound to hear (y)."""
            x, y = xb[:frames], yb[:frames]
            x[:] = indata[:, c0]
            for ch in rest:
                x += indata[:, ch]
            if rest:
                x *= inv
            x *= cfg["vol"]
            fx.process(x, cfg["echo"], y)
            np.clip(y, -1, 1, out=y)
            w = int(hdr[0])
            # the round-trip measure (ping): listen to the room (hdr[6] ms), a click out, then wait for it to come in
            s = hdr[4]
            if s == 1:
                listen = sr * max(300, int(hdr[6])) / 1000
                if ping["count"] == 0:
                    ping["noise"] = 0.0
                if ping["count"] >= listen - sr * 0.2:  # the room's level over the last 0.2 s (the last click has died out)
                    ping["noise"] = max(ping["noise"], float(np.abs(x, out=ab[:frames]).max()))
                ping["count"] += frames
                if ping["count"] >= listen:
                    ping["at"], ping["count"], ping["sent"] = w, 0, 0
                    hdr[4] = s = 2
            elif s == 2:
                thr = max(cfg["ping_floor"], ping["noise"] * 3)  # (quieter with headphones held to the microphone)
                hit = np.greater(np.abs(x, out=ab[:frames]), thr, out=hitb[:frames])
                first_hit = int(hit.argmax()) if hit.any() else -1
                if first_hit >= 0 and w + first_hit > ping["at"]:
                    hdr[5] = w + first_hit - ping["at"]
                    hdr[4] = 3
                    ping["count"] = 0
                else:
                    ping["count"] += frames
                    if ping["count"] > sr:  # nothing heard within a second
                        hdr[5] = -1
                        hdr[4] = 3
                        ping["count"] = 0
            put(raw, x, w)
            put(wet, y, w)
            hdr[0] = w + frames
            hdr[3] += 1
            if status and status.input_overflow:
                hdr[1] += 1
            return y

        def click_out(outdata, frames):
            """The round-trip click, over as many blocks as it takes (once the room has been listened to)."""
            if hdr[4] == 2 and ping["sent"] < len(click):
                k = min(frames, len(click) - ping["sent"])
                for ch in range(outdata.shape[1]):
                    outdata[:k, ch] = click[ping["sent"]:ping["sent"] + k]
                ping["sent"] += k

        def timed(t0):
            d = perf() - t0
            st[1] += d
            if d > st[0]:
                st[0] = d

        def first_call():
            if first[0]:
                first[0] = False
                if os.name == "nt":
                    _mmcss()

        def cb(indata, outdata, frames, t, status):
            t0 = perf()
            first_call()
            if frames > MAXF:  # a driver sending more than asked: silence rather than a slow callback
                outdata.fill(0)
                return
            y = core(indata, frames, status)
            if cfg["monitor"]:
                for k in range(outdata.shape[1]):
                    outdata[:, k] = y
            else:
                outdata.fill(0)
            click_out(outdata, frames)
            if status and status.output_underflow:
                hdr[2] += 1
            timed(t0)

        if "WASAPI" in api["name"] and c.get("split", True):
            # Windows: the microphone and the speakers in two streams, each at its own rate, the voice passed from one
            # to the other through a small ring (resampled, and kept a few ms deep). One stream for two devices makes
            # Windows convert and buffer between them (180 ms heard on a USB microphone); apart, each runs as fast as
            # it can, and the microphone can be the app's alone (exclusive) at its own rate.
            try:
                out_sr = int(sd.query_devices(dev_out)["default_samplerate"] or 48000)
                click = np.sin(2 * np.pi * 1000 * np.arange(int(out_sr * 0.012)) / out_sr).astype(np.float32)
                mon = np.zeros(1 << 15, np.float32)
                M = len(mon)
                pos = {"w": 0, "r": 0.0, "inmax": BLOCK, "outmax": 0}
                ratio0 = sr / out_sr  # microphone samples per speaker sample
                # the resampling's buffers, made once
                idx = np.arange(MAXF, dtype=np.float64)
                pb, flb, frb = np.zeros(MAXF), np.zeros(MAXF), np.zeros(MAXF)
                fb32, i0b, i1b = np.zeros(MAXF, np.float32), np.zeros(MAXF, np.int64), np.zeros(MAXF, np.int64)
                a0b, a1b, vb = np.zeros(MAXF, np.float32), np.zeros(MAXF, np.float32), np.zeros(MAXF, np.float32)

                def cb_in(indata, frames, t, status):
                    t0 = perf()
                    first_call()
                    if frames > MAXF:
                        return
                    y = core(indata, frames, status)
                    w = pos["w"]
                    i = w % M
                    if i + frames <= M:
                        mon[i:i + frames] = y
                    else:
                        k = M - i
                        mon[i:] = y[:k]
                        mon[:frames - k] = y[k:]
                    pos["w"] = w + frames
                    if frames > pos["inmax"]:
                        pos["inmax"] = frames
                    timed(t0)

                def cb_out(outdata, frames, t, status):
                    first_call()
                    if frames > MAXF:
                        outdata.fill(0)
                        return
                    if frames > pos["outmax"]:
                        pos["outmax"] = frames
                    w, r = pos["w"], pos["r"]
                    # how deep the ring is kept: one microphone block and one speaker block, and a little more
                    target = pos["inmax"] + pos["outmax"] * ratio0 + 48
                    if w - r > target * 3 or not cfg["monitor"]:  # too far behind (or not listening): catch up
                        r = max(r, w - target)
                    fill = w - r
                    if not cfg["monitor"] or fill < frames * ratio0 * 1.01 + 2:
                        outdata.fill(0)
                        if cfg["monitor"] and w:
                            hdr[2] += 1
                    else:
                        # a little faster or slower (at most 0.5%) to keep the ring at its depth: the two clocks drift
                        step = ratio0 * (1 + max(-0.005, min(0.005, (fill - target) / (target * 8))))
                        v = _resample(mon, r, step, frames, idx, pb, flb, frb, fb32, i0b, i1b, a0b, a1b, vb)
                        for k in range(outdata.shape[1]):
                            outdata[:, k] = v
                        r += frames * step
                    pos["r"] = r
                    hdr[7] = int(w - r)
                    click_out(outdata, frames)

                exclusive = False
                ins = None
                if c.get("exclusive"):
                    # the microphone for this app alone: no Windows mixer in the way. A microphone takes only the
                    # formats it has (a USB one is often 16-bit at 48 or 44.1 kHz), so those are tried in turn.
                    scale = {"float32": None, "int16": 1 / 32768, "int32": 1 / 2147483648}
                    fb = np.zeros((MAXF, nin), np.float32)
                    tries = [(r, d, n) for r in dict.fromkeys((sr, 48000, 44100, 96000)) for d in ("float32", "int16", "int32")
                             for n in dict.fromkeys((nin, 1, 2))]
                    fails = []
                    for rate, dt, n in tries:
                        try:
                            k = scale[dt]

                            def cb_conv(indata, frames, t, status, k=k, n=n):
                                # to float, and to as many channels as the shared microphone had (the same voice)
                                if frames > MAXF:
                                    return
                                f = fb[:frames]
                                m = min(n, nin)
                                if k is None:
                                    f[:, :m] = indata[:, :m]
                                else:
                                    np.multiply(indata[:, :m], k, out=f[:, :m], casting="unsafe")
                                if m < nin:
                                    f[:, m:] = f[:, :1]
                                cb_in(f, frames, t, status)
                            sr, fx = rate, Effects(rate)
                            ratio0 = sr / out_sr
                            ins = sd.InputStream(device=dev_in, samplerate=rate, blocksize=BLOCK, latency="low", channels=n,
                                                 dtype=dt, callback=cb_in if (k is None and n == nin) else cb_conv,
                                                 extra_settings=sd.WasapiSettings(exclusive=True))
                            exclusive = True
                            print(f"audio worker: exclusive microphone at {rate} Hz, {dt}, {n} channel(s)", file=sys.stderr)
                            break
                        except Exception as e:
                            fails.append(f"{rate}/{dt}/{n}ch: {e}")
                    if not exclusive:
                        print("audio worker: exclusive microphone refused in every format (Windows Sound settings ›"
                              " Recording › the microphone › Properties › Advanced: 'Allow applications to take exclusive"
                              " control' must be on): " + " | ".join(dict.fromkeys(fails)), file=sys.stderr)
                    if not exclusive:
                        sr, fx = int(din["default_samplerate"] or 48000), Effects(int(din["default_samplerate"] or 48000))
                        ratio0 = sr / out_sr
                if ins is None:
                    ins = sd.InputStream(device=dev_in, samplerate=sr, blocksize=BLOCK, latency="low", channels=nin,
                                         dtype="float32", callback=cb_in)
                self.streams.append(ins)
                outs = sd.OutputStream(device=dev_out, samplerate=out_sr, blocksize=0, latency="low", channels=nout,
                                       dtype="float32", callback=cb_out)
                self.streams.append(outs)
                ins.start()
                outs.start()
                self.stream = ins
                depth = (BLOCK + 48) / sr + 0.010  # the ring (with a 10 ms speaker block, Windows' shared period)
                return {"rate": sr, "in": ins.latency, "out": outs.latency + depth, "block": BLOCK / sr, "device": din["name"],
                        "channels": nin, "monitor": True, "pid": os.getpid(), "exclusive": exclusive, "split": True,
                        "out_rate": out_sr, "out_device": sd.query_devices(dev_out)["name"]}
            except Exception as e:
                print("audio worker: separate streams failed, one stream for both:", e, file=sys.stderr)
                self.stop_streams()
                sr = int(din["default_samplerate"] or 48000)
                fx = Effects(sr)
                click = np.sin(2 * np.pi * 1000 * np.arange(int(sr * 0.012)) / sr).astype(np.float32)
        extra, exclusive = None, False
        if "WASAPI" in api["name"] and hasattr(sd, "WasapiSettings"):
            ws = sd.WasapiSettings(auto_convert=True)  # the microphone and the speakers can run at different rates
            extra = (ws, ws)
        try:
            self.stream = None
            if extra and c.get("exclusive"):
                # the microphone for this app alone (no Windows mixer, no rate conversion): much less delay on USB
                # microphones; the speakers stay shared, since the window plays the music through them. The stream
                # runs at one rate for both, so the speakers' rate is tried first (a microphone often has both)
                out_sr = int(sd.query_devices(dev_out)["default_samplerate"] or sr)
                for rate in dict.fromkeys((out_sr, sr)):
                    try:
                        sr, fx = rate, Effects(rate)
                        click = np.sin(2 * np.pi * 1000 * np.arange(int(rate * 0.012)) / rate).astype(np.float32)
                        self.stream = sd.Stream(device=(dev_in, dev_out), samplerate=rate, blocksize=BLOCK, latency="low",
                                                channels=(nin, nout), dtype="float32", callback=cb,
                                                extra_settings=(sd.WasapiSettings(exclusive=True), extra[1]))
                        exclusive = True
                        break
                    except Exception as e:
                        print(f"audio worker: exclusive microphone refused at {rate} Hz:", e, file=sys.stderr)
                if not exclusive:
                    sr = int(din["default_samplerate"] or 48000)
                    fx = Effects(sr)
                    click = np.sin(2 * np.pi * 1000 * np.arange(int(sr * 0.012)) / sr).astype(np.float32)
            if self.stream is None:
                self.stream = sd.Stream(device=(dev_in, dev_out), samplerate=sr, blocksize=BLOCK, latency="low",
                                        channels=(nin, nout), dtype="float32", callback=cb,
                                        **({"extra_settings": extra} if extra else {}))
            monitor_ok = True
        except Exception as e:  # the output won't open with the microphone: the microphone alone (no hearing yourself)
            print("audio worker: output with the input failed, input alone:", e, file=sys.stderr)
            zero = np.zeros((MAXF, 1), np.float32)

            def cb_in(indata, frames, t, status):
                cb(indata, zero[:frames], frames, t, status)
            self.stream = sd.InputStream(device=dev_in, samplerate=sr, blocksize=BLOCK, latency="low", channels=nin,
                                         dtype="float32", callback=cb_in, **({"extra_settings": extra[0]} if extra else {}))
            monitor_ok = False
        self.stream.start()
        lat = self.stream.latency
        lin, lout = (lat, 0.0) if not isinstance(lat, (tuple, list)) else lat
        return {"rate": sr, "in": lin, "out": lout, "block": BLOCK / sr, "device": din["name"], "channels": nin,
                "monitor": monitor_ok, "pid": os.getpid(), "exclusive": exclusive}

    def stop_streams(self):
        streams, self.streams, self.stream = self.streams + [self.stream], [], None
        for s in dict.fromkeys(x for x in streams if x):
            try:
                s.stop()
                s.close()
            except Exception:
                pass

    def stop(self):
        self.stop_streams()
        if self.shm:
            self.shm.close()
            self.shm = None


def main():
    _priority()
    w = Worker()
    for line in sys.stdin:
        try:
            c = json.loads(line)
            cmd = c.get("cmd")
            if sd is None:
                raise RuntimeError(SD_ERROR)
            if cmd == "start":
                say(ok=True, result=w.start(c))
            elif cmd == "set":
                for k in ("monitor", "echo", "vol"):
                    if c.get(k) is not None:
                        w.cfg[k] = bool(c[k]) if k == "monitor" else float(c[k])
                if c.get("ping_floor") is not None:  # the quietest click the round-trip measure listens for
                    w.cfg["ping_floor"] = min(0.05, max(0.0005, float(c["ping_floor"])))
                say(ok=True, result=True)
            elif cmd == "stop":
                w.stop()
                say(ok=True, result=True)
            else:
                say(ok=False, error=f"unknown command {cmd}")
        except Exception as e:
            say(ok=False, error=str(e))
    w.stop()


if __name__ == "__main__":
    main()
