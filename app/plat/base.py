"""The platform layer's interfaces (spec-rebuild §2, design-r2-platform §2). Shared code asks these, never an engine or
an operating-system detail directly; plat/desktop.py and plat/android.py fill them in.

Only the standard library is imported here, so this file loads on every platform and in every child process. A method
a platform doesn't have raises NotAvailable, whose text is plain words for the user.
"""
from dataclasses import dataclass, field
from pathlib import Path


class NotAvailable(Exception):
    """This tool or feature isn't there on this device. str() is a plain sentence for the user."""


class Cancelled(Exception):
    """Raised inside a job whose Stop was pressed, or whose result would be out of date (a newer run started)."""


def _missing(what):
    raise NotAvailable(f"{what} isn't available on this device.")



def shipped_or(app, models, folder, name):
    """A model the build put inside the app (app/models/<folder>/<name>, V 22 Dec: shipped, not downloaded at first
    use), else where the app downloads it (the models folder). Copies without it (run from the source) download it."""
    shipped = Path(app) / "models" / folder / name
    return shipped if shipped.is_file() else Path(models) / folder / name

class Paths:
    """Folders. data() holds the library; cache() may be emptied by the system; temp() is on the same volume as data()
    so a finished file can be renamed into place (F08)."""
    def app(self) -> Path:
        _missing("The app folder")

    def data(self) -> Path:
        _missing("The library folder")

    def models(self) -> Path:
        _missing("The models folder")

    def cache(self) -> Path:
        _missing("The cache folder")

    def temp(self) -> Path:
        _missing("The temporary folder")

    def exports(self):
        """A folder the person can see, or None: ask each time (desktop)."""
        return None

    def named(self) -> dict:
        """The folder names paths.py has always had (AUDIO, KARAOKE_DIR…), from app(), data() and models()."""
        _missing("The library folder")


@dataclass
class ToolResult:
    code: int
    out: object  # str, or bytes when run(binary=True)
    err: object


class Tools:
    def ffmpeg(self) -> str:
        _missing("ffmpeg")

    def ytdlp(self) -> list:
        """The start of a command line that runs yt-dlp."""
        _missing("The downloader (yt-dlp)")

    def js_runtime(self):
        """("deno" or "quickjs", path), or None."""
        return None

    def python(self):
        """The interpreter for child scripts (transcribe.py…); None where there are no child processes (Android)."""
        return None

    def env(self) -> dict:
        _missing("Tools")

    def tool(self, name) -> str:
        """A bundled program by name (the 1.10 shim the features still use)."""
        _missing(name)


class Handle:
    """Something running: a child process (desktop) or a worker thread (Android)."""
    def wait(self) -> int:
        raise NotImplementedError

    def stop(self) -> None:
        """Desktop: the process and everything it started are ended. Android: the cancel flag is set."""
        raise NotImplementedError

    def alive(self) -> bool:
        raise NotImplementedError

    pid = 0


class Procs:
    in_process = False  # True on Android: workers are threads and can't be killed, only asked to stop

    def run(self, argv, *, timeout=None, input=None, binary=False) -> ToolResult:
        _missing("Running programs")

    def spawn(self, argv, *, on_line=None, cwd=None, env=None, merge=True) -> Handle:
        _missing("Running programs")

    def start_worker(self, kind, args, ctx=None, *, on_line=None) -> Handle:
        _missing("This step")


@dataclass
class Word:
    text: str
    start: float
    end: float
    prob: float = 1.0


@dataclass
class Segment:
    text: str
    start: float
    end: float
    words: list = field(default_factory=list)

    def to_words(self):
        """1.10's transcript words for this segment: {w, s, e, p}, seg_start on the first."""
        return [{"w": w.text, "s": round(w.start, 2), "e": round(w.end, 2), "p": round(w.prob, 3),
                 **({"seg_start": True} if i == 0 else {})} for i, w in enumerate(self.words)]


