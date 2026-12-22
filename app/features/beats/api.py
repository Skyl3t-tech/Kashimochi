"""A song's beats (report C item 5) and its parts (V, 22 Dec: Verse 1, Chorus… for practice, structure.py): the window's API method, mixed into server.Api. The model is downloaded the
first time (beats.ensure, checked) and the answer kept in karaoke/<id>.beats.json until the sound file changes.

Written for 2.0 (report C item 5); no engine code.
"""
import json
import subprocess
import threading

import beats as B
import media
from infra import fs
from infra.errors import UserError
from paths import AUDIO, KARAOKE_DIR, NO_WINDOW
from plat import P, NotAvailable


_BUSY = threading.Lock()  # one song at a time: a second ask for the same song waits and reads the first one's answer


class BeatsApi:
    def song_beats(self, id):
        """-> {"beats": [s], "downbeats": [s], "bpm"}: Beat This!'s beats for the song."""
        s = self.store.song(id)
        if not s or not s.get("audio") or not (AUDIO / s["audio"]).is_file():
            raise UserError("The song's sound isn't ready yet.")
        with _BUSY:
            return self._song_beats(id, AUDIO / s["audio"])

    def song_parts(self, id):
        """-> {"parts": [{"t", "end", "kind", "n"}]}: the song's parts found from its sound and its timed lyrics
        (structure.py), in lyrics time like the lines. Kept in karaoke/<id>.parts.json until the sound or the lyrics
        change. The person's own parts (song_meta sections) are not touched: practice shows those first."""
        import hashlib
        import structure
        s = self.store.song(id)
        if not s or not s.get("audio") or not (AUDIO / s["audio"]).is_file():
            raise UserError("The song's sound isn't ready yet.")
        src = AUDIO / s["audio"]
        sync = float(s.get("sync") or 0)
        lines = [{"start": l["start"] + sync, "end": (l.get("end") or l["start"] + 2) + sync, "text": l.get("text") or ""}
                 for l in self.store.lines(id) if l.get("start") is not None and (l.get("text") or "").strip()]
        key = hashlib.sha1(json.dumps([structure.VERSION, lines], separators=(",", ":")).encode()).hexdigest()[:16]
        cache = KARAOKE_DIR / f"{id}.parts.json"
        if cache.exists() and cache.stat().st_mtime >= src.stat().st_mtime:
            try:
                old = json.loads(cache.read_text(encoding="utf-8"))
                if old.get("key") == key:
                    return {"parts": old["parts"]}
            except (ValueError, KeyError):
                pass
        with _BUSY:
            audio = self._sound(src)
            b = self._song_beats(id, src, audio)
        parts = structure.find(audio, B.SR, b["beats"], b["downbeats"], lines, len(audio) / B.SR)
        out = [{"t": round(max(0.0, p["start"] - sync), 2), "end": round(p["end"] - sync, 2), "kind": p["kind"], "n": p["n"]}
               for p in parts]
        KARAOKE_DIR.mkdir(parents=True, exist_ok=True)
        fs.atomic_write(cache, json.dumps({"key": key, "parts": out}, separators=(",", ":")))
        return {"parts": out}

    @staticmethod
    def _sound(src):
        """The song's sound as mono float32 at the beat model's rate."""
        import numpy as np
        p = subprocess.run([media.tool("ffmpeg"), "-v", "error", "-nostdin", "-i", str(src), "-ac", "1", "-ar", str(B.SR),
                            "-f", "f32le", "-"], capture_output=True, timeout=600, creationflags=NO_WINDOW, stdin=subprocess.DEVNULL)
        if p.returncode != 0 or not p.stdout:
            raise UserError("The song's sound couldn't be read.")
        return np.frombuffer(p.stdout, np.float32)

    def _song_beats(self, id, src, audio=None):
        cache = KARAOKE_DIR / f"{id}.beats.json"
        if cache.exists() and cache.stat().st_mtime >= src.stat().st_mtime:
            try:
                return json.loads(cache.read_text(encoding="utf-8"))
            except ValueError:
                pass
        try:
            model = B.ensure()
        except NotAvailable as e:
            raise UserError(str(e))
        if audio is None:
            audio = self._sound(src)
        sess = P.ml.onnx(str(model), threads=0, optimize=True)
        try:
            bt, dt = B.beats_of(audio, sess)
        finally:
            sess.close()
        out = {"beats": bt, "downbeats": dt, "bpm": B.tempo(bt), "model": B.MODEL_FILE}
        KARAOKE_DIR.mkdir(parents=True, exist_ok=True)
        fs.atomic_write(cache, json.dumps(out, separators=(",", ":")))
        return out
