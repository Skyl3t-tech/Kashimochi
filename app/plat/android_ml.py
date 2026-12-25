"""Android: speech recognition and ONNX models behind plat.base's Transcriber and OnnxSession (spec §2 "the seams").

- Whisper: sherpa-onnx 2.0.3 (the CI-patched wheel whose own onnxruntime is renamed libonnxrt_sher.so, proof notes),
  int8 models from sherpa-onnx's "asr-models" release, downloaded at first use and checked against the SHA-256 and
  size the build wrote into whisper_models.json (GitHub's own digests, read by the Android workflow). sherpa decodes
  one 30-second window per call, so the windows are walked here, OpenAI-style: the next window starts where the last
  complete sentence ended (the proof's decode_seek, which fixed whisper-base stopping at 18 s).
  Word times: these models have no attention outputs, so each segment's words share its time by their length
  (core/timing.py spread); once the song has a karaoke version, the timing model times them on the voice (as on a computer).
- ONNX: onnxruntime-android 1.32.0 through Chaquopy's Java bridge, arrays crossing as direct buffers (the proof's
  Separate job: CPU, 4 threads, graph optimisations off, same checksum as the computer).

Every Android-only import (sherpa_onnx, java) is inside a function: the file loads on a computer and the parts that
don't need the phone are tested there (tests/test_android.py).
"""
import gc
import json
import os
import re
import tarfile
import threading
from pathlib import Path

from core.timing import SPREAD_P

from .base import NotAvailable, OnnxSession, Segment, Transcriber, Transcript, Word

SR = 16000
WINDOW = 30 * SR
# the app's names for the speech models -> sherpa-onnx's archive names
SHERPA_NAMES = {"turbo": "turbo", "large-v3": "large-v3", "medium": "medium", "small": "small", "base": "base",
                "tiny": "tiny"}
MANIFEST = Path(__file__).with_name("whisper_models.json")  # written by the Android build (.github/workflows/android.yml)
_SHERPA, _SHERPA_LOCK = [], threading.Lock()


def sherpa():
    with _SHERPA_LOCK:
        if not _SHERPA:
            import sherpa_onnx  # the patched wheel: its onnxruntime no longer shares a name with onnxruntime-android
            _SHERPA.append(sherpa_onnx)
        return _SHERPA[0]


def manifest():
    try:
        return json.loads(MANIFEST.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def model_folder(models_dir, name, report):
    """The sherpa-onnx Whisper model `name` (the app's model names), downloaded and unpacked the first time.
    report(fraction, text, eta) as transcribe.py's say(). -> the folder (holding <n>-encoder.int8.onnx, …)."""
    from infra import fs, net
    sname = SHERPA_NAMES.get(name, name)
    folder = Path(models_dir) / f"whisper-{sname}"
    if (folder / ".complete").exists():
        return folder
    entry = manifest().get(sname)
    if not entry or not entry.get("sha256"):
        raise NotAvailable(f"The {name} speech model isn't listed in this build of the app. Pick another one in Settings.")
    archive = Path(models_dir) / f"whisper-{sname}.tar.bz2"
    label = f"Downloading the {name} speech model (only the first time)"
    report(0.0, label + "...")

    def progress(done, total):
        if total:
            report(0.27 * done / total, f"{label}: {done / 1e6:.0f} of {total / 1e6:.0f} MB")
    try:
        net.download(entry["url"], archive, sha256=entry["sha256"], size=entry.get("size"), retries=8, progress=progress)
    except net.BadDownload as e:
        raise RuntimeError(f"The speech model's download didn't match what was published ({e}). Try again later.")
    except OSError as e:
        raise RuntimeError(f"The speech model's download kept failing ({e}). Check your internet connection.")
    report(0.28, "Unpacking the speech model...")
    tmp = folder.with_name(folder.name + ".partial")
    fs.delete(tmp)
    tmp.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive, "r:bz2") as tf:
        for m in tf:
            base = os.path.basename(m.name)
            if m.isfile() and (base.endswith(".int8.onnx") or base.endswith("tokens.txt")):
                with tf.extractfile(m) as src, open(tmp / base, "wb") as dst:
                    while True:
                        b = src.read(1 << 20)
                        if not b:
                            break
                        dst.write(b)
    (tmp / ".complete").write_text(sname)
    fs.delete(folder)
    fs.move(tmp, folder)
    fs.delete(archive)
    return folder