@dataclass
class Transcript:
    lang: str
    lang_prob: float
    segments: list = field(default_factory=list)

    def to_words(self):
        """1.10's transcript JSON (transcribe.py's "words"): {w, s, e, p} with seg_start on each segment's first word."""
        return [w for seg in self.segments for w in seg.to_words()]

    @classmethod
    def from_words(cls, words, lang="", lang_prob=0.0):
        """The other way: segments cut where seg_start is set."""
        segs = []
        for w in words or []:
            if w.get("seg_start") or not segs:
                segs.append(Segment("", w["s"], w["e"], []))
            seg = segs[-1]
            seg.words.append(Word(w["w"], w["s"], w["e"], w.get("p", 1.0)))
            seg.end = w["e"]
            seg.text += w["w"]
        return cls(lang, lang_prob, segs)


class Transcriber:
    def transcribe(self, audio, lang, *, on_segment=None, ctx=None) -> Transcript:
        raise NotImplementedError

    def detect_language(self, audio):
        """The language heard in a piece of audio (16 kHz mono samples): (code, probability, [(code, probability)...]).
        A back end without it raises NotImplementedError (the transcription then detects as before)."""
        raise NotImplementedError

    def close(self) -> None:
        pass


class OnnxSession:
    def run(self, feeds, outputs=None) -> list:
        """feeds: {input name: numpy array}; outputs: the names wanted (None: all). -> the arrays, in order."""
        raise NotImplementedError

    def inputs(self) -> list:
        raise NotImplementedError

    def outputs(self) -> list:
        raise NotImplementedError

    def metadata(self) -> dict:
        """The model's own custom metadata (OCR's character list)."""
        return {}

    def on_gpu(self) -> bool:
        return False

    def close(self) -> None:
        pass


class ML:
    def transcriber(self, model, device="auto", threads=0) -> Transcriber:
        _missing("Speech recognition")

    def onnx(self, model, *, device="cpu", threads=0, optimize=False, quiet=True) -> OnnxSession:
        _missing("The ONNX runtime")

    def whisper_models(self) -> list:
        return []


class Mic:
    def available(self) -> bool:
        return False

    def open(self):
        _missing("The microphone")


@dataclass
class Device:
    os: str
    arch: str
    ram_total: int  # bytes; 0 = not known
    cores: int
    has_gpu: bool
    flavour: str = ""


class Facts:
    def device(self) -> Device:
        return Device("unknown", "", 0, 1, False)

    def ram_available(self) -> int:
        return 0


class Hooks:
    """What the system around the app is told (Android: wake lock, notification, its Stop button). No-ops here."""
    def job_started(self, title) -> None:
        pass

    def job_progress(self, title, fraction, eta_s) -> None:
        pass

    def jobs_idle(self) -> None:
        pass

    def on_stop_pressed(self, fn) -> None:
        pass


class Speech:
    """A word or line spoken by the device's own voices, offline (report C item 1). The window tries its own voices
    first (the browser's speechSynthesis); this is the platform's way, for when it has none. Desktop: Windows'
    voices (OneCore, then SAPI), macOS `say`, Linux spd-say/espeak-ng (plat/desktop_speech.py). Android: its own
    TextToSpeech through the shell's bridge (to be filled in by plat/android.py)."""
    def voices(self) -> list:
        """[{"name", "lang"}] of the voices there are ("lang" like "ja-JP"); [] when not known."""
        return []

    def speak(self, text, lang, rate=1.0) -> None:
        """Says text in lang ("ja", "ko", "zh", "en"…), stopping anything still being said. NotAvailable when there is
        no voice for lang (str() tells the person where to add one)."""
        _missing("Spoken words")

    def stop(self) -> None:
        pass


@dataclass
class Platform:
    name: str
    paths: Paths
    tools: Tools
    procs: Procs
    ml: ML
    mic: Mic
    facts: Facts
    hooks: Hooks
    speech: Speech = field(default_factory=Speech)
