"""A song's beats (report C item 5): the window's API method, mixed into server.Api. The model is downloaded the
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

    def _song_beats(self, id, src):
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
        import numpy as np
        p = subprocess.run([media.tool("ffmpeg"), "-v", "error", "-nostdin", "-i", str(src), "-ac", "1", "-ar", str(B.SR),
                            "-f", "f32le", "-"], capture_output=True, timeout=600, creationflags=NO_WINDOW, stdin=subprocess.DEVNULL)
        if p.returncode != 0 or not p.stdout:
            raise UserError("The song's sound couldn't be read.")
        sess = P.ml.onnx(str(model), threads=0, optimize=True)
        try:
            bt, dt = B.beats_of(np.frombuffer(p.stdout, np.float32), sess)
        finally:
            sess.close()
        out = {"beats": bt, "downbeats": dt, "bpm": B.tempo(bt), "model": B.MODEL_FILE}
        KARAOKE_DIR.mkdir(parents=True, exist_ok=True)
        fs.atomic_write(cache, json.dumps(out, separators=(",", ":")))
        return out