def _files(folder):
    folder = Path(folder)
    enc = next(iter(sorted(folder.glob("*encoder.int8.onnx"))), None)
    dec = next(iter(sorted(folder.glob("*decoder.int8.onnx"))), None)
    tok = next(iter(sorted(folder.glob("*tokens.txt"))), None)
    if not (enc and dec and tok):
        raise NotAvailable(f"The speech model in {folder.name} is incomplete. Remove it in Settings and download it again.")
    return str(enc), str(dec), str(tok)


def spread_words(text, start, end, lang=""):
    """A segment's words with times shared out by their length (Whisper without attention outputs gives segment
    times only). Chinese and Japanese have no spaces: each character is a word for the timing that follows."""
    text = (text or "").strip()
    if not text:
        return []
    if lang in ("zh", "ja") or not re.search(r"\s", text) and re.search(r"[\u3040-\u30ff\u4e00-\u9fff]", text):
        pieces = [c for c in text if not c.isspace()]
        joiner = ""
    else:
        pieces = text.split()
        joiner = " "
    total = sum(len(p) for p in pieces) or 1
    out, t = [], float(start)
    span = max(0.0, float(end) - float(start))
    for i, p in enumerate(pieces):
        d = span * len(p) / total
        out.append(Word((joiner if i else " " if joiner else "") + p, round(t, 2), round(t + d, 2), SPREAD_P))
        t += d
    return out


def give_back():
    """A closed model's memory goes back to the phone now: Android's allocator otherwise keeps part of it for a while,
    on top of the next model (up to 0.9 GB kept on a Fold, 23 Dec)."""
    gc.collect()
    try:
        import ctypes
        ctypes.CDLL("libc.so").mallopt(-101, 0)  # M_PURGE (bionic's malloc.h, Android 9)
    except (OSError, AttributeError):
        pass  # not Android's libc


class SherpaTranscriber(Transcriber):
    """sherpa-onnx Whisper with the window walk. One model at a time; close() frees it (the runner's memory rule)."""
    def __init__(self, folder, threads=0):
        self.files = _files(folder)
        self.threads = int(threads or os.environ.get("LYRICARDS_THREADS") or min(4, os.cpu_count() or 4))
        self.device, self.duration = "cpu", 0.0
        self._rec, self._rec_lang = None, None

    def _recognizer(self, lang):
        lang = "" if lang in (None, "", "auto") else lang
        if self._rec is None or self._rec_lang != lang:
            self._rec = None
            give_back()
            enc, dec, tok = self.files
            self._rec = sherpa().OfflineRecognizer.from_whisper(
                encoder=enc, decoder=dec, tokens=tok, language=lang, task="transcribe", num_threads=self.threads,
                enable_segment_timestamps=True)
            self._rec_lang = lang
        return self._rec

    def _decode(self, rec, piece):
        s = rec.create_stream()
        s.accept_waveform(SR, piece)
        rec.decode_stream(s)
        r = s.result
        segs = []
        st, sd, sx = list(r.segment_timestamps or []), list(r.segment_durations or []), list(r.segment_texts or [])
        for i, a in enumerate(st):
            segs.append((float(a), float(a) + float(sd[i] if i < len(sd) else 0), sx[i] if i < len(sx) else ""))
        if not segs and (r.text or "").strip():
            segs = [(0.0, len(piece) / SR, r.text.strip())]
        return segs, (getattr(r, "lang", "") or "").strip("<|>")

    def transcribe(self, audio, lang, *, on_segment=None, ctx=None, offset=0.0, prompt=None):
        """audio: 16 kHz mono float32 samples. Walks 30-second windows; on_segment(segment, duration) after each."""
        import numpy as np
        samples = np.asarray(audio, dtype=np.float32)
        dur = len(samples) / SR
        self.duration = dur or 1
        found = "" if lang in (None, "", "auto") else lang
        out = Transcript(found, 1.0 if found else 0.0, [])
        off, rounds = float(offset or 0.0), 0
        while off < dur - 1.0 and rounds < 400:
            rounds += 1
            if ctx is not None:
                ctx.check()
            a = int(off * SR)
            piece = samples[a:a + WINDOW]
            segs, heard = self._decode(self._recognizer(found), piece)
            if not found and heard and segs:  # auto: the first window with singing decides the song's language
                found = heard
                out.lang, out.lang_prob = heard, 0.7
                segs, heard = self._decode(self._recognizer(found), piece)
            full = len(piece) >= WINDOW - SR
            last_end = 0.0
            for s0, s1, text in segs:
                if full and s1 > len(piece) / SR - 1.0 and len(segs) > 1 and s0 > 5.0:
                    break  # cut by the window's end: decoded again from its start in the next window
                if not text.strip():
                    continue
                seg = Segment(text.strip(), round(off + s0, 2), round(off + s1, 2),
                              spread_words(text, off + s0, off + s1, found))
                out.segments.append(seg)
                last_end = s1
                if on_segment:
                    on_segment(seg, self.duration)
            if not full:
                break
            off += last_end if last_end >= 1.0 else len(piece) / SR  # nothing heard (an instrumental part): next window
        return out

    def detect_language(self, audio):
        raise NotImplementedError  # the first window's language is used (transcribe(), lang "auto")

    def close(self):
        self._rec = None
        give_back()


