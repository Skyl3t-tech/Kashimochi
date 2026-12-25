"""Speech recognition and ONNX models on a computer, behind plat.base's Transcriber and OnnxSession: faster-whisper
(CTranslate2, CUDA when it is set up) and onnxruntime (CPU, or its CUDA build from Settings › graphics card). The same
settings as 1.10 (beam size 5, word times, no VAD, the separation's graph-optimisation rule). Engines are imported when
a model is opened, never at import, so this file loads anywhere."""
import os
import sys
from pathlib import Path

from .base import ML, NotAvailable, OnnxSession, Segment, Transcriber, Transcript, Word

# 1.10's decoding settings, tuned on V's songs (spec §2: desktop stays on faster-whisper for 2.0)
WHISPER = dict(beam_size=5, word_timestamps=True, vad_filter=False, condition_on_previous_text=False,
               hallucination_silence_threshold=2.0, no_speech_threshold=0.6, temperature=[0.0, 0.2, 0.4])


class WhisperTranscriber(Transcriber):
    def __init__(self, path, device="cpu", threads=0):
        from faster_whisper import WhisperModel
        threads = int(threads or os.environ.get("LYRICARDS_THREADS") or os.cpu_count() or 4)
        if device == "auto":
            device = "cuda" if _cuda() else "cpu"
        try:
            self.model = WhisperModel(str(path), device=device, compute_type="float16" if device == "cuda" else "int8",
                                      cpu_threads=threads)
        except Exception as e:
            if device != "cuda":
                raise
            print(f"graphics card failed ({e}), using the processor", flush=True)
            device = "cpu"
            self.model = WhisperModel(str(path), device="cpu", compute_type="int8", cpu_threads=threads)
        self.device, self.duration = device, 0.0

    def transcribe(self, audio, lang, *, on_segment=None, ctx=None, offset=0.0, prompt=None):
        """audio: 16 kHz mono samples (or a file). on_segment(segment, song_duration) after each segment.
        offset: seconds already done (a song interrupted earlier carries on from there)."""
        segments, info = self.model.transcribe(
            audio, language=None if lang in (None, "", "auto") else lang, initial_prompt=prompt, **WHISPER,
            **({"clip_timestamps": f"{offset:.2f}"} if offset else {}))
        self.duration = info.duration or 1
        out = Transcript(info.language, float(getattr(info, "language_probability", 0.0) or 0.0), [])
        for seg in segments:
            if ctx is not None:
                ctx.check()
            s = Segment(seg.text, seg.start, seg.end, [Word(w.word, w.start, w.end, w.probability) for w in seg.words or []])
            out.segments.append(s)
            if on_segment:
                on_segment(s, self.duration)
        return out

    def detect_language(self, audio):
        return self.model.detect_language(audio)

    def close(self):
        self.model = None


def _cuda():
    try:
        import ctranslate2
        return ctranslate2.get_cuda_device_count() > 0
    except Exception:
        return False


class OrtSession(OnnxSession):
    def __init__(self, sess):
        self.sess = sess

    def run(self, feeds, outputs=None):
        if self.sess is None:
            raise RuntimeError("this model was closed")
        return self.sess.run(outputs, feeds)

    def inputs(self):
        return [i.name for i in self.sess.get_inputs()]

    def outputs(self):
        return [o.name for o in self.sess.get_outputs()]

    def metadata(self):
        return dict(self.sess.get_modelmeta().custom_metadata_map)

    def on_gpu(self):
        return self.sess.get_providers()[0] == "CUDAExecutionProvider"

    def close(self):
        self.sess = None


def onnxruntime(device, gpu_libs=None):
    """The graphics-card build of onnxruntime when it was set up (Settings › Transcription › graphics card) and the
    device isn't "cpu", otherwise the regular one. -> (module, providers)."""
    gpu_ort = Path(gpu_libs) / "ort" if gpu_libs else None
    if device != "cpu" and gpu_ort and (gpu_ort / "onnxruntime").exists():
        for bin_dir in Path(gpu_libs).glob("nvidia/*/bin"):
            if hasattr(os, "add_dll_directory"):
                os.add_dll_directory(str(bin_dir))
            os.environ["PATH"] = str(bin_dir) + os.pathsep + os.environ.get("PATH", "")
        if str(gpu_ort) not in sys.path:
            sys.path.insert(0, str(gpu_ort))
    import onnxruntime as ort
    if device != "cpu" and "CUDAExecutionProvider" in ort.get_available_providers():
        return ort, ["CUDAExecutionProvider", "CPUExecutionProvider"]
    return ort, ["CPUExecutionProvider"]


class DesktopML(ML):
    def __init__(self, paths=None):
        self.paths = paths

    def transcriber(self, model, device="auto", threads=0):
        """model: a folder holding a CTranslate2 Whisper model (transcribe.py downloads it first)."""
        if not Path(model).is_dir():
            raise NotAvailable(f"The speech model {Path(model).name} isn't downloaded yet.")
        return WhisperTranscriber(model, device, threads)

    def onnx(self, model, *, device="cpu", threads=0, optimize=False, quiet=True):
        """optimize: onnxruntime's graph optimisations (all of them, its default) or none. On the processor the vocals
        model must load without them (with them it needs over 7 GB); on the graphics card it uses all of them, and if
        the card turns out unusable the model is loaded again for the processor without them. quiet: only errors in
        the log (the aligner and OCR); the separation keeps onnxruntime's warnings, as in 1.10."""
        gpu_libs = self.paths.ROOT / "gpu" if self.paths is not None else None
        ort, providers = onnxruntime(device, gpu_libs) if device != "cpu" else onnxruntime("cpu")
        level = ort.GraphOptimizationLevel

        def options(opt):
            o = ort.SessionOptions()
            if quiet:
                o.log_severity_level = 3
            o.graph_optimization_level = level.ORT_ENABLE_ALL if opt else level.ORT_DISABLE_ALL
            if threads:
                o.intra_op_num_threads = int(threads)
            return o
        if providers[0] == "CUDAExecutionProvider":
            sess = ort.InferenceSession(str(model), sess_options=options(True), providers=providers)
            if sess.get_providers()[0] == "CUDAExecutionProvider":
                return OrtSession(sess)
            del sess  # the graphics card wasn't usable after all: load it again for the processor
            return OrtSession(ort.InferenceSession(str(model), sess_options=options(False), providers=["CPUExecutionProvider"]))
        return OrtSession(ort.InferenceSession(str(model), sess_options=options(optimize), providers=["CPUExecutionProvider"]))

    def whisper_models(self):
        return ["turbo", "large-v3", "medium", "small"] if _cuda() else ["turbo", "small", "medium", "large-v3"]