# ---------------------------------------------------------------------------------------------------- ONNX (Java)
class BridgeSession(OnnxSession):
    """onnxruntime-android's OrtSession through Chaquopy's Java bridge. Arrays go in as direct buffers (one copy) and
    come out as bytes (one copy): never element by element. float32 and int64 inputs; float32 and int64 outputs."""
    def __init__(self, model, threads=0, optimize=False):
        from java import jclass
        self._j = {n: jclass(f"ai.onnxruntime.{n}") for n in ("OrtEnvironment", "OnnxTensor")}
        Opts = jclass("ai.onnxruntime.OrtSession$SessionOptions")
        Level = jclass("ai.onnxruntime.OrtSession$SessionOptions$OptLevel")
        self.help = jclass("tech.skyl3t.songstudy.OrtHelp")
        self.env = self._j["OrtEnvironment"].getEnvironment()
        self.opts = Opts()
        self.opts.setOptimizationLevel(Level.ALL_OPT if optimize else Level.NO_OPT)
        self.opts.setIntraOpNumThreads(int(threads or min(4, os.cpu_count() or 4)))
        self.sess = self.env.createSession(str(model), self.opts)

    def inputs(self):
        return [str(x) for x in self.sess.getInputNames().toArray()]

    def outputs(self):
        return [str(x) for x in self.sess.getOutputNames().toArray()]

    def metadata(self):
        try:
            m = self.sess.getMetadata().getCustomMetadata()
            return {str(k): str(m.get(k)) for k in m.keySet().toArray()}
        except Exception:
            return {}

    def run(self, feeds, outputs=None):
        import numpy as np
        from java import jarray, jclass
        if self.sess is None:
            raise RuntimeError("this model was closed")
        HashMap, HashSet = jclass("java.util.HashMap"), jclass("java.util.HashSet")
        made, ins = [], HashMap()
        for name, arr in feeds.items():
            arr = np.ascontiguousarray(arr)
            shape = jarray("J")([int(x) for x in arr.shape])
            if arr.dtype == np.int64:
                t = self.help.longTensor(self.env, arr.astype("<i8").tobytes(), shape)
            else:
                t = self.help.floatTensor(self.env, arr.astype("<f4").tobytes(), shape)
            made.append(t)
            ins.put(name, t)
        names = list(outputs or self.outputs())
        want = HashSet()
        for n in names:
            want.add(n)
        res = self.sess.run(ins, want)
        try:
            got = []
            for n in names:
                t = res.get(n).get()
                shape = [int(x) for x in t.getInfo().getShape()]
                kind = str(t.getInfo().type.toString())
                raw = bytes(self.help.bytesOf(t))
                # (SwiftF0's pitch comes in float64: read as float32 it was twice as long, V's log 23 Dec)
                dt = np.int64 if "INT64" in kind else np.float64 if "DOUBLE" in kind else np.float32
                got.append(np.frombuffer(raw, dtype=dt).reshape(shape).copy())
            return got
        finally:
            res.close()
            for t in made:
                t.close()

    def close(self):
        if self.sess is not None:
            self.sess.close()
            self.opts.close()
        self.sess = None
        give_back()
